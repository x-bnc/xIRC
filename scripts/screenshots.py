"""Generate README screenshots against the local fake server (headless).

Usage:  QT_QPA_PLATFORM=offscreen python scripts/screenshots.py docs/images
"""
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from test_ui import ServerThread  # noqa: E402
from xirc.config.paths import Paths  # noqa: E402
from xirc.config.secrets import SecretStore  # noqa: E402
from xirc.config.settings import ConfigStore, NetworkConfig, ServerEntry  # noqa: E402
from xirc.core.manager import Manager  # noqa: E402
from xirc.ui.main_window import Bridge, MainWindow  # noqa: E402


def pump(ms=300):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        QTest.qWait(20)


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    from xirc.app import install_qt_translations
    install_qt_translations(app)
    srv = ServerThread()
    tmp = Path(tempfile.mkdtemp())
    paths = Paths.portable(tmp)
    paths.ensure()
    store = ConfigStore(paths.config)
    cfg = store.load()
    net = NetworkConfig(name="Libera.Chat (demo)", servers=[ServerEntry("127.0.0.1", srv.server.port, False)],
                        nick="tester", reconnect=False)
    cfg.networks = [net]
    cfg.preferences.tray_icon = False
    cfg.preferences.flood_burst = 50
    bridge = Bridge()
    mgr = Manager(cfg, store, SecretStore(use_keyring=False), bridge.event.emit, None, None,
                  data_dir=paths.data, script_dir=paths.config / "scripts")
    win = MainWindow(mgr, paths, app)
    bridge.event.connect(win.on_event, Qt.QueuedConnection)
    mgr.start()
    win.resize(1280, 780)
    win.show()
    win.connect_network(net.id)
    pump(800)
    win._submit("/join #xirc")
    pump(400)
    win._submit("/join #python")
    pump(400)
    srv.send(":op!u@h TOPIC #xirc :xIRC 1.0.0 — el cliente de xBNC · https://xbnc.org")
    lines = [
        ":half!u@h PRIVMSG #xirc :Buenas, ¿alguien ha probado la versión 1.0.0?",
        ":op!u@h PRIVMSG #xirc :Sí, IRCv3 con SASL y server-time funcionando 👍",
        ":voiced!u@h PRIVMSG #xirc :\x02Negrita\x02, \x1dcursiva\x1d y \x0304c\x0307o\x0308l\x0309o\x0312r\x0313e\x0306s\x0f IRC",
        ":plain!u@h PRIVMSG #xirc :\x01ACTION prepara café ☕\x01",
        ":newbie!n@host.example JOIN #xirc",
        ":op!u@h MODE #xirc +v newbie",
        ":half!u@h PRIVMSG #xirc :tester: ¿te sirve el enlace https://ircv3.net/specs/extensions/sasl-3.1 ?",
        ":amigo!a@h PRIVMSG #python :¿Qué tal el nuevo cliente?",
    ]
    for l in lines:
        srv.send(l)
        pump(60)
    win._submit("Perfecto, gracias. Lo pruebo ahora mismo.")
    pump(400)
    win.select_buffer(net.id, "#xirc")
    pump(300)
    for l in (":amigo!a@h PRIVMSG #python :¿Alguien usa xBNC con varios dispositivos?",
              ":amigo!a@h PRIVMSG #python :Yo lo tengo en el portátil y en el móvil",
              ":amigo!a@h PRIVMSG #python :y el historial llega sin duplicados"):
        srv.send(l)
        pump(60)
    pump(300)
    cfg.preferences.message_style = "modern"
    win.apply_preferences()
    pump(300)
    win.grab().save(str(out / "xirc-dark.png"))
    cfg.preferences.theme = "light"
    win.apply_preferences()
    pump(300)
    win.grab().save(str(out / "xirc-light.png"))
    cfg.preferences.theme = "dark"
    cfg.preferences.message_style = "classic"
    win.apply_preferences()
    pump(300)
    win.grab().save(str(out / "xirc-classic.png"))
    cfg.preferences.message_style = "modern"
    cfg.preferences.theme = "dark"
    win.apply_preferences()
    pump(200)
    from xirc.ui.dialogs.preferences import PreferencesDialog
    pd = PreferencesDialog(win)
    pd.show()
    pump(300)
    pd.grab().save(str(out / "xirc-preferences.png"))
    pd.close()
    cfg.preferences.theme = "dark"
    win.apply_preferences()
    from xirc.ui.dialogs.network_edit import NetworkEditDialog
    ne = NetworkEditDialog(net, mgr.secrets, win)
    ne.show()
    pump(200)
    ne.grab().save(str(out / "xirc-network.png"))
    ne.close()
    srv.send(":amigo!a@h PRIVMSG tester :\x01DCC SEND vacaciones.zip 2130706433 5000 73400320\x01")
    pump(500)
    dw = win._tool_windows.get("dcc")
    if dw:
        dw.grab().save(str(out / "xirc-dcc.png"))
        dw.close()
    win.show_script_editor()
    pump(300)
    win._tool_windows["scripts"].grab().save(str(out / "xirc-scripts.png"))
    win._tool_windows["scripts"].close()
    from xirc.ui.dialogs.wizard import FirstRunWizard
    wz = FirstRunWizard(win)
    wz.show()
    pump(300)
    wz.grab().save(str(out / "xirc-wizard.png"))
    wz.close()
    mgr.shutdown("bye")
    srv.stop()
    print("ok", list(out.iterdir()))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "docs/images"))
