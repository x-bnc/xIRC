"""Application entry point."""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sys
from pathlib import Path

from . import APP_NAME, COPYRIGHT, LICENSE_NAME, __version__
from .i18n import _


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
    """Translate Qt's own texts (Save, Cancel, Yes, No...) into the interface language (Qt's are English)."""
    from PySide6.QtCore import QLibraryInfo, QTranslator
    from . import i18n
    path = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
    for old in getattr(app, "_xirc_translators", []):
        app.removeTranslator(old)
    app._xirc_translators = []
    lang = i18n.language()
    if lang == "en":
        return
    qt_lang = {"pt": "pt_BR"}.get(lang, lang)       # xIRC's Portuguese is Brazilian
    for name in (f"qtbase_{qt_lang}", f"qt_{qt_lang}"):
        tr = QTranslator(app)
        if tr.load(name, path):
            app.installTranslator(tr)
            app._xirc_translators.append(tr)
            break


def parse_args(argv: list[str]) -> argparse.Namespace:
    # The command line is in English (the main language of the documentation): it is parsed before the
    # configuration, and therefore before the interface language, is known.
    p = argparse.ArgumentParser(prog="xirc", description=f"{APP_NAME} — the IRC client of xBNC")
    p.add_argument("--version", action="version", version=f"{APP_NAME} v{__version__} · {COPYRIGHT} · {LICENSE_NAME}")
    p.add_argument("--portable", metavar="DIR", help="keep settings, history and logs in DIR")
    p.add_argument("--debug", action="store_true", help="detailed log (without passwords)")
    p.add_argument("--minimized", action="store_true", help="start minimized in the tray")
    p.add_argument("--no-autoconnect", action="store_true", help="do not connect automatically")
    p.add_argument("--no-keyring", action="store_true", help="do not use the system's password store")
    p.add_argument("--tui", action="store_true", help="text interface in the terminal (no windows)")
    p.add_argument("--self-test", action="store_true",
                   help="start the whole application without a screen, check it and exit (0 = OK); used to test "
                        "the release packages")
    p.add_argument("--purge", action="store_true",
                   help="delete this user's settings, history, logs and saved passwords, then exit "
                        "(used by the uninstallers' --purge)")
    p.add_argument("--yes", action="store_true", help="with --purge: do not ask for confirmation")
    p.add_argument("url", nargs="?", help="irc:// or ircs:// link to open at start-up")
    return p.parse_args(argv)


def self_test() -> int:
    """Start the real application off-screen with a throw-away profile, check the parts that a broken package
    would lose (Qt plugins, resources, translations, themes, TLS, the database, the script engine, Lua) and exit.

    Used by the release workflow on every built package (wheel, .deb, Windows installer, macOS app)."""
    import tempfile
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    problems: list[str] = []
    with tempfile.TemporaryDirectory(prefix="xirc-selftest-", ignore_cleanup_errors=True) as tmp:
        try:
            from PySide6.QtCore import QCoreApplication, Qt
            from PySide6.QtWidgets import QApplication

            from . import i18n
            from .config.paths import Paths
            from .config.secrets import SecretStore
            from .config.settings import ConfigStore
            from .core.manager import Manager
            from .ui.main_window import Bridge, MainWindow
            from .ui.theme import RESOURCES, logo_path
            paths = Paths.portable(Path(tmp))
            paths.ensure()
            store = ConfigStore(paths.config)
            config = store.load()
            config.preferences.tray_icon = False
            config.preferences.check_updates = False
            app = QApplication.instance() or QApplication(["xirc"])
            for res in ("CHANGELOG.md", "CHANGELOG.es.md", "icon.png", "logo-dark.png", "logo-light.png"):
                if not (RESOURCES / res).exists():
                    problems.append(f"missing resource {res}")
            i18n.set_language("en")
            if i18n._("Preferencias") != "Preferences":
                problems.append("the English catalog is not loaded")
            i18n.set_language("es")
            bridge = Bridge()
            manager = Manager(config, store, SecretStore(use_keyring=False), bridge.event.emit, paths.logs,
                              paths.data / "sts.json", paths.config / "plugins", data_dir=paths.data,
                              script_dir=paths.config / "scripts")
            window = MainWindow(manager, paths, app)
            bridge.event.connect(window.on_event, Qt.QueuedConnection)
            manager.start()
            window.show()
            for theme in ("dark", "light"):
                config.preferences.theme = theme
                window.apply_preferences()
                QCoreApplication.processEvents()
            if window.grab().isNull():
                problems.append("the main window could not be drawn")
            from PySide6.QtGui import QPixmap
            if QPixmap(str(logo_path(window.colors))).isNull():
                problems.append("the logo could not be loaded (Qt image plugins missing?)")
            import ssl
            if ssl.create_default_context().verify_mode != ssl.CERT_REQUIRED:
                problems.append("TLS verification is not active")
            from datetime import datetime, timezone
            manager.history.add("selftest", "selftest", "#t", "#t", datetime.now(timezone.utc), "privmsg", "ana",
                                "hola mundo")
            if not manager.history.search("hola"):
                problems.append("the history database does not work")
            from .core.mscript import ScriptEngine  # noqa: F401  (the script engine imports)
            try:
                import lupa  # noqa: F401
            except ImportError:
                problems.append("Lua support (lupa) is missing")
            manager.shutdown("self-test", timeout=5)
            window._quitting = True
            window.close()
            QCoreApplication.processEvents()
        except Exception as exc:  # report every failure as a failed self-test
            import traceback
            problems.append(f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}")
    if problems:
        print(f"{APP_NAME} v{__version__} self-test FAILED:", *problems, sep="\n  ", file=sys.stderr)
        return 1
    print(f"{APP_NAME} v{__version__} self-test OK")
    return 0


def purge_command(args) -> int:
    """`xirc --purge`: remove everything xIRC keeps for this user. Asks first unless --yes."""
    from .config.paths import Paths
    from .config.secrets import SecretStore
    from .config.settings import ConfigStore
    from .core.purge import purge
    paths = Paths.portable(Path(args.portable)) if args.portable else Paths.default()
    print("xIRC will delete your settings, chat history, logs and the passwords it saved:")
    for folder in sorted({paths.config, paths.data, paths.app_log.parent}):
        print(f"  {folder}")
    if not args.yes:
        try:
            answer = input("This cannot be undone. Type 'yes' to continue: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("yes", "y", "sí", "si", "s"):
            print("Nothing was deleted.")
            return 1
    config = ConfigStore(paths.config).load() if (paths.config / "config.json").exists() else None
    secrets = SecretStore(use_keyring=not args.no_keyring)
    try:
        if config is None:
            from .config.settings import Config
            config = Config()
        asked, removed = purge(paths, config, secrets)
    except OSError as exc:
        print(f"Could not delete everything: {exc}", file=sys.stderr)
        return 2
    print(f"Deleted {len(removed)} folder(s) and {asked} saved password(s) or key(s).")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.self_test:
        return self_test()
    if args.purge:
        return purge_command(args)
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
    if first_run:
        config.preferences.language = i18n.system_language()
        i18n.set_language(config.preferences.language)
        i18n.localize_defaults(config.preferences)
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
    install_handler(lambda: config.preferences.update_repo or "x-bnc/xIRC",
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
        QTimer.singleShot(150, window.show_home)      # the start page says how to connect
    if config.preferences.check_updates:
        QTimer.singleShot(8000, lambda: window.check_updates(silent=True))
    if config.preferences.check_updates or config.preferences.plugin_auto_update:
        QTimer.singleShot(15000, lambda: window.check_plugin_updates(silent=True))   # plugins from the catalog
    # after an update, once: what changed in this version (a new installation just remembers the version)
    if config.seen_version != __version__:
        if config.seen_version and config.first_run_done:
            QTimer.singleShot(1200, window.show_whats_new)
        config.seen_version = __version__
        store.save(config)
    if not secrets.persistent:
        window.status_text.setText(_("Aviso: no hay almacén seguro de contraseñas; no se guardarán entre sesiones."))

    code = app.exec()
    manager.shutdown(config.preferences.quit_message)
    log.info("%s cerrado", APP_NAME)
    return code


if __name__ == "__main__":
    sys.exit(main())
