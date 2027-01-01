"""GUI integration tests (run headless with QT_QPA_PLATFORM=offscreen)."""
import asyncio
import os
import threading
import time

import pytest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QCoreApplication, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QTextDocument  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from fake_server import FakeServer  # noqa: E402
from xirc.config.paths import Paths  # noqa: E402
from xirc.config.secrets import SecretStore  # noqa: E402
from xirc.config.settings import ConfigStore, NetworkConfig, ServerEntry  # noqa: E402
from xirc.core.events import BufferKind, ConnState  # noqa: E402
from xirc.core.manager import Manager  # noqa: E402
from xirc.core.session import SERVER  # noqa: E402
from xirc.ui import render as render_mod  # noqa: E402
from xirc.ui.main_window import Bridge, MainWindow  # noqa: E402

CAPS = {"multi-prefix": "", "server-time": "", "message-tags": "", "echo-message": "", "batch": "",
        "away-notify": "", "extended-join": "", "userhost-in-names": "", "draft/metadata-2": "max-subs=10"}


class ServerThread:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.server = self.run(FakeServer(caps=CAPS).start())

    def run(self, coro, timeout=5):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    def send(self, line):
        self.run(self.server.send(line))

    def stop(self):
        self.run(self.server.stop())
        self.loop.call_soon_threadsafe(self.loop.stop)


def wait_until(pred, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if pred():
            return True
        QTest.qWait(20)
    raise AssertionError("timeout waiting for condition")


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def env(qapp, tmp_path):
    srv = ServerThread()
    paths = Paths.portable(tmp_path)
    paths.ensure()
    store = ConfigStore(paths.config)
    cfg = store.load()
    net = NetworkConfig(name="FakeNet", servers=[ServerEntry("127.0.0.1", srv.server.port, False)], nick="tester",
                        reconnect=False)
    cfg.networks = [net]
    cfg.preferences.tray_icon = False
    cfg.preferences.flood_burst = 50
    secrets = SecretStore(use_keyring=False)
    bridge = Bridge()
    manager = Manager(cfg, store, secrets, bridge.event.emit, paths.logs, paths.data / "sts.json",
                      data_dir=paths.data, script_dir=paths.config / "scripts")
    win = MainWindow(manager, paths, qapp)
    bridge.event.connect(win.on_event, Qt.QueuedConnection)
    manager.start()
    win.show()
    yield win, manager, srv, net
    manager.shutdown("bye")
    win._quitting = True
    win.close()
    srv.stop()


def doc_text(win, nid, key):
    return win.buffers[(nid, key)].document.toPlainText()


def test_full_flow(env):
    win, manager, srv, net = env
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    assert win.state_pill.text() == "Conectado"
    assert "FakeNet" in win.net_label.text()

    # join and user list
    win._submit("/join #test")
    wait_until(lambda: (net.id, "#test") in win.buffers and len(win.buffers[(net.id, "#test")].users) >= 5)
    assert win.current == (net.id, "#test")
    wait_until(lambda: win.userlist.list.count() == 5)      # the list fills in as NAMES arrives
    assert win.topic.text() == "Welcome to #test"

    # sending (echo-message) and receiving with IRC formatting and links
    win._submit("hola desde xIRC")
    wait_until(lambda: "hola desde xIRC" in doc_text(win, net.id, "#test"))
    srv.send(":op!u@h PRIVMSG #test :\x02negrita\x02 mira https://example.org/a_(b) y #otro")
    wait_until(lambda: "negrita" in doc_text(win, net.id, "#test"))
    html = win.buffers[(net.id, "#test")].document.toHtml()
    assert 'href="https://example.org/a_(b)"' in html
    assert "xchan:%23otro" in html
    assert "<script" not in html

    # HTML injection is escaped
    srv.send(":op!u@h PRIVMSG #test :<b>no</b><script>alert(1)</script>")
    wait_until(lambda: "<script>alert(1)</script>" in doc_text(win, net.id, "#test"))

    # highlight in another buffer -> activity marker
    win.select_buffer(net.id, "")
    srv.send(":op!u@h PRIVMSG #test :tester: ¿estás?")
    wait_until(lambda: win.buffers[(net.id, "#test")].unread >= 1)
    assert win.buffers[(net.id, "#test")].activity == 3

    # private message opens a query
    srv.send(":amigo!a@h PRIVMSG tester :privado 🚀")
    wait_until(lambda: (net.id, "amigo") in win.buffers)
    assert win.buffers[(net.id, "amigo")].kind == BufferKind.QUERY

    # tab completion uses channel users
    win.select_buffer(net.id, "#test")
    win.input.setText("hal")
    win.input.setCursorPosition(3)
    win.input._complete()
    assert win.input.text() == "half: "
    win.input.setText("/jo")
    win.input.setCursorPosition(3)
    win.input._complete()
    assert win.input.text() == "/join "

    # input history
    win.input.history = ["uno", "dos"]
    win.input.setText("borrador")
    QTest.keyClick(win.input, Qt.Key_Up)
    assert win.input.text() == "dos"
    QTest.keyClick(win.input, Qt.Key_Down)
    assert win.input.text() == "borrador"

    # channel list dialog
    srv.send(":fake.server 321 tester Channel :Users Name")
    srv.send(":fake.server 322 tester #uno 10 :primero")
    srv.send(":fake.server 322 tester #dos 3 :segundo")
    srv.send(":fake.server 323 tester :End")
    wait_until(lambda: net.id in win.channel_list_dialogs and win.channel_list_dialogs[net.id].model.rowCount() == 2)
    dlg = win.channel_list_dialogs[net.id]
    dlg.search.setText("segun")
    assert dlg.proxy.rowCount() == 1

    # preferences: switch theme, hide join/part, save and re-render
    from xirc.ui.dialogs.preferences import PreferencesDialog
    pd = PreferencesDialog(win)
    pd.theme.setCurrentIndex(1)
    pd.hide_joinpart.setChecked(True)
    pd._save()
    assert manager.config.preferences.theme == "light"
    assert "Has entrado" not in doc_text(win, net.id, "#test")
    reloaded = ConfigStore(manager.store.directory).load()
    assert reloaded.preferences.theme == "light" and reloaded.preferences.hide_joinpart

    # network list dialog opens
    from xirc.ui.dialogs.network_list import NetworkListDialog
    nl = NetworkListDialog(win)
    assert nl.list.count() == 1
    nl.close()

    # search
    win.show_search()
    win.search_edit.setText("negrita")
    win._find(False)
    assert win.search_status.text() == ""

    # /clear and closing a channel sends PART
    win._submit("/clear")
    wait_until(lambda: doc_text(win, net.id, "#test") == "")
    win.close_buffer(net.id, "#test")
    wait_until(lambda: (net.id, "#test") not in win.buffers)
    srv.run(srv.server.wait_for("PART #test"))

    # chat log written to disk
    log_file = manager.chatlog.path_for("FakeNet", "#test")
    assert log_file.exists() and "hola desde xIRC" in log_file.read_text(encoding="utf-8")

    # disconnect
    manager.disconnect(net.id)
    wait_until(lambda: win.net_state[net.id]["state"] == ConnState.DISCONNECTED)


def test_tools_windows(env, tmp_path):
    win, manager, srv, net = env
    net.monitor = ["amigo"]
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #tools")
    wait_until(lambda: (net.id, "#tools") in win.buffers and len(win.buffers[(net.id, "#tools")].users) >= 5)

    # URL grabber captures links
    srv.send(":op!u@h PRIVMSG #tools :mirad https://xirc.example/doc y www.ejemplo.org.")
    wait_until(lambda: len(win.urls) == 2)
    assert [u[4] for u in win.urls] == ["https://xirc.example/doc", "www.ejemplo.org"]
    w = win.show_tool("urls")
    assert w.table.rowCount() == 2

    # watched nicks window reflects MONITOR status
    srv.send(":fake.server 730 tester :amigo!a@h")
    wait_until(lambda: win.monitor_status.get((net.id, "amigo"), (False,))[0])
    nw = win.show_tool("notify")
    assert nw.table.item(0, 1).text() == "Conectado"

    # incoming DCC offer opens the transfers window and can be accepted from it
    import asyncio
    import struct

    data = b"datos" * 2000

    async def serve():
        async def handler(r, w):
            w.write(data)
            await w.drain()
            while True:
                b = await r.read(4)
                if not b or struct.unpack(">I", b[-4:])[0] >= len(data):
                    break
            w.close()
        server = await asyncio.start_server(handler, "127.0.0.1", 0)
        return server, server.sockets[0].getsockname()[1]
    server, port = srv.run(serve())
    manager.prefs.dcc_download_dir = str(tmp_path / "descargas")
    srv.send(f":amigo!a@h PRIVMSG tester :\x01DCC SEND foto.png 2130706433 {port} {len(data)}\x01")
    wait_until(lambda: "dcc" in win._tool_windows and win._tool_windows["dcc"].table.rowCount() == 1)
    dw = win._tool_windows["dcc"]
    dw.table.selectRow(0)
    assert dw.b_accept.isEnabled()
    dw.b_accept.click()
    wait_until(lambda: any(i.state == "done" for i in win.dcc_infos.values()))
    assert (tmp_path / "descargas" / "foto.png").read_bytes() == data
    srv.run(_close(server))

    # plugins window lists installed plugins
    pw = win.show_tool("plugins")
    assert pw.table.rowCount() == 0

    # spell checking underlines unknown words but not channel nicks
    from xirc.spell import SpellChecker
    win.spell = SpellChecker(["es"])
    win.spell.load_sync()
    win.input.set_spell(win.spell, True)
    win.select_buffer(net.id, "#tools")
    win.input.setText("hola cassa half")
    win.input.rehighlight()
    block = win.input.document().firstBlock()
    underlined = {r.start: r.length for r in block.layout().formats()}
    assert underlined == {5: 5}


async def _close(server):
    server.close()


def test_modern_ui_features(env, tmp_path):
    win, manager, srv, net = env
    p = manager.prefs
    p.message_style = "modern"
    p.show_avatars = True                 # the fake network shares profile pictures (draft/metadata-2)
    p.collapse_joinpart = True
    win.apply_preferences()
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #m")
    wait_until(lambda: (net.id, "#m") in win.buffers and len(win.buffers[(net.id, "#m")].users) >= 5)
    buf = win.buffers[(net.id, "#m")]

    # consecutive joins/parts collapse into one summary line
    before = buf.document.blockCount()
    for n in ("ana", "luis", "eva"):
        srv.send(f":{n}!u@h JOIN #m")
    srv.send(":luis!u@h PART #m :adiós")
    wait_until(lambda: "1 salida" in buf.document.toPlainText())
    assert "3 entradas (ana, luis, eva)" in buf.document.toPlainText()
    assert buf.document.blockCount() == before + 1

    # grouped messages with avatar, message anchors for replies/reactions
    srv.send("@msgid=a1 :ana!u@h PRIVMSG #m :primer mensaje")
    srv.send("@msgid=a2 :ana!u@h PRIVMSG #m :segundo mensaje")
    wait_until(lambda: "segundo mensaje" in buf.document.toPlainText())
    html = buf.document.toHtml()
    assert html.count("avatar:ana") == 1   # only the first message of the group has a header
    assert "xmsg:a1" in html
    win.select_buffer(net.id, "#m")
    win._start_reply("a1", "ana", "primer mensaje")
    assert win.reply_banner.isVisibleTo(win)
    win._submit("te respondo")
    wait_until(lambda: "te respondo" in buf.document.toPlainText())
    srv.send("@+draft/react=👍;+draft/reply=a2 :luis!u@h TAGMSG #m")
    wait_until(lambda: "luis ha reaccionado 👍" in buf.document.toPlainText())

    # unread marker line when coming back to a buffer
    win.select_buffer(net.id, "")
    srv.send(":eva!u@h PRIVMSG #m :mientras no estabas")
    wait_until(lambda: "Mensajes nuevos" in buf.document.toPlainText())

    # typing indicator
    win.select_buffer(net.id, "#m")
    srv.send("@+typing=active :eva!u@h TAGMSG #m")
    wait_until(lambda: "eva está escribiendo" in win.typing_label.text())

    # emoji shortcodes and completion
    assert "🚀" in win._completions(":rock", False, False)

    # history search finds stored messages
    from xirc.ui.dialogs.search import SearchDialog
    d = SearchDialog(win, "segundo")
    assert d.table.rowCount() >= 1
    d.close()

    # command palette lists windows and actions
    from xirc.ui.dialogs.palette import CommandPalette
    pal = CommandPalette(win)
    pal.edit.setText("#m")
    assert pal.list.count() >= 1
    pal.close()

    # detached window shares the same document
    win.detach_current()
    assert win.detached and win.detached[-1].centralWidget() is not None

    # operator panel requests the ban list and shows entries
    win.show_channel_ops()
    srv.run(srv.server.wait_for("MODE #m +b"))
    srv.send(":fake.server 367 tester #m *!*@malo op!o@h 1767225600")
    dlg = win._tool_windows[f"ops:{net.id}:#m"]
    wait_until(lambda: dlg.lists["b"].rowCount() == 1)

    # theme gallery: switch to light, logo follows the theme
    win._set_theme("light")
    assert not win.colors.dark and win.logo_label.pixmap() is not None


def test_script_editor_and_wizard(env, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warnings.append(a[2]))
    win, manager, srv, net = env
    manager.scripts.directory = tmp_path / "scripts"
    from xirc.ui.dialogs.script_editor import ScriptEditor
    ed = ScriptEditor(win)
    ed.editor.setPlainText("alias hola { echo -a hola mundo }\n")
    ed._save()
    wait_until(lambda: manager.scripts.has_alias("hola"))
    ed.editor.setPlainText("alias roto {\n")
    assert ed._check()
    ed.editor.document().setModified(False)
    ed.close()

    from xirc.ui.dialogs.wizard import FirstRunWizard
    w = FirstRunWizard(win)
    # the line copied from the xBNC panel fills everything but the password
    w.bnc.paste.setText("/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD")
    w.bnc._from_paste()
    assert (w.bnc.host.text(), w.bnc.port.value(), w.bnc.tls.isChecked()) == ("bnc.example.com", 6697, True)
    assert (w.bnc.user.text(), w.bnc.networks.text(), w.bnc.device.text()) == ("alice", "ExampleNet", "xirc")
    assert w.bnc.password.text() == "" and w.bnc.paste.text() == ""
    assert "alice/ExampleNet@xirc:YOUR_PASSWORD" in w.bnc.preview.text()
    w.bnc.networks.setText("ExampleNet, SecondNet")
    w._finish()
    assert not w.result_networks and warnings   # no password yet: nothing created, the user is told
    w.bnc.password.setText("clave")
    w._finish()
    created = w.result_networks
    assert [n.bnc_network for n in created] == ["ExampleNet", "SecondNet"]
    assert all(n.kind == "xbnc" and n.servers[0].port == 6697 and n.servers[0].tls for n in created)
    assert all(manager.secrets.get(n.id, "server_password") == "clave" for n in created)
    assert manager.config.first_run_done

    # direct connection to a known network with an existing account (QuakeNet: Q, no TLS)
    w = FirstRunWizard(win)
    w.opt_irc.setChecked(True)
    w.i_net.setCurrentIndex(w.i_net.findText("QuakeNet"))
    w.i_nick.setText("pepe")
    w.i_mode.setCurrentIndex(w.i_mode.findData("login"))
    assert not w.i_mode.model().item(2).isEnabled()     # QuakeNet has no NickServ registration
    w.i_account.setText("pepeq")
    w.i_pw.setText("secreto")
    w._finish()
    q = w.result_network
    assert q.auth_method == "service" and q.auth_service == "Q@CServe.quakenet.org" and q.user_modes == "+x"
    assert q.servers[0].port == 6667 and not q.servers[0].tls
    assert manager.secrets.get(q.id, "auth_password") == "secreto"


def test_modern_look(env):
    """Icons, unread badges, grouped user list and paragraph formats of the modern style."""
    from xirc.ui import icons
    from xirc.ui.panels import ROLE_GROUP, ROLE_UNREAD
    from xirc.ui.render import AVATAR_W
    win, manager, srv, net = env
    for name in icons.names():
        assert not icons.pixmap(name, "#7fd41f").isNull()
    assert all(not b.icon().isNull() for b in win.header_buttons.values())
    p = manager.prefs
    p.message_style = "modern"
    win.apply_preferences()
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #look")
    wait_until(lambda: (net.id, "#look") in win.buffers and len(win.buffers[(net.id, "#look")].users) >= 5)
    buf = win.buffers[(net.id, "#look")]
    srv.send(":ana!u@h PRIVMSG #look :hola, esto es una prueba")
    wait_until(lambda: "esto es una prueba" in buf.document.toPlainText())
    last = buf.document.lastBlock().blockFormat()
    assert last.leftMargin() == 0                   # no pictures by default: no column for them
    p.show_avatars = True
    win.apply_preferences()
    srv.send(":bea!u@h PRIVMSG #look :y ahora con fotos")
    wait_until(lambda: "con fotos" in buf.document.toPlainText())
    last = buf.document.lastBlock().blockFormat()
    assert last.leftMargin() == AVATAR_W and last.textIndent() == -AVATAR_W   # text aligned with the nick
    win.select_buffer(net.id, "")
    srv.send(":ana!u@h PRIVMSG #look :uno")
    srv.send(":ana!u@h PRIVMSG #look :dos")
    item = win.tree.items[(net.id, "#look")]
    wait_until(lambda: (item.data(0, ROLE_UNREAD) or (0,))[0] >= 2)
    assert "2" not in item.text(0)          # the count is drawn as a badge, not in the name
    win.select_buffer(net.id, "#look")
    groups = [win.userlist.list.item(i).data(ROLE_GROUP) for i in range(win.userlist.list.count())]
    assert "Operadores" in groups or "Usuarios" in groups
    assert win.chan_title.text() == "#look"


def test_scroll_back_loads_older_history(env):
    """Scrolling to the top shows older messages from the local history; back at the bottom, the
    chat returns to its normal size."""
    from datetime import datetime, timedelta, timezone
    win, manager, srv, net = env
    h = manager.history
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(650):
        h.add(net.id, "FakeNet", "#viejo", "#viejo", t0 + timedelta(minutes=i), "privmsg", f"u{i % 7}",
              f"mensaje antiguo {i}")
    manager.prefs.load_scrollback_lines = 50
    manager.prefs.max_scrollback = 300
    win.apply_preferences()
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #viejo")
    wait_until(lambda: (net.id, "#viejo") in win.buffers and len(win.buffers[(net.id, "#viejo")].users) >= 5)
    buf = win.buffers[(net.id, "#viejo")]
    wait_until(lambda: "Welcome to #viejo" in buf.document.toPlainText())
    QTest.qWait(200)
    shown = buf.document.toPlainText()
    # the join and the topic are already in the history when the window opens: shown once, not twice
    assert shown.count("Has entrado en #viejo") == 1 and shown.count("Welcome to #viejo") == 1, shown[-400:]
    assert "mensaje antiguo 649" in buf.document.toPlainText()
    assert "mensaje antiguo 599" not in buf.document.toPlainText()
    for _i in range(3):
        win.chat.top_reached.emit()
    text = buf.document.toPlainText()
    assert "mensaje antiguo 0\n" in text + "\n" or "mensaje antiguo 0" in text.split("mensaje antiguo 1")[0]
    assert text.index("mensaje antiguo 10") < text.index("mensaje antiguo 600") < text.index("mensaje antiguo 649")
    assert buf.expanded and buf.document.blockCount() > 600
    win.chat.top_reached.emit()                        # nothing older left
    assert buf.history_exhausted
    win.chat.scroll_to_bottom()
    win.chat.bottom_reached.emit()
    QTest.qWait(50)
    assert not buf.expanded and buf.document.blockCount() <= 300
    assert "mensaje antiguo 649" in buf.document.toPlainText()


def test_accessible_texts(env):
    """Screen readers hear the unread count and the user's rank even though they are drawn."""
    from xirc.ui.panels import accessible_label
    win, manager, srv, net = env
    assert accessible_label("#c", 3, True) == "#c, 3 sin leer, con mención"
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #acc")
    wait_until(lambda: (net.id, "#acc") in win.buffers and len(win.buffers[(net.id, "#acc")].users) >= 5)

    def spoken():
        return [win.userlist.list.item(i).data(Qt.AccessibleTextRole) for i in range(win.userlist.list.count())]
    wait_until(lambda: "op, operador" in spoken() and "voiced, con voz" in spoken())
    win.select_buffer(net.id, "")
    srv.send(":ana!u@h PRIVMSG #acc :hola")
    item = win.tree.items[(net.id, "#acc")]
    wait_until(lambda: "sin leer" in (item.data(0, Qt.AccessibleTextRole) or ""))


def test_network_editor_xbnc_and_logins(env, monkeypatch):
    """The network editor builds the xBNC login like the panel and shows only the fields each login needs."""
    from PySide6.QtWidgets import QMessageBox
    from xirc.ui.dialogs.network_edit import NetworkEditDialog
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warnings.append(a[2]))
    win, manager, srv, net = env
    n = NetworkConfig(name="nueva", servers=[ServerEntry("irc.example.org", 6697, True)], nick="tester")
    d = NetworkEditDialog(n, manager.secrets, win, known_hosts=manager.known_hosts)
    d.show()
    d.kind.setCurrentIndex(d.kind.findData("xbnc"))
    assert not d.bnc_box.isHidden() and d.server_pw.isHidden()
    d.bnc_paste.setText("/server bnc.example.com +6697 alice/ExampleNet@xirc:secreto")
    d._bnc_from_paste()
    assert (d.bnc_user.text(), d.bnc_network.text(), d.bnc_device.text()) == ("alice", "ExampleNet", "xirc")
    assert d._read_servers()[0].host == "bnc.example.com" and d._read_servers()[0].port == 6697
    assert "alice/ExampleNet@xirc:YOUR_PASSWORD" in d.bnc_preview.text()
    assert "/server bnc.example.com +6697" in d.bnc_preview.text()
    d._save()
    assert not warnings, warnings
    assert n.kind == "xbnc" and n.bnc_network == "ExampleNet" and n.has_server_password
    assert manager.secrets.get(n.id, "server_password") == "secreto"

    # QuakeNet-style services login: the target and message appear only for that method
    q = NetworkConfig(name="QuakeNet", servers=[ServerEntry("irc.quakenet.org", 6667, False)], nick="tester")
    d = NetworkEditDialog(q, manager.secrets, win)
    d.show()
    d.auth.setCurrentIndex(d.auth.findData("service"))
    assert not d.service_row.isHidden() and not d.auth_command.isHidden() and d.loc_flags.isHidden()
    d.service_examples.setCurrentIndex(1)
    d._service_example(1)
    assert d.auth_service.text() == "Q@CServe.quakenet.org"
    d.auth_user.setText("cuentaq")
    d._save()
    assert warnings and "contraseña" in warnings[-1]          # a login method needs its password
    d.auth_pw.setText("pw")
    d.user_modes.setText("+x")
    d._save()
    assert q.auth_method == "service" and q.auth_command == "AUTH {account} {password}" and q.user_modes == "+x"
    d.auth.setCurrentIndex(d.auth.findData("undernet_loc"))
    assert not d.loc_flags.isHidden() and d.service_row.isHidden()


def test_closing_a_network_closes_it_for_good(env, monkeypatch):
    """Closing a connected network disconnects it and closes it and its channels; the disconnection's last
    messages do not open it again, and connecting it again does."""
    from PySide6.QtWidgets import QMessageBox
    win, manager, srv, net = env
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #test")
    wait_until(lambda: (net.id, "#test") in win.buffers)
    win.close_buffer(net.id, "")
    QTest.qWait(1200)
    QCoreApplication.processEvents()
    assert [k for k in win.buffers if k[0] == net.id] == []
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    assert (net.id, "") in win.buffers


def test_my_xbnc_panel(env, monkeypatch):
    """xBNC → My xBNC: paste several lines, see them grouped by account, change an account's password."""
    from PySide6.QtWidgets import QDialogButtonBox, QInputDialog
    from xirc.ui.dialogs.xbnc_accounts import PasteConnectionsDialog, XbncAccountsDialog
    win, manager, srv, net = env
    paste = PasteConnectionsDialog(manager, win)
    paste.text.setPlainText("/server bnc.example.com +6697 alice/ExampleNet@laptop:pw1\n"
                            "/server bnc.example.com +6697 alice/SecondNet@laptop:pw1\n"
                            "/server other.example.net +7000 bob/OFTC@laptop:pw2\n"
                            "/server bad.example.org +6697 eve@laptop:pw")
    ok = paste.buttons.button(QDialogButtonBox.Ok)
    assert not ok.isEnabled() and paste.rows.item(0).text().startswith("✗ ")     # the row to fix comes first
    paste.text.setPlainText("\n".join(paste.text.toPlainText().splitlines()[:3]))
    assert ok.isEnabled() and ok.text().endswith("3")
    paste.connect_now.setChecked(False)
    paste._ok()
    assert paste.text.toPlainText() == ""                                       # no password left on screen
    created, _updated = paste.result
    assert len(created) == 3
    d = XbncAccountsDialog(win)
    assert d.tree.topLevelItemCount() == 2 and d.tree.topLevelItem(0).childCount() == 2
    assert d.summary.text() == "3 conexiones en 2 cuentas"
    d.tree.setCurrentItem(d.tree.topLevelItem(0))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("nueva", True)))
    d._password()
    assert manager.secrets.get(created[1].id, "server_password") == "nueva"
    assert manager.secrets.get(created[2].id, "server_password") == "pw2"
    d.close()


def test_server_introduction_is_folded_and_opens(env):
    """The MOTD (often figlet art) is one line until you click it; opened, it is drawn in a fixed-width
    font with its spaces kept, so the drawing is readable."""
    from PySide6.QtCore import QUrl
    from xirc.core.session import SERVER
    win, manager, srv, net = env
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    buf = win.buffers[(net.id, SERVER)]
    wait_until(lambda: "Información del servidor y mensaje del día (" in buf.document.toPlainText())
    QTest.qWait(100)
    text = buf.document.toPlainText()
    assert "ñandú" not in text and "Welcome to FakeNet" in text      # folded; the welcome stays visible
    assert text.count("Información del servidor y mensaje del día") == 1
    win.current = (net.id, SERVER)
    from urllib.parse import quote
    block = quote(render_mod.motd_block_id(next(e for e in buf.records if e.kind == "motd")), safe="")
    win._link_clicked(QUrl("xmotd:" + block))
    text = buf.document.toPlainText()
    assert "Hola ñandú" in text and "ocultar" in text
    assert "\\ \\/ /| | _ \\/ __|" in text.replace("\u00a0", " ")     # every space of the drawing kept
    html = buf.document.toHtml()
    assert "font-family" in html and render_mod.MONO_FAMILY in html
    win._link_clicked(QUrl("xmotd:" + block))      # fold it again
    assert "ñandú" not in buf.document.toPlainText()
    manager.prefs.motd_display = "full"
    win.apply_preferences()
    assert "Hola ñandú" in buf.document.toPlainText()
    assert "Información del servidor" not in buf.document.toPlainText()
    manager.prefs.motd_display = "hidden"
    win.apply_preferences()
    assert "ñandú" not in buf.document.toPlainText() and "Información del servidor" not in buf.document.toPlainText()


def test_introduction_stays_one_line_with_lines_in_between(env):
    """Undernet puts notices and status lines between parts of its introduction: still one folded line,
    with the right count, where the introduction started."""
    from datetime import datetime, timezone
    from xirc.core import events as ev
    from xirc.core.session import SERVER
    win, manager, srv, net = env
    now = datetime.now(timezone.utc)

    def line(kind, text, block=""):
        win.on_event(ev.ChatLine(net.id, SERVER, kind, text, now, block=block))

    line("motd", "Your host is dallas.example.net", "intro-1")
    line("motd", "There are 10 users", "intro-1")
    line("info", "Welcome to the network")                 # not part of it
    line("motd", "- Message of the day -", "intro-1")
    line("motd", "-  __  __", "intro-1")
    line("motd_end", "dallas.example.net", "intro-1")
    text = win.buffers[(net.id, SERVER)].document.toPlainText()
    assert text.count("Información del servidor y mensaje del día") == 1
    assert "(4 líneas)" in text and "Welcome to the network" in text
    assert text.index("Información del servidor") < text.index("Welcome to the network")


def test_profile_pictures(env, monkeypatch):
    """IRCv3 metadata: the picture someone published is shown next to their messages, yours is published,
    and on a network that does not share pictures there is no column for them."""
    from PySide6.QtGui import QColor, QImage
    from xirc.ui import avatars
    win, manager, srv, net = env
    red = QImage(80, 80, QImage.Format_ARGB32)
    red.fill(QColor("#ff0000"))
    asked = []
    monkeypatch.setattr(avatars, "fetch", lambda url: (asked.append(url), red)[1])
    p = manager.prefs
    p.message_style = "modern"
    p.show_avatars = True
    p.avatar_url = "https://pics.example/{size}/me.png"
    win.apply_preferences()
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    wait_until(lambda: ("tester", "avatar", "https://pics.example/{size}/me.png") in srv.server.metadata_sets)
    win._submit("/join #pics")
    wait_until(lambda: (net.id, "#pics") in win.buffers and len(win.buffers[(net.id, "#pics")].users) >= 5)
    buf = win.buffers[(net.id, "#pics")]
    srv.send(":fake.server METADATA ana avatar * :https://pics.example/{size}/ana.png")
    srv.send(":fake.server METADATA bob avatar * :http://insecure.example/bob.png")   # never downloaded
    srv.send(":ana!u@h PRIVMSG #pics :mi foto")
    wait_until(lambda: "mi foto" in buf.document.toPlainText())
    wait_until(lambda: "https://pics.example/{size}/ana.png" in win.avatar_fetcher.done, timeout=5)
    QTest.qWait(600)                                  # the redraw after the pictures arrive
    img = buf.document.resource(QTextDocument.ImageResource, QUrl("avatar:ana"))
    assert img is not None and QImage(img).pixelColor(28, 28).red() > 200       # the photo, not the initial
    assert asked == ["https://pics.example/{size}/ana.png"]
    assert win.avatar_urls.get((net.id, "bob")) is None
    # the server stops sharing pictures (another network): no column
    from xirc.core import events as ev
    win.on_event(ev.AvatarSupport(net.id, False))
    srv.send(":ana!u@h PRIVMSG #pics :sin fotos")
    wait_until(lambda: "sin fotos" in buf.document.toPlainText())
    assert buf.document.lastBlock().blockFormat().leftMargin() == 0


def test_networks_fold_in_the_list(env, tmp_path):
    """Each network folds with its arrow (or a double click, or ←/→): its windows hide, one badge counts their
    unread messages, the window you are in stays the same, and the list remembers it."""
    from PySide6.QtCore import QPoint
    from xirc.core.session import SERVER
    win, manager, srv, net = env
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    for ch in ("#uno", "#dos"):
        win._submit(f"/join {ch}")
        wait_until(lambda ch=ch: (net.id, ch) in win.buffers and len(win.buffers[(net.id, ch)].users) >= 5)
    win.select_buffer(net.id, "#uno")
    top = win.tree.items[(net.id, SERVER)]
    child = win.tree.items[(net.id, "#dos")]
    # click on the arrow: folds, and you are still in #uno
    rect = win.tree.visualItemRect(top)
    QTest.mouseClick(win.tree.viewport(), Qt.LeftButton, pos=QPoint(rect.left() + 13, rect.center().y()))
    assert not top.isExpanded() and child.parent() is top
    assert net.id in win.tree.folded and win.current == (net.id, "#uno")
    assert manager.prefs.folded_networks == [net.id]                    # remembered
    # messages in its windows: one badge on the network
    srv.send(":ana!u@h PRIVMSG #dos :hola")
    srv.send(":ana!u@h PRIVMSG #dos :otra")
    wait_until(lambda: win.buffers[(net.id, "#dos")].unread == 2)
    assert win.tree.folded_unread(win.tree.indexFromItem(top)) == (2, False)
    # Ctrl+PgDown goes through what you see: not into the folded network's other windows
    order = win.tree.ordered(visible_only=True)
    assert (net.id, "#dos") not in order and (net.id, SERVER) in order
    # going to one of its windows (Alt+A, a mention…) unfolds it
    win._next_unread()
    assert top.isExpanded() and win.current == (net.id, "#dos") and net.id not in win.tree.folded
    # the View menu: fold all / unfold all
    win._actions["fold_networks"].trigger()
    assert not top.isExpanded()
    win._actions["unfold_networks"].trigger()
    assert top.isExpanded()
    # a new window that opens by itself (a private message) does not unfold it; its badge counts it
    win.tree.set_folded(net.id, True)
    srv.send(":carla!u@h PRIVMSG tester :hola, ¿estás?")
    wait_until(lambda: (net.id, "carla") in win.buffers)
    QTest.qWait(200)
    if win.current != (net.id, "carla"):
        assert not top.isExpanded()
        assert win.tree.folded_unread(win.tree.indexFromItem(top))[0] >= 1


def test_compact_style_is_the_default(env):
    """Compact: messages grouped by person, no picture column, groups close together; pictures only in the
    modern style."""
    win, manager, srv, net = env
    assert manager.prefs.message_style == "compact"
    manager.prefs.show_avatars = True                     # even on: compact draws no pictures
    win.apply_preferences()
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #compacto")
    wait_until(lambda: (net.id, "#compacto") in win.buffers and len(win.buffers[(net.id, "#compacto")].users) >= 5)
    buf = win.buffers[(net.id, "#compacto")]
    srv.send(":ana!u@h PRIVMSG #compacto :primera")
    srv.send(":ana!u@h PRIVMSG #compacto :segunda")
    srv.send(":bea!u@h PRIVMSG #compacto :otra persona")
    wait_until(lambda: "otra persona" in buf.document.toPlainText())
    text = buf.document.toPlainText()
    assert text.count("ana") == 1                         # one header for ana's two messages
    blocks = [buf.document.findBlockByNumber(i) for i in range(buf.document.blockCount())]
    assert all(b.blockFormat().leftMargin() == 0 for b in blocks if b.text().strip())
    head = next(b for b in blocks if b.text().replace("\xa0", " ").startswith("[ bea ]"))
    assert head.blockFormat().topMargin() == 5            # groups closer than the modern style's 10
    assert buf.document.resource(QTextDocument.ImageResource, QUrl("avatar:ana")) is None


def test_status_bar_counts_the_users(env):
    """The user count in the status bar follows the list when the names arrive after the window opens."""
    win, manager, srv, net = env
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #cuenta")
    # the whole list (the fake server sends 5 names), not just ourselves when we join
    wait_until(lambda: (net.id, "#cuenta") in win.buffers and len(win.buffers[(net.id, "#cuenta")].users) >= 5)
    win.select_buffer(net.id, "#cuenta")
    n = len(win.buffers[(net.id, "#cuenta")].users)
    wait_until(lambda: f"· {n} usuarios" in win.status_text.text())
    srv.send(":nuevo!u@h JOIN #cuenta")
    wait_until(lambda: f"· {n + 1} usuarios" in win.status_text.text())


def test_preferences_search(env):
    """Typing in the search box keeps only the sections with that option, marks it and opens its page."""
    from PySide6.QtCore import Qt as _Qt
    from xirc.ui.dialogs.preferences import PreferencesDialog
    win, manager, srv, net = env
    d = PreferencesDialog(win)
    d.show()
    QTest.qWait(50)
    shown = lambda: [d.nav.item(r).text().strip() for r in range(d.nav.count())        # noqa: E731
                     if not d.nav.item(r).isHidden() and d.nav.item(r).data(_Qt.UserRole) is not None]
    assert len(shown()) == 12
    d.search.setText("fotos de perfil")
    assert shown() == ["Apariencia"] and d.tabs.currentIndex() == 0
    assert d.avatars.property("searchMatch") is True
    d.search.setText("CTCP VERSION")                     # accents and case do not matter
    assert shown() == ["Avanzado"] and d.ctcp_version.property("searchMatch") is True
    assert d.avatars.property("searchMatch") is False
    d.search.setText("no existe esta opción")
    assert shown() == [] and d.no_match.isVisible()
    d.search.clear()
    assert len(shown()) == 12 and not d.no_match.isVisible()
    assert d.minimumWidth() <= 800                        # fits small screens
    d.reject()


def test_import_from_hexchat_dialog(env, tmp_path):
    from PySide6.QtCore import Qt as _Qt
    from xirc.ui.dialogs.import_other import ImportOtherDialog
    win, manager, srv, net = env
    (tmp_path / "servlist.conf").write_text("N=ExampleNet\nI=alice\nF=4\nS=irc.example.org/6697\nJ=#xirc\n\n"
                                            "N=SecondNet\nI=alice\nS=irc.other.example/6667\n", encoding="utf-8")
    d = ImportOtherDialog(win)
    d.source.setCurrentIndex(0)
    d.folder.setText(str(tmp_path))
    d._read()
    assert d.list.count() == 2 and "1 canal" in d.list.item(0).text()
    d.list.item(1).setCheckState(_Qt.Unchecked)            # only the first one
    d._apply()
    assert [n.name for n in d.added] == ["ExampleNet"]
    assert manager.config.network(d.added[0].id).autojoin == ["#xirc"]
    d2 = ImportOtherDialog(win)
    d2.folder.setText(str(tmp_path))
    d2._read()
    assert "ya está en xIRC" in d2.list.item(0).text() and not (d2.list.item(0).flags() & _Qt.ItemIsEnabled)


def test_mentions_view(env):
    """Every message that mentions you, from every network, in one window; also from the status bar."""
    win, manager, srv, net = env
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #menciones")
    wait_until(lambda: (net.id, "#menciones") in win.buffers and len(win.buffers[(net.id, "#menciones")].users) >= 5)
    from xirc.core.session import SERVER
    win.select_buffer(net.id, SERVER)
    srv.send(":ana!u@h PRIVMSG #menciones :tester: ¿estás?")
    srv.send(":ana!u@h PRIVMSG #menciones :esto no te menciona")
    wait_until(lambda: "menciones</a>" in win.activity_label.text())
    win.activity_label.linkActivated.emit("mentions")
    d = win._mentions_dialog
    wait_until(lambda: d.table.rowCount() >= 1)
    texts = [d.table.item(r, 4).text() for r in range(d.table.rowCount())]
    assert any("¿estás?" in t for t in texts) and not any("no te menciona" in t for t in texts)
    d.close()


def test_event_pump_keeps_order_and_yields_to_the_window(qapp):
    """A burst of events is handled in order, in slices, so the window can paint between them."""
    from PySide6.QtCore import QCoreApplication
    from xirc.ui.main_window import Bridge
    bridge = Bridge()
    got = []
    slices = []

    def handler(ev):
        got.append(ev)
        end = time.perf_counter() + 0.0002      # 0.2 ms of work (time.sleep sleeps about 15 ms on Windows)
        while time.perf_counter() < end:
            pass
    bridge.event.connect(handler)
    for i in range(2000):
        bridge.event.emit(i)
    end = time.monotonic() + 20
    while len(got) < 2000 and time.monotonic() < end:
        before = len(got)
        QCoreApplication.processEvents()
        if len(got) > before:
            slices.append(len(got) - before)
    assert got == list(range(2000))
    assert len(slices) > 1                       # not all in one go: the window got its turns


def test_xbnc_status_dialog_opens_and_keeps_the_token(env):
    """My xBNC → Status…: the window opens for an account, and the token goes to the password store."""
    from xirc.config.settings import NetworkConfig, ServerEntry
    from xirc.ui.dialogs.xbnc_status import TOKEN_KIND, XbncStatusDialog, token_owner
    win, mgr, _srv, _net = env
    bnc = NetworkConfig(name="ExampleNet (xBNC)", kind="xbnc", bnc_user="alice", bnc_network="ExampleNet",
                        bnc_device="xirc", servers=[ServerEntry("bnc.example.com", 6697, True)],
                        bnc_panel_url="https://bnc.example.com:8443/")
    mgr.secrets.set(token_owner("bnc.example.com", "alice"), TOKEN_KIND, "xbnc_" + "A" * 43)
    dlg = XbncStatusDialog(win, bnc)
    assert "alice" in dlg.windowTitle() and dlg.url.text() == "https://bnc.example.com:8443/"
    assert dlg.token.text() == "xbnc_" + "A" * 43
    dlg.close()


def test_start_page_and_hints(env, monkeypatch):
    """With no conversation open xIRC shows the start page; a network window with nothing to do says what next."""
    from xirc.ui.dialogs import join as join_mod
    win, manager, srv, net = env
    win.show_home()
    assert win.center_stack.currentWidget() is win.home and win.current is None
    assert not win.home.card_join.isEnabled()                 # nothing connected yet
    assert net.id in win.home.rows and win.home.rows[net.id].text() == "Conectar"
    win.home.rows[net.id].click()                             # the "Connect" button of the network
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win.select_buffer(net.id, SERVER)
    assert win.center_stack.currentWidget() is win.chat_page
    assert win.hint_bar.isVisible() and "Entra en un canal" in win.hint_bar.label.text()
    opened = []
    monkeypatch.setattr(join_mod.JoinChannelDialog, "exec", lambda self: opened.append(self.nid) or 0)
    win.hint_bar.primary.click()
    assert opened == [net.id]
    win._submit("/join #hint")
    wait_until(lambda: (net.id, "#hint") in win.buffers and win.buffers[(net.id, "#hint")].joined)
    win.select_buffer(net.id, SERVER)
    assert not win.hint_bar.isVisible()                      # already in a channel: no hint
    win.show_home()
    assert win.home.card_join.isEnabled() and win.home.rows[net.id].text() == "Abrir"
    win.home.rows[net.id].click()
    assert win.current == (net.id, SERVER)
    # the logo goes back to the start page
    from PySide6.QtCore import QPoint
    QTest.mouseClick(win.logo_label, Qt.LeftButton, pos=QPoint(5, 5))
    assert win.center_stack.currentWidget() is win.home
    assert all(not b.icon().isNull() for b in win.header_buttons.values())
    assert win.header_buttons["join_channel"].toolButtonStyle() == Qt.ToolButtonTextBesideIcon
    titles = [a.text().replace("&", "") for a in win.menuBar().actions()]
    assert titles == ["xIRC", "Conversación", "Ver", "Herramientas", "xBNC", "Ayuda"]


def test_join_channel_dialog(env):
    from xirc.ui.dialogs.join import JoinChannelDialog, channel_name
    assert channel_name("xirc") == "#xirc" and channel_name("&local") == "&local" and channel_name(" #a b") == "#a"
    win, manager, srv, net = env
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    d = JoinChannelDialog(win, net.id)
    d.channel.setText("nuevo")
    d.always.setChecked(True)
    d.has_key.setChecked(True)
    d.key.setText("clave")
    d._join()
    wait_until(lambda: (net.id, "#nuevo") in win.buffers)
    assert "#nuevo clave" in manager.config.network(net.id).autojoin
    d = JoinChannelDialog(win, net.id)
    names = [d.mine.item(i).data(Qt.UserRole) for i in range(d.mine.count())]
    assert "#nuevo" in names                                 # your channels are offered
    d.mine.itemClicked.emit(d.mine.item(names.index("#nuevo")))
    assert d.channel.text() == "#nuevo"
    d.reject()


def test_wizard_custom_network_and_folded_options(env):
    """Any server can be typed in the assistant; folded options open when the search finds them."""
    from xirc.ui.dialogs.network_edit import NetworkEditDialog
    from xirc.ui.dialogs.preferences import PreferencesDialog
    from xirc.ui.dialogs.wizard import FirstRunWizard
    win, manager, srv, net = env
    w = FirstRunWizard(win, "irc")
    assert w.opt_irc.isChecked() and not w.opt_bnc.isChecked() and w.stack.currentIndex() == 1
    w.show()
    assert w.opt_irc.isVisible() and w.opt_bnc.isVisible()    # both tabs are always there
    w.opt_bnc.click()
    assert w.stack.currentIndex() == 0 and not w.opt_irc.isChecked()
    from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit
    texts = [x.text() for x in w.findChildren(QLabel) + w.findChildren(QAbstractButton)] + \
        [x.toolTip() + x.placeholderText() for x in w.findChildren(QLineEdit)]
    assert not any("mirc" in t.lower() for t in texts)       # no other client is named
    assert not w.bnc.more.button.isChecked() and not w.bnc.device.isVisible()
    w.opt_irc.click()
    w.i_net.setCurrentIndex(w.i_net.count() - 1)          # "Other network (type its address)"
    w.i_host.setText("irc.example.org")
    w.i_tls.setChecked(False)
    assert w.i_port.value() == 6667
    w.i_nick.setText("alice")
    w._finish()
    n = w.result_network
    assert n.name == "irc.example.org" and (n.servers[0].host, n.servers[0].port, n.servers[0].tls) == \
        ("irc.example.org", 6667, False)
    assert manager.config.networks[0] is n
    w = FirstRunWizard(win, "irc")                  # the network can be typed: case does not matter
    w.i_net.setEditText("rusnet")
    w.i_nick.setText("alice")
    w._finish()
    assert w.result_network.name == "RusNet" and w.result_network.fallback_encoding == "koi8-r"
    d = PreferencesDialog(win)
    assert not d.appearance_more.body.isVisible()
    assert "maria" in d.preview.toPlainText()
    d.style.setCurrentIndex(d.style.findData("classic"))
    assert "<@maria>" in d.preview.toPlainText()            # the preview follows the choices before saving
    d.search.setText("vistas previas de enlaces")
    assert d.appearance_more.button.isChecked()             # the search opened the folded options
    d.reject()
    e = NetworkEditDialog(net, manager.secrets, win)
    assert not e.general_more.button.isChecked()
    e.reject()


def test_update_installs_the_package_of_this_system(env, monkeypatch):
    """New release: the window offers "Install now" for the package of this installation, checks it and closes
    xIRC so that the helper can finish (here: the Windows installer)."""
    from concurrent.futures import Future
    from xirc.core import selfupdate, updates
    from xirc.ui import features
    win, manager, srv, net = env
    info = updates.ReleaseInfo("1.9.0", "v1.9.0", "notes", "https://github.com/x-bnc/xIRC/releases/tag/v1.9.0",
                               False, {"xIRC-1.9.0-setup.exe": "https://example.org/s.exe", "SHA256SUMS": "x"})
    monkeypatch.setattr(updates, "check_for_update", lambda repo, channel: info)
    monkeypatch.setattr(selfupdate, "install_kind", lambda: "windows-installer")
    seen = {}
    monkeypatch.setattr(updates, "download_verified",
                        lambda i, asset, folder, keys: seen.setdefault("asset", asset) and Path("/tmp/s.exe"))
    monkeypatch.setattr(selfupdate, "apply", lambda plan, path, work: seen.setdefault("kind", plan.kind) and "bye")

    def run(self):
        seen["buttons"] = [b.text() for b in self.findChildren(features.QPushButton)]
        self.clicked = next(b for b in self.findChildren(features.QPushButton) if b.text() == "Instalar ahora")
        return 1
    monkeypatch.setattr(features.NotesDialog, "exec", run)
    monkeypatch.setattr(features.QMessageBox, "information", staticmethod(lambda *a, **k: None))
    quits = []
    monkeypatch.setattr(win, "quit_app", lambda: quits.append(1))

    class Now:
        def __init__(self, max_workers=1):
            pass

        def submit(self, fn):
            f = Future()
            f.set_result(fn())
            return f

        def shutdown(self, wait=True):
            pass
    import concurrent.futures
    monkeypatch.setattr(concurrent.futures, "ThreadPoolExecutor", Now)
    win.check_updates(silent=True)
    wait_until(lambda: quits)
    assert "Instalar ahora" in seen["buttons"]
    assert seen["asset"] == "xIRC-1.9.0-setup.exe" and seen["kind"] == "windows-installer"


def test_plugins_update_themselves_from_the_catalog(env, tmp_path):
    import hashlib
    import json
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    win, manager, srv, net = env
    host = manager.plugins
    host.directory = tmp_path / "plugins"
    old = 'plugin = {name = "Dados", version = "1.0", permissions = {"commands"}}\nfunction setup(x) end\n'
    new = 'plugin = {name = "Dados", version = "1.1", permissions = {"commands"}}\nfunction setup(x) end\n'
    host.directory.mkdir(parents=True, exist_ok=True)
    (host.directory / "dados.lua").write_text(old, encoding="utf-8")
    manager.plugin_call("load", str(host.directory / "dados.lua"))
    wait_until(lambda: "dados" in host.plugins)
    site = tmp_path / "site"
    site.mkdir()
    (site / "dados.lua").write_bytes(new.encode())          # the same bytes as its sha256 (no CRLF on Windows)
    (site / "index.json").write_text(json.dumps({"catalog": 1, "plugins": [
        {"id": "dados", "version": "1.1", "language": "lua", "url": "dados.lua", "permissions": ["commands"],
         "sha256": hashlib.sha256(new.encode()).hexdigest()}]}), encoding="utf-8")
    http = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(site)))
    http.RequestHandlerClass.log_message = lambda *a: None
    threading.Thread(target=http.serve_forever, daemon=True).start()
    try:
        manager.prefs.plugin_catalog_url = f"http://127.0.0.1:{http.server_port}/index.json"
        manager.prefs.plugin_auto_update = True
        win.check_plugin_updates(silent=True)
        wait_until(lambda: "Plugins actualizados" in win.status_text.text(), timeout=10)
        assert (host.directory / "dados.lua").read_text(encoding="utf-8") == new
        wait_until(lambda: host.plugins.get("dados") is not None and host.plugins["dados"].version == "1.1")
    finally:
        http.shutdown()


def _squashed(dialog) -> list[str]:
    """Visible fields, buttons and check boxes lower than their text needs, and wrapped labels cut short."""
    from PySide6.QtWidgets import QLabel, QWidget
    from xirc.ui.theme import FIELD_TYPES
    out = []
    for w in dialog.findChildren(QWidget):
        if not w.isVisible() or w.objectName() in ("homeCard", "segment", "headerButton", "inputButton",
                                                    "moreOptions"):
            continue
        if isinstance(w, FIELD_TYPES) and w.height() < w.sizeHint().height() - 1:
            out.append(f"{type(w).__name__} {w.objectName() or getattr(w, 'text', lambda: '')()!r}: "
                       f"{w.height()} < {w.sizeHint().height()}")
        elif isinstance(w, QLabel) and w.wordWrap() and w.text() and w.height() < w.heightForWidth(w.width()) - 1:
            out.append(f"QLabel {w.text()[:40]!r}: {w.height()} < {w.heightForWidth(w.width())}")
    return out


def test_no_window_squashes_its_fields(env):
    """Every dialog, with every "More options" open and on every page: no field is lower than its text."""
    from PySide6.QtWidgets import QTabWidget
    from xirc.ui.dialogs.import_other import ImportOtherDialog
    from xirc.ui.dialogs.join import JoinChannelDialog
    from xirc.ui.dialogs.network_edit import NetworkEditDialog
    from xirc.ui.dialogs.network_list import NetworkListDialog
    from xirc.ui.dialogs.preferences import MoreOptions, PreferencesDialog
    from xirc.ui.dialogs.report_problem import ReportProblemDialog
    from xirc.ui.dialogs.wizard import FirstRunWizard
    from xirc.ui.dialogs.xbnc_setup import XbncSetupDialog
    win, manager, srv, net = env
    makers = {
        "wizard xbnc": lambda: FirstRunWizard(win, "xbnc"), "wizard irc": lambda: FirstRunWizard(win, "irc"),
        "add xbnc": lambda: XbncSetupDialog(manager, win), "preferences": lambda: PreferencesDialog(win),
        "network": lambda: NetworkEditDialog(net, manager.secrets, win), "join": lambda: JoinChannelDialog(win, net.id),
        "networks": lambda: NetworkListDialog(win), "import": lambda: ImportOtherDialog(win),
        "report": lambda: ReportProblemDialog(win),
    }
    problems = {}
    for name, make in makers.items():
        d = make()
        d.show()
        QTest.qWait(30)
        for more in d.findChildren(MoreOptions):
            more.set_open(True)
        QTest.qWait(60)
        tabs = [t for t in d.findChildren(QTabWidget)] or [None]
        for t in tabs:
            for i in range(t.count() if t is not None else 1):
                if t is not None:
                    t.setCurrentIndex(i)
                    QTest.qWait(30)
                for issue in _squashed(d):
                    problems.setdefault(name, []).append(issue)
        d.reject()
    for tool in ("dcc", "urls", "notify", "plugins"):
        w = win.show_tool(tool)
        QTest.qWait(30)
        problems.update({tool: _squashed(w)} if _squashed(w) else {})
        w.close()
    assert problems == {}, problems


def test_wrapped_label_measures_at_its_real_width(qapp):
    """The height is measured at the width the label really gets. When a window opens, Qt sends the label its
    first resize before the window counts as visible; measuring then at the label's own guess of its width left
    a wrong height that nothing corrected (the text was cut on Windows)."""
    from PySide6.QtCore import QCoreApplication, QSize
    from PySide6.QtGui import QResizeEvent
    from xirc.ui.fit import WrapLabel
    label = WrapLabel(" ".join(["Una frase bastante larga que ocupa varias líneas."] * 6))
    for width in (900, 180):
        assert label.heightForWidth(width) != label.heightForWidth(label.sizeHint().width())   # a real test
        label.resize(width, 40)
        QCoreApplication.sendEvent(label, QResizeEvent(QSize(width, 40), QSize(640, 480)))   # hidden, as at show
        assert not label.isVisible() and label.minimumHeight() == label.heightForWidth(width), width


def test_long_wrapped_text_is_never_cut(env, monkeypatch):
    """A long message (here the long Windows path of HexChat) keeps all its lines when the window is short: the
    list gives way or the window grows, the text is not cut (this failed on Windows)."""
    from pathlib import Path
    from xirc.core import importers
    from xirc.ui.dialogs.import_other import ImportOtherDialog
    win, manager, srv, net = env
    monkeypatch.setattr(importers, "hexchat_dir",
                        lambda: Path("C:\\Users\\runneradmin\\AppData\\Roaming\\HexChat"))  # no "/" to wrap at
    d = ImportOtherDialog(win)
    d.show()
    QTest.qWait(50)
    i = d.info                           # as it opens (the text was set before the window was shown)
    assert i.height() >= i.heightForWidth(i.width()) - 1, ("open", i.height(), i.heightForWidth(i.width()))
    d.setMinimumSize(300, 200)
    for size in ((420, 300), (340, 240), (600, 420)):
        d.resize(*size)
        QTest.qWait(50)
        i = d.info
        assert i.height() >= i.heightForWidth(i.width()) - 1, (size, i.height(), i.heightForWidth(i.width()))
    d.reject()
