"""GUI integration tests (run headless with QT_QPA_PLATFORM=offscreen)."""
import asyncio
import os
import threading
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QCoreApplication, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from fake_server import FakeServer  # noqa: E402
from xirc.config.paths import Paths  # noqa: E402
from xirc.config.secrets import SecretStore  # noqa: E402
from xirc.config.settings import ConfigStore, NetworkConfig, ServerEntry  # noqa: E402
from xirc.core.events import BufferKind, ConnState  # noqa: E402
from xirc.core.manager import Manager  # noqa: E402
from xirc.ui.main_window import Bridge, MainWindow  # noqa: E402

CAPS = {"multi-prefix": "", "server-time": "", "message-tags": "", "echo-message": "", "batch": "",
        "away-notify": "", "extended-join": "", "userhost-in-names": ""}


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
    wait_until(lambda: (net.id, "#test") in win.buffers and win.buffers[(net.id, "#test")].users)
    assert win.current == (net.id, "#test")
    assert win.userlist.list.count() == 5
    assert win.topic.text() == "Bienvenidos a #test"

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
    wait_until(lambda: (net.id, "#tools") in win.buffers and win.buffers[(net.id, "#tools")].users)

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
    p.collapse_joinpart = True
    win.apply_preferences()
    win.connect_network(net.id)
    wait_until(lambda: win.net_state.get(net.id, {}).get("state") == ConnState.CONNECTED)
    win._submit("/join #m")
    wait_until(lambda: (net.id, "#m") in win.buffers and win.buffers[(net.id, "#m")].users)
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


def test_script_editor_and_wizard(env, tmp_path):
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
    w.b_host.setText("bnc.example.org")
    w.b_user.setText("ana")
    w.b_pass.setText("clave")
    w._finish()
    created = w.result_network
    assert created.kind == "xbnc" and created.bnc_user == "ana" and created.servers[0].port == 6697
    assert manager.secrets.get(created.id, "server_password") == "clave"
    assert manager.config.first_run_done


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
    wait_until(lambda: (net.id, "#look") in win.buffers and win.buffers[(net.id, "#look")].users)
    buf = win.buffers[(net.id, "#look")]
    srv.send(":ana!u@h PRIVMSG #look :hola, esto es una prueba")
    wait_until(lambda: "esto es una prueba" in buf.document.toPlainText())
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
    wait_until(lambda: (net.id, "#viejo") in win.buffers and win.buffers[(net.id, "#viejo")].users)
    buf = win.buffers[(net.id, "#viejo")]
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
    wait_until(lambda: (net.id, "#acc") in win.buffers and win.buffers[(net.id, "#acc")].users)
    spoken = [win.userlist.list.item(i).data(Qt.AccessibleTextRole) for i in range(win.userlist.list.count())]
    assert "op, operador" in spoken and "voiced, con voz" in spoken
    win.select_buffer(net.id, "")
    srv.send(":ana!u@h PRIVMSG #acc :hola")
    item = win.tree.items[(net.id, "#acc")]
    wait_until(lambda: "sin leer" in (item.data(0, Qt.AccessibleTextRole) or ""))
