"""Render every menu and the main dialogs to PNG files, in the dark and light themes, for visual review.

Usage:  QT_QPA_PLATFORM=offscreen python scripts/ui_review.py OUTPUT_DIR [es|en|fr|de|pt|it]
"""
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu, QTabWidget  # noqa: E402

from test_ui import ServerThread  # noqa: E402
from xirc.config.paths import Paths  # noqa: E402
from xirc.config.secrets import SecretStore  # noqa: E402
from xirc.config.settings import ConfigStore, NetworkConfig, ServerEntry  # noqa: E402
from xirc.core.manager import Manager  # noqa: E402
from xirc.ui.main_window import Bridge, MainWindow  # noqa: E402


def pump(ms=200):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        QTest.qWait(15)


def slug(text: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in text.replace("&", ""))[:30].strip("_").lower() or "menu"


def grab_menu(menu: QMenu, out: Path, name: str, depth: int = 0) -> None:
    menu.aboutToShow.emit()
    pump(50)
    menu.popup(QPoint(40, 40))
    pump(120)
    menu.grab().save(str(out / f"{name}.png"))
    subs = [a for a in menu.actions() if a.menu() is not None and a.isVisible()]
    menu.hide()
    if depth < 2:
        for a in subs:
            grab_menu(a.menu(), out, f"{name}--{slug(a.text())}", depth + 1)


def grab_dialog(dlg, out: Path, name: str) -> None:
    dlg.show()
    pump(250)
    tabs = dlg.findChildren(QTabWidget)
    if tabs:
        tw = tabs[0]
        for i in range(tw.count()):
            tw.setCurrentIndex(i)
            pump(120)
            dlg.grab().save(str(out / f"{name}-{i}-{slug(tw.tabText(i))}.png"))
    else:
        dlg.grab().save(str(out / f"{name}.png"))
    dlg.close()
    pump(50)


def main(out: Path, lang: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    from xirc import i18n
    i18n.set_language(lang)
    srv = ServerThread()
    tmp = Path(tempfile.mkdtemp())
    paths = Paths.portable(tmp)
    paths.ensure()
    store = ConfigStore(paths.config)
    cfg = store.load()
    cfg.preferences.language = lang
    net = NetworkConfig(name="FakeNet", servers=[ServerEntry("127.0.0.1", srv.server.port, False)], nick="tester",
                        reconnect=False)
    bnc = NetworkConfig(name="ExampleNet (xBNC)", kind="xbnc", bnc_user="alice", bnc_network="ExampleNet",
                        bnc_device="xirc", servers=[ServerEntry("bnc.example.com", 6697, True)], nick="tester")
    cfg.networks = [net, bnc]
    cfg.preferences.tray_icon = False
    cfg.preferences.flood_burst = 50
    bridge = Bridge()
    mgr = Manager(cfg, store, SecretStore(use_keyring=False), bridge.event.emit, None, None,
                  data_dir=paths.data, script_dir=paths.config / "scripts")
    win = MainWindow(mgr, paths, app)
    bridge.event.connect(win.on_event, Qt.QueuedConnection)
    mgr.start()
    win.resize(1200, 760)
    win.show()
    win.connect_network(net.id)
    pump(800)
    win._submit("/join #xirc")
    pump(500)
    srv.send(":op!u@h PRIVMSG #xirc :Hola a todos")
    pump(300)
    for theme in ("dark", "light"):
        cfg.preferences.theme = theme
        win.apply_preferences()
        pump(300)
        d = out / theme
        d.mkdir(exist_ok=True)
        win.grab().save(str(d / "main.png"))
        for a in win.menuBar().actions():
            if a.menu() is not None:
                grab_menu(a.menu(), d, "menu-" + slug(a.text()))
        # context menus that the window builds on demand
        for attr in dir(win):
            if attr.endswith("_menu") and isinstance(getattr(win, attr, None), QMenu):
                grab_menu(getattr(win, attr), d, "ctx-" + attr)
        from xirc.ui.dialogs.network_edit import NetworkEditDialog
        grab_dialog(NetworkEditDialog(net, mgr.secrets, win, known_hosts=mgr.known_hosts), d, "dlg-network")
        grab_dialog(NetworkEditDialog(bnc, mgr.secrets, win, known_hosts=mgr.known_hosts), d, "dlg-network-xbnc")
        from xirc.ui.dialogs.network_list import NetworkListDialog
        grab_dialog(NetworkListDialog(win), d, "dlg-network-list")
        from xirc.ui.dialogs.xbnc_setup import XbncSetupDialog
        grab_dialog(XbncSetupDialog(mgr, win), d, "dlg-xbnc-setup")
        from xirc.ui.dialogs.wizard import FirstRunWizard
        w = FirstRunWizard(win)
        grab_dialog(w, d, "dlg-wizard-bnc")
        w = FirstRunWizard(win)
        w.opt_irc.setChecked(True)
        grab_dialog(w, d, "dlg-wizard-irc")
        from xirc.ui.dialogs.preferences import PreferencesDialog
        grab_dialog(PreferencesDialog(win), d, "dlg-preferences")
        from xirc.ui.dialogs.import_other import ImportOtherDialog
        grab_dialog(ImportOtherDialog(win), d, "dlg-import")
        from xirc.ui.dialogs.report_problem import ReportProblemDialog
        grab_dialog(ReportProblemDialog(win), d, "dlg-report")
        from xirc.ui.dialogs.xbnc_status import XbncStatusDialog
        grab_dialog(XbncStatusDialog(win, bnc), d, "dlg-xbnc-status")
        from xirc.ui.dialogs.xbnc_accounts import XbncAccountsDialog
        grab_dialog(XbncAccountsDialog(win), d, "dlg-my-xbnc")
    mgr.shutdown("bye")
    win._quitting = True
    win.close()
    srv.stop()


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "es")
