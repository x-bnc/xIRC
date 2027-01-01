"""Generate the screenshots of the documentation and the website against the local fake server (headless).

Usage:  QT_QPA_PLATFORM=offscreen python scripts/screenshots.py OUT_DIR [en|es|fr|de|pt|it]

English goes to docs/images (the README), every other language to docs/images/<language>: the interface and
the demo conversation are in that language.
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



# The conversation of the screenshots, in the language of each set (people chat in their language).
DEMO = {
    "en": {"welcome": "Welcome to {channel}", "topic": "xIRC {version} — the IRC client of xBNC", "q": "Hi, has anyone tried version {number}?",
           "a": "Yes, IRCv3 with SASL and server-time working", "bold": "Bold", "italic": "italic", "and": "and colors in",
           "coffee": "makes coffee", "link": "does this link help?", "p1": "How is the new client?",
           "me": "Perfect, thanks. Trying it right now.", "p2": "Anyone using xBNC on several devices?",
           "p3": "I have it on my laptop and my phone", "p4": "and the history arrives without duplicates"},
    "es": {"welcome": "Bienvenido a {channel}", "topic": "xIRC {version} — el cliente IRC de xBNC", "q": "Hola, ¿alguien ha probado la versión {number}?",
           "a": "Sí, IRCv3 con SASL y server-time funcionando", "bold": "Negrita", "italic": "cursiva", "and": "y colores de",
           "coffee": "prepara café", "link": "¿te sirve este enlace?", "p1": "¿Qué tal el cliente nuevo?",
           "me": "Perfecto, gracias. Lo pruebo ahora mismo.", "p2": "¿Alguien usa xBNC en varios dispositivos?",
           "p3": "Yo lo tengo en el portátil y en el móvil", "p4": "y el historial llega sin duplicados"},
    "fr": {"welcome": "Bienvenue sur {channel}", "topic": "xIRC {version} — le client IRC de xBNC", "q": "Salut, quelqu'un a essayé la version {number} ?",
           "a": "Oui, IRCv3 avec SASL et server-time, ça marche", "bold": "Gras", "italic": "italique", "and": "et couleurs",
           "coffee": "prépare du café", "link": "ce lien t'aide ?", "p1": "Il est comment, le nouveau client ?",
           "me": "Parfait, merci. Je l'essaie tout de suite.", "p2": "Quelqu'un utilise xBNC sur plusieurs appareils ?",
           "p3": "Je l'ai sur mon portable et sur mon téléphone", "p4": "et l'historique arrive sans doublons"},
    "de": {"welcome": "Willkommen in {channel}", "topic": "xIRC {version} — der IRC-Client von xBNC", "q": "Hallo, hat schon jemand Version {number} ausprobiert?",
           "a": "Ja, IRCv3 mit SASL und server-time läuft", "bold": "Fett", "italic": "kursiv", "and": "und Farben in",
           "coffee": "kocht Kaffee", "link": "hilft dir dieser Link?", "p1": "Wie ist der neue Client?",
           "me": "Perfekt, danke. Ich probiere es gleich aus.", "p2": "Nutzt jemand xBNC auf mehreren Geräten?",
           "p3": "Ich habe es auf dem Laptop und dem Handy", "p4": "und der Verlauf kommt ohne Duplikate an"},
    "pt": {"welcome": "Bem-vindo ao {channel}", "topic": "xIRC {version} — o cliente IRC do xBNC", "q": "Oi, alguém já testou a versão {number}?",
           "a": "Sim, IRCv3 com SASL e server-time funcionando", "bold": "Negrito", "italic": "itálico", "and": "e cores do",
           "coffee": "prepara um café", "link": "esse link ajuda?", "p1": "Como está o cliente novo?",
           "me": "Perfeito, obrigado. Vou testar agora mesmo.", "p2": "Alguém usa o xBNC em vários dispositivos?",
           "p3": "Eu uso no notebook e no celular", "p4": "e o histórico chega sem duplicatas"},
    "it": {"welcome": "Benvenuto in {channel}", "topic": "xIRC {version} — il client IRC di xBNC", "q": "Ciao, qualcuno ha provato la versione {number}?",
           "a": "Sì, IRCv3 con SASL e server-time funziona", "bold": "Grassetto", "italic": "corsivo", "and": "e colori di",
           "coffee": "prepara il caffè", "link": "ti aiuta questo link?", "p1": "Com'è il nuovo client?",
           "me": "Perfetto, grazie. Lo provo subito.", "p2": "Qualcuno usa xBNC su più dispositivi?",
           "p3": "Io ce l'ho sul portatile e sul telefono", "p4": "e la cronologia arriva senza duplicati"},
}

def main(out: Path, lang: str = "en") -> None:
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    from xirc import i18n
    i18n.set_language(lang)
    from xirc.app import install_qt_translations
    install_qt_translations(app)
    srv = ServerThread()
    srv.server.join_topic = DEMO.get(lang, DEMO["en"])["welcome"]
    tmp = Path(tempfile.mkdtemp())
    paths = Paths.portable(tmp)
    paths.ensure()
    store = ConfigStore(paths.config)
    cfg = store.load()
    net = NetworkConfig(name="ExampleNet (demo)", servers=[ServerEntry("127.0.0.1", srv.server.port, False)],
                        nick="tester", reconnect=False)
    cfg.networks = [net]
    cfg.preferences.tray_icon = False
    cfg.preferences.flood_burst = 50
    cfg.preferences.language = lang
    bridge = Bridge()
    mgr = Manager(cfg, store, SecretStore(use_keyring=False), bridge.event.emit, None, None,
                  data_dir=paths.data, script_dir=paths.config / "scripts")
    win = MainWindow(mgr, paths, app)
    bridge.event.connect(win.on_event, Qt.QueuedConnection)
    mgr.start()
    win.resize(1280, 780)
    win.show()
    win.show_home()
    pump(400)
    win.grab().save(str(out / "xirc-home.png"))      # the start page, before connecting
    win.connect_network(net.id)
    pump(800)
    win._submit("/join #xirc")
    pump(400)
    win._submit("/join #python")
    pump(400)
    from xirc import VERSION_LABEL, __version__
    c = {k: v.replace("{version}", VERSION_LABEL).replace("{number}", __version__)
         for k, v in DEMO.get(lang, DEMO["en"]).items()}          # the version of the code, never written by hand
    srv.send(f":op!u@h TOPIC #xirc :{c['topic']} · https://xbnc.org")
    lines = [
        f":half!u@h PRIVMSG #xirc :{c['q']}",
        f":op!u@h PRIVMSG #xirc :{c['a']} 👍",
        f":voiced!u@h PRIVMSG #xirc :\x02{c['bold']}\x02, \x1d{c['italic']}\x1d {c['and']} \x0304I\x0307R\x0308C\x0f",
        f":plain!u@h PRIVMSG #xirc :\x01ACTION {c['coffee']} ☕\x01",
        ":newbie!n@host.example JOIN #xirc",
        ":op!u@h MODE #xirc +v newbie",
        f":half!u@h PRIVMSG #xirc :tester: {c['link']} https://ircv3.net/specs/extensions/sasl-3.1",
        f":amigo!a@h PRIVMSG #python :{c['p1']}",
    ]
    for l in lines:
        srv.send(l)
        pump(60)
    win._submit(c["me"])
    pump(400)
    win.select_buffer(net.id, "#xirc")
    pump(300)
    for l in (f":amigo!a@h PRIVMSG #python :{c['p2']}", f":amigo!a@h PRIVMSG #python :{c['p3']}",
              f":amigo!a@h PRIVMSG #python :{c['p4']}"):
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
    pd.resize(1080, 700)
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
    srv.send(":amigo!a@h PRIVMSG tester :\x01DCC SEND holidays.zip 2130706433 5000 73400320\x01")
    pump(500)
    dw = win._tool_windows.get("dcc")
    if dw:
        dw.grab().save(str(out / "xirc-dcc.png"))
        dw.close()
    win.show_script_editor()
    pump(300)
    win._tool_windows["scripts"].grab().save(str(out / "xirc-scripts.png"))
    win._tool_windows["scripts"].close()
    from xirc.ui.dialogs.join import JoinChannelDialog
    jd = JoinChannelDialog(win, net.id)
    jd.channel.setText("#xirc-dev")
    jd.show()
    pump(300)
    jd.grab().save(str(out / "xirc-join.png"))
    jd.close()
    from xirc.ui.dialogs.wizard import FirstRunWizard
    wz = FirstRunWizard(win, "xbnc")
    wz.bnc.paste.setText("/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD")
    wz.bnc._from_paste()
    wz.bnc.networks.setText("ExampleNet, SecondNet")
    wz.show()
    pump(300)
    wz.grab().save(str(out / "xirc-wizard.png"))
    wz.close()
    mgr.shutdown("bye")
    srv.stop()
    print("ok", list(out.iterdir()))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "docs/images"), sys.argv[2] if len(sys.argv) > 2 else "en")
