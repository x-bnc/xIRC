"""Application entry point."""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sys
from pathlib import Path

from . import APP_NAME, __version__


class RedactingFilter(logging.Filter):
    """Last line of defence: never let credentials reach a log file."""
    MARKERS = ("PASS ", "AUTHENTICATE ", "IDENTIFY ", "OPER ")

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for m in self.MARKERS:
            idx = msg.upper().find(m)
            if idx != -1 and "<oculto>" not in msg[idx:idx + len(m) + 10]:
                record.msg = msg[:idx + len(m)] + "<oculto>"
                record.args = ()
                break
        return True


def setup_logging(log_file: Path, debug: bool) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    fh = logging.handlers.RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    fh.addFilter(RedactingFilter())
    root.addHandler(fh)
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    sh.setLevel(logging.DEBUG if debug else logging.WARNING)
    sh.addFilter(RedactingFilter())
    root.addHandler(sh)
    if os.name == "posix":
        try:
            os.chmod(log_file, 0o600)
        except OSError:
            pass


def install_qt_translations(app) -> None:
    """Translate Qt's own texts (Save, Cancel, Yes, No...) to Spanish, like the rest of xIRC."""
    from PySide6.QtCore import QLibraryInfo, QTranslator
    path = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
    app._xirc_translators = []
    for name in ("qtbase_es", "qt_es"):
        tr = QTranslator(app)
        if tr.load(name, path):
            app.installTranslator(tr)
            app._xirc_translators.append(tr)
            break


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="xirc", description=f"{APP_NAME} — cliente IRC")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    p.add_argument("--portable", metavar="DIR", help="guardar configuración y registros en DIR")
    p.add_argument("--debug", action="store_true", help="registro detallado (sin contraseñas)")
    p.add_argument("--minimized", action="store_true", help="iniciar minimizado en la bandeja")
    p.add_argument("--no-autoconnect", action="store_true", help="no conectar automáticamente")
    p.add_argument("--no-keyring", action="store_true", help="no usar el almacén de contraseñas del sistema")
    p.add_argument("--tui", action="store_true", help="interfaz de texto en la terminal (sin ventanas)")
    p.add_argument("url", nargs="?", help="enlace irc:// o ircs:// que abrir al iniciar")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    from .config.paths import Paths
    paths = Paths.portable(Path(args.portable)) if args.portable else Paths.default()
    paths.ensure()
    setup_logging(paths.app_log, args.debug)
    log = logging.getLogger("xirc")
    log.info("%s %s iniciando (config: %s)", APP_NAME, __version__, paths.config)

    from .config.secrets import SecretStore
    from .config.settings import ConfigStore
    store = ConfigStore(paths.config)
    first_run = not store.path.exists()
    config = store.load()
    from . import i18n
    i18n.set_language(config.preferences.language)

    if args.tui:
        from .tui import run_tui
        return run_tui(config, store, paths, use_keyring=not args.no_keyring)

    scale = config.preferences.ui_scale
    if scale != 100 and "QT_SCALE_FACTOR" not in os.environ:
        os.environ["QT_SCALE_FACTOR"] = f"{scale / 100:.2f}"

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from .core.manager import Manager
    from .crash import install_handler
    from .ui.main_window import Bridge, MainWindow
    install_handler(lambda: config.preferences.update_repo or "x-bnc/xirc",
                    lambda: config.preferences.crash_dialog)

    QApplication.setApplicationName(APP_NAME)
    QApplication.setApplicationVersion(__version__)
    QApplication.setOrganizationName("xIRC")
    QApplication.setDesktopFileName("xirc")
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    install_qt_translations(app)

    secrets = SecretStore(use_keyring=not args.no_keyring)
    bridge = Bridge()
    plugin_dir = paths.config / "plugins"
    plugin_dir.mkdir(parents=True, exist_ok=True)
    manager = Manager(config, store, secrets, bridge.event.emit, paths.logs, paths.data / "sts.json", plugin_dir,
                      data_dir=paths.data, script_dir=paths.config / "scripts")
    manager.chatlog.enabled = config.preferences.logging_enabled
    if config.preferences.app_lock and config.preferences.app_lock_hash:
        from PySide6.QtGui import QPixmap
        from .ui.dialogs.lock import LockDialog
        from .ui.theme import apply_theme, logo_path
        colors = apply_theme(app, config.preferences.theme, config.preferences.accent_color,
                             config.preferences.ui_font_size)
        lock = LockDialog(config.preferences, None,
                          QPixmap(str(logo_path(colors))).scaledToHeight(48, Qt.SmoothTransformation))
        if not lock.exec():
            return 0
        manager.history.unlock(lock.password)
    if manager.history.locked:
        # encrypted history but no (or a different) lock password: ask for the history password
        from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox
        from .i18n import _
        for _attempt in range(3):
            pw, ok = QInputDialog.getText(None, "xIRC", _("El historial está cifrado. Escribe su contraseña:"),
                                          QLineEdit.Password)
            if not ok or manager.history.unlock(pw):
                break
        if manager.history.locked:
            QMessageBox.warning(None, "xIRC", _("Sin la contraseña, el historial no se mostrará ni se guardará "
                                                "en esta sesión."))
            manager.history.enabled = False
    window = MainWindow(manager, paths, app)
    bridge.event.connect(window.on_event, Qt.QueuedConnection)
    manager.start()
    if first_run:
        store.save(config)

    if args.minimized and window.tray:
        window.hide()
    else:
        window.show()

    if not args.no_autoconnect:
        for net in config.networks:
            if net.autoconnect:
                window.connect_network(net.id)
    from PySide6.QtCore import QTimer
    if args.url:
        window.open_irc_url(args.url)
    elif not config.first_run_done:
        QTimer.singleShot(150, window.show_wizard)
    elif not any(n.autoconnect for n in config.networks):
        QTimer.singleShot(150, window.show_network_list)
    if config.preferences.check_updates:
        QTimer.singleShot(8000, lambda: window.check_updates(silent=True))
    if not secrets.persistent:
        window.status_text.setText("Aviso: no hay almacén seguro de contraseñas; no se guardarán entre sesiones.")

    code = app.exec()
    manager.shutdown(config.preferences.quit_message)
    log.info("%s cerrado", APP_NAME)
    return code


if __name__ == "__main__":
    sys.exit(main())
