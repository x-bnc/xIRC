"""Tests for proxies, DCC, plugins, ISON fallback and spell checking."""
import asyncio
import ipaddress
import ssl
import struct
from pathlib import Path

import pytest
import trustme

from conftest import Recorder, make_session
from fake_proxy import FakeHttpProxy, FakeSocks5
from fake_server import FakeServer
from xirc.config.settings import Config
from xirc.core import events as ev
from xirc.core.commands import CommandProcessor, run_line
from xirc.core.dcc import DccChanged, DccManager, decode_ip, sanitize_filename, split_dcc_args, unique_path
from xirc.core.events import ConnState
from xirc.core.filters import IgnoreList
from xirc.core.plugins import PluginError, PluginHost
from xirc.protocol.message import Message


async def connected(rec):
    return await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTED)


# ------------------------------------------------------------------ proxies
async def test_socks5_proxy_with_auth():
    srv = await FakeServer(caps=None).start()
    proxy = await FakeSocks5("u", "p").start()
    s, rec = make_session(srv.port, host="localhost", proxy_type="socks5", proxy_host="127.0.0.1",
                          proxy_port=proxy.port, proxy_username="u", has_proxy_password=True,
                          secrets={"proxy_password": "p"})
    s.start()
    await connected(rec)
    assert proxy.requests == [("localhost", srv.port)]  # name resolved by the proxy
    assert any("a través de proxy SOCKS5" in l.text for l in rec.lines("info"))
    await s.disconnect()
    await proxy.stop()
    await srv.stop()


async def test_socks5_wrong_password_is_reported():
    srv = await FakeServer(caps=None).start()
    proxy = await FakeSocks5("u", "p").start()
    s, rec = make_session(srv.port, proxy_type="socks5", proxy_host="127.0.0.1", proxy_port=proxy.port,
                          proxy_username="u", has_proxy_password=True, secrets={"proxy_password": "bad"},
                          reconnect=False)
    await asyncio.wait_for(s.start(), 10)
    assert any("rechazó el usuario" in e.message for e in rec.of(ev.CoreError))
    await proxy.stop()
    await srv.stop()


async def test_http_proxy_with_tls_end_to_end(tmp_path):
    ca = trustme.CA()
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ca.issue_cert("localhost").configure_cert(ctx)
    cafile = tmp_path / "ca.pem"
    ca.cert_pem.write_to_path(str(cafile))
    srv = await FakeServer(caps=None, ssl_context=ctx).start()
    proxy = await FakeHttpProxy("a", "b").start()
    s, rec = make_session(srv.port, host="localhost", tls=True, ca_file=str(cafile), proxy_type="http",
                          proxy_host="127.0.0.1", proxy_port=proxy.port, proxy_username="a",
                          has_proxy_password=True, secrets={"proxy_password": "b"})
    s.start()
    st = await connected(rec)
    assert st.secure
    assert proxy.requests[0].startswith(f"CONNECT localhost:{srv.port} ")
    await s.disconnect()
    await proxy.stop()
    await srv.stop()


async def test_http_proxy_auth_required():
    srv = await FakeServer(caps=None).start()
    proxy = await FakeHttpProxy("a", "b").start()
    s, rec = make_session(srv.port, proxy_type="http", proxy_host="127.0.0.1", proxy_port=proxy.port,
                          reconnect=False)
    await asyncio.wait_for(s.start(), 10)
    assert any("407" in e.message for e in rec.of(ev.CoreError))
    await proxy.stop()
    await srv.stop()


# ---------------------------------------------------------------------- DCC
def test_dcc_helpers(tmp_path):
    assert split_dcc_args('SEND "my file.txt" 2130706433 5000 12 tok') == ["SEND", "my file.txt", "2130706433",
                                                                           "5000", "12", "tok"]
    assert decode_ip("2130706433") == "127.0.0.1"
    assert decode_ip("::1") == "::1"
    for bad in ("0", "abc", "0.0.0.0"):
        with pytest.raises(Exception):
            decode_ip(bad)
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("..\\..\\win.ini") == "win.ini"
    assert sanitize_filename("a\x00b<c>.txt") == "a_b_c_.txt"
    assert sanitize_filename("CON.txt") == "_CON.txt"
    assert sanitize_filename("...") == "archivo"
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    assert unique_path(tmp_path, "f.txt").name == "f (1).txt"


class DccHarness:
    """A real Session against the fake server plus a DccManager with a minimal manager."""

    def __init__(self, tmp_path, **prefs):
        self.tmp = tmp_path
        self.config = Config()
        self.prefs = self.config.preferences
        self.prefs.dcc_download_dir = str(tmp_path / "dl")
        for k, v in prefs.items():
            setattr(self.prefs, k, v)
        self.sessions = {}
        self.events = []
        self.dcc = DccManager(self)

    def _emit(self, e):
        self.events.append(e)

    async def start(self):
        self.srv = await FakeServer(caps=None).start()
        self.s, self.rec = make_session(self.srv.port)
        self.s.emit = lambda e: (self.rec(e), self.events.append(e))
        self.s.dcc_handler = self.dcc.handle_ctcp
        self.sessions[self.s.id] = self.s
        self.s.start()
        await connected(self.rec)
        return self

    async def stop(self):
        self.dcc.shutdown()
        await self.s.disconnect()
        await self.srv.stop()

    def infos(self):
        return [e.info for e in self.events if isinstance(e, DccChanged)]

    async def wait_state(self, state, timeout=10):
        async def _w():
            while not any(i.state == state for i in self.infos()):
                await asyncio.sleep(0.02)
        await asyncio.wait_for(_w(), timeout)
        return [i for i in self.infos() if i.state == state][-1]


async def _serve_file(data: bytes, start: int = 0):
    acks = []

    async def handler(r, w):
        w.write(data[start:])
        await w.drain()
        while True:
            b = await r.read(4)
            if not b:
                break
            acks.append(struct.unpack(">I", b[:4])[0])
            if acks[-1] >= len(data):
                break
        w.close()
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1], acks


async def test_dcc_receive_active(tmp_path):
    h = await DccHarness(tmp_path).start()
    data = bytes(range(256)) * 1000
    server, port, acks = await _serve_file(data)
    ip = int(ipaddress.IPv4Address("127.0.0.1"))
    await h.srv.send(f':friend!f@h PRIVMSG tester :\x01DCC SEND "../evil name.bin" {ip} {port} {len(data)}\x01')
    offer = await h.wait_state("offered")
    assert offer.filename == "evil name.bin"
    h.dcc.accept(offer.id)
    done = await h.wait_state("done")
    saved = Path(done.path)
    assert saved.parent == tmp_path / "dl" and saved.read_bytes() == data
    assert acks and acks[-1] == len(data)
    server.close()
    await h.stop()


async def test_dcc_offer_is_not_accepted_without_consent(tmp_path):
    h = await DccHarness(tmp_path).start()
    await h.srv.send(":x!f@h PRIVMSG tester :\x01DCC SEND file.bin 2130706433 1 10\x01")
    await h.wait_state("offered")
    await asyncio.sleep(0.2)
    assert not (tmp_path / "dl").exists() or not list((tmp_path / "dl").iterdir())
    h.dcc.reject(h.infos()[-1].id)
    await h.wait_state("rejected")
    await h.stop()


async def test_dcc_resume(tmp_path):
    h = await DccHarness(tmp_path).start()
    data = b"0123456789" * 5000
    (tmp_path / "dl").mkdir()
    (tmp_path / "dl" / "big.bin").write_bytes(data[:20000])
    server, port, acks = await _serve_file(data, start=20000)
    await h.srv.send(f":friend!f@h PRIVMSG tester :\x01DCC SEND big.bin 2130706433 {port} {len(data)}\x01")
    offer = await h.wait_state("offered")
    h.dcc.accept(offer.id)
    line = await h.srv.wait_for("PRIVMSG friend :\x01DCC RESUME")
    assert f"RESUME big.bin {port} 20000" in line
    await h.srv.send(f":friend!f@h PRIVMSG tester :\x01DCC ACCEPT big.bin {port} 20000\x01")
    done = await h.wait_state("done")
    assert Path(done.path).read_bytes() == data
    server.close()
    await h.stop()


async def test_dcc_receive_passive(tmp_path):
    h = await DccHarness(tmp_path).start()
    data = b"pasivo" * 3000
    await h.srv.send(f":friend!f@h PRIVMSG tester :\x01DCC SEND p.bin 2130706433 0 {len(data)} T0K\x01")
    offer = await h.wait_state("offered")
    h.dcc.accept(offer.id)
    line = await h.srv.wait_for("PRIVMSG friend :\x01DCC SEND p.bin")
    parts = line.rstrip("\x01").split()
    port, token = int(parts[-3]), parts[-1]
    assert token == "T0K" and port > 0
    r, w = await asyncio.open_connection("127.0.0.1", port)
    w.write(data)
    await w.drain()
    done = await h.wait_state("done")
    w.close()
    assert Path(done.path).read_bytes() == data
    await h.stop()


async def test_dcc_send_active(tmp_path):
    h = await DccHarness(tmp_path).start()
    src = tmp_path / "envio.txt"
    payload = b"hola dcc " * 10000
    src.write_bytes(payload)
    h.dcc.send_file(h.s.id, "friend", str(src))
    line = await h.srv.wait_for("PRIVMSG friend :\x01DCC SEND envio.txt")
    ip, port, size = line.rstrip("\x01").split()[-3:]
    assert int(size) == len(payload) and decode_ip(ip) == "127.0.0.1"
    r, w = await asyncio.open_connection("127.0.0.1", int(port))
    got = b""
    while len(got) < len(payload):
        chunk = await r.read(65536)
        if not chunk:
            break
        got += chunk
        w.write(struct.pack(">I", len(got)))
        await w.drain()
    await h.wait_state("done")
    w.close()
    assert got == payload
    await h.stop()


async def test_dcc_chat_both_ways(tmp_path):
    h = await DccHarness(tmp_path).start()
    h.dcc.offer_chat(h.s.id, "friend")
    line = await h.srv.wait_for("PRIVMSG friend :\x01DCC CHAT chat")
    port = int(line.rstrip("\x01").split()[-1])
    r, w = await asyncio.open_connection("127.0.0.1", port)
    await h.wait_state("active")
    w.write("hola por dcc ñ\n".encode())
    await w.drain()

    async def _seen():
        while not any(isinstance(e, ev.ChatLine) and e.text == "hola por dcc ñ" and e.key == "=friend"
                      for e in h.events):
            await asyncio.sleep(0.02)
    await asyncio.wait_for(_seen(), 5)
    h.dcc.chat_send(h.s.id, "friend", "respuesta")
    assert (await asyncio.wait_for(r.readline(), 5)) == b"respuesta\n"
    w.close()
    await h.wait_state("done")
    await h.stop()


async def test_dcc_via_commands(tmp_path):
    h = await DccHarness(tmp_path).start()
    h.ignores = IgnoreList([])
    h.save_config = lambda: None
    proc = CommandProcessor(h)
    data = b"x" * 1000
    server, port, _ = await _serve_file(data)
    await h.srv.send(f":amigo!f@h PRIVMSG tester :\x01DCC SEND cmd.bin 2130706433 {port} {len(data)}\x01")
    await h.wait_state("offered")
    proc.execute(h.s, "", "/dcc get amigo")
    await h.wait_state("done")
    proc.execute(h.s, "", "/dcc list")
    assert any("cmd.bin" in l.text for l in h.rec.lines("info"))
    with pytest.raises(Exception):
        proc.execute(h.s, "", "/dcc get nadie")
    server.close()
    await h.stop()


# ------------------------------------------------------------------ plugins
PLUGIN = '''
__plugin_name__ = "Prueba"
__plugin_version__ = "1.2"
__plugin_description__ = "plugin de prueba"
state = {"raw": 0, "ticks": 0, "torn": False}

def setup(xirc):
    global api
    api = xirc
    xirc.hook_command("eco", lambda ctx, args: ctx.reply("eco: " + args), help="repite")
    xirc.hook_message(lambda m: xirc.EAT if "secreto" in m.text else None)
    xirc.hook_server(lambda raw: state.__setitem__("raw", state["raw"] + 1), "PRIVMSG")
    xirc.hook_timer(0.1, lambda: state.__setitem__("ticks", state["ticks"] + 1))
    xirc.config["veces"] = xirc.config.get("veces", 0) + 1
    xirc.save_config()

def teardown():
    state["torn"] = True
'''


class PluginHarness:
    def __init__(self, tmp_path):
        self.config = Config()
        self.prefs = self.config.preferences
        self.sessions = {}
        self.events = []
        self.ignores = IgnoreList([])
        self.plugins = PluginHost(self, tmp_path / "plugins")
        self.commands = CommandProcessor(self)

    def _emit(self, e):
        if isinstance(e, ev.ChatLine) and not self.plugins.filter_line(e):
            return
        self.events.append(e)

    def buffer_name(self, nid, key):
        return key

    def save_config(self):
        pass


async def test_plugins_full_lifecycle(tmp_path):
    (tmp_path / "plugins").mkdir()
    (tmp_path / "plugins" / "prueba.py").write_text(PLUGIN, encoding="utf-8")
    h = PluginHarness(tmp_path)
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.emit = lambda e: (rec(e), h._emit(e))
    s.raw_hooks.append(h.plugins.on_raw)
    h.sessions[s.id] = s
    s.start()
    await connected(rec)
    assert h.plugins.autoload() == []
    p = h.plugins.plugins["prueba"]
    assert p.version == "1.2" and p.title == "Prueba"
    # plugin command
    run_line(h.commands, s, "", "/eco hola")
    assert any(isinstance(e, ev.ChatLine) and e.text == "eco: hola" for e in h.events)
    # message hook can hide lines, raw hook sees traffic
    await srv.send(":a!b@c PRIVMSG tester :esto es secreto")
    await srv.send(":a!b@c PRIVMSG tester :esto no")
    await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.text == "esto no")
    shown = [e.text for e in h.events if isinstance(e, ev.ChatLine)]
    assert "esto no" in shown and "esto es secreto" not in shown
    assert p.module.state["raw"] == 2
    await asyncio.sleep(0.35)
    assert p.module.state["ticks"] >= 2
    # persistent data
    assert (tmp_path / "plugins" / "data" / "prueba.json").exists()
    # reload / unload clean everything up
    h.plugins.reload("prueba")
    assert h.plugins.plugins["prueba"].data["veces"] == 2
    mod = h.plugins.plugins["prueba"].module
    h.plugins.unload("prueba")
    assert mod.state["torn"] and "eco" not in h.plugins.commands
    ticks = mod.state["ticks"]
    await asyncio.sleep(0.3)
    assert mod.state["ticks"] == ticks  # timers cancelled
    run_line(h.commands, s, "", "/load prueba")
    run_line(h.commands, s, "", "/plugins")
    assert "prueba" in h.plugins.plugins
    await s.disconnect()
    await srv.stop()


async def test_broken_plugins_are_reported(tmp_path):
    d = tmp_path / "plugins"
    d.mkdir()
    (d / "sin_setup.py").write_text("x = 1\n", encoding="utf-8")
    (d / "sintaxis.py").write_text("def setup(:\n", encoding="utf-8")
    (d / "falla.py").write_text("def setup(x):\n    raise RuntimeError('boom')\n", encoding="utf-8")
    (d / "choque.py").write_text("def setup(x):\n    x.hook_command('join', lambda c, a: None)\n", encoding="utf-8")
    h = PluginHarness(tmp_path)
    errors = h.plugins.autoload()
    assert len(errors) == 4 and not h.plugins.plugins
    with pytest.raises(PluginError):
        h.plugins.load("no_existe")


async def test_example_plugins_load(tmp_path):
    examples = Path(__file__).resolve().parents[1] / "examples" / "plugins"
    h = PluginHarness(tmp_path)
    loaded = [h.plugins.load(str(p)) for p in sorted(examples.glob("*.py"))]
    assert len(loaded) >= 2
    for p in loaded:
        h.plugins.unload(p.name)


# --------------------------------------------------------------------- ISON
async def test_ison_fallback_when_no_monitor():
    srv = await FakeServer(caps=None, isupport="PREFIX=(ov)@+ CHANTYPES=# NETWORK=Old").start()
    s, rec = make_session(srv.port, monitor=["amigo", "otro"])
    s.start()
    await connected(rec)
    await srv.wait_for("ISON")
    await srv.send(":srv 303 tester :amigo")
    on = await rec.wait(lambda e: isinstance(e, ev.MonitorStatus) and e.online)
    assert on.nick == "amigo"
    s._send_ison()
    await srv.send(":srv 303 tester :")
    off = await rec.wait(lambda e: isinstance(e, ev.MonitorStatus) and not e.online and e.nick == "amigo")
    assert off
    await s.disconnect()
    await srv.stop()


# -------------------------------------------------------------------- spell
def test_spell_checking():
    from xirc.spell import SpellChecker, misspelled_ranges
    sc = SpellChecker(["es"])
    sc.load_sync()
    text = "hola cassa https://exemplo.org #canall pepito123 nickraro"
    bad = [text[s:s + l] for s, l in misspelled_ranges(text, sc, {"nickraro"})]
    assert bad == ["cassa"]
    assert "casa" in sc.suggestions("cassa")
    assert misspelled_ranges("/join #xxxyyy", sc) == []
    assert [("/me cassa")[s:s + l] for s, l in misspelled_ranges("/me cassa", sc)] == ["cassa"]
    sc.ignore("cassa")
    assert misspelled_ranges("cassa", sc) == []


def test_personal_dictionary(tmp_path):
    from xirc.spell import SpellChecker
    sc = SpellChecker(["es"], tmp_path / "dic.txt")
    sc.load_sync()
    assert not sc.is_correct("xircmola")
    sc.add_to_personal("xircmola")
    sc2 = SpellChecker(["es"], tmp_path / "dic.txt")
    sc2.load_sync()
    assert sc2.is_correct("xircmola")


def test_rtl_and_cjk_text():
    """Right-to-left messages keep their own direction; CJK and unloaded scripts aren't marked as typos."""
    from datetime import datetime, timezone
    from xirc.config.settings import Preferences
    from xirc.spell import misspelled_ranges
    from xirc.ui.render import BIDI_FSI, BIDI_PDI, render_line
    from xirc.ui.theme import colors_for
    c = colors_for("dark")
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for style in ("modern", "classic"):
        p = Preferences()
        p.message_style = style
        h = render_line(kind="privmsg", text="عدد الرسائل: 25، ممتاز!", nick="ahmed", prefix="", time=t,
                        self_msg=False, highlight=False, history=False, prefs=p, colors=c)
        assert BIDI_FSI in h and BIDI_PDI in h
        h = render_line(kind="privmsg", text="hola", nick="ana", prefix="", time=t, self_msg=False,
                        highlight=False, history=False, prefs=p, colors=c)
        assert BIDI_FSI not in h            # plain ASCII lines are left untouched

    class Fake:
        languages = ["es"]

        def is_correct(self, w, extra=None):
            return w in ("hola",)
    assert misspelled_ranges("hola 大家好 مرحبا שלום", Fake()) == []
    assert misspelled_ranges("hola xqzt", Fake()) == [(5, 4)]


def test_chat_copy_strips_bidi_marks():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from xirc.ui.panels import ChatView
    v = ChatView()
    v.setHtml("<p>\u2068مرحبا\u2069 ok</p>")
    v.selectAll()
    md = v.createMimeDataFromSelection()
    assert "\u2068" not in md.text() and "مرحبا" in md.text()


def test_upload_services(tmp_path):
    """Multipart upload to a configured service, with the three response modes and the auth header."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from xirc.core.filehost import UploadError
    from xirc.core.upload_services import UploadService, upload
    seen = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            seen["auth"] = self.headers.get("X-Token")
            seen["ok"] = b'name="up"; filename="a.txt"' in body and b"hola" in body
            if self.path == "/json":
                out = json.dumps({"data": {"url": "https://files.example/a.txt"}}).encode()
                self.send_response(200)
            elif self.path == "/loc":
                out = b""
                self.send_response(201)
                self.send_header("Location", "/f/a.txt")
            elif self.path == "/bad":
                out = b"error"
                self.send_response(500)
            else:
                out = b"https://files.example/x/a.txt\n"
                self.send_response(200)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    f = tmp_path / "a.txt"
    f.write_text("hola", encoding="utf-8")
    try:
        s = UploadService("t", base + "/text", "up", "text", "X-Token")
        assert upload(s, f, "secreto", allow_http_for_tests=True) == "https://files.example/x/a.txt"
        assert seen == {"auth": "secreto", "ok": True}
        s = UploadService("j", base + "/json", "up", "json:data.url")
        assert upload(s, f, allow_http_for_tests=True) == "https://files.example/a.txt"
        s = UploadService("l", base + "/loc", "up", "location")
        assert upload(s, f, allow_http_for_tests=True) == base + "/f/a.txt"
        with pytest.raises(UploadError):
            upload(UploadService("b", base + "/bad", "up"), f, allow_http_for_tests=True)
        # plain http is refused for real services
        with pytest.raises(UploadError):
            upload(UploadService("h", "http://example.org/up"), f)
        assert UploadService("x", "https://h/", response="json").validate()
    finally:
        srv.shutdown()


def test_video_previews(qapp_offscreen=None):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from xirc.ui.previews import fetch_preview, play_overlay
    p = fetch_preview("https://example.org/clips/demo.mp4", 1024)
    assert p.video == "https://example.org/clips/demo.mp4" and p.title == "demo.mp4" and not p.error
    img = QImage(64, 36, QImage.Format_RGB32)
    img.fill(0)
    out = play_overlay(img)
    assert out.pixelColor(32, 18).red() > 200          # white play triangle in the middle


async def test_dcc_listens_on_one_ipv4_socket(tmp_path, monkeypatch):
    """A DCC offer carries an IPv4 address and one port: xIRC listens on IPv4 only. With host=None the system
    opens an IPv4 and an IPv6 socket, each with its own random port, and the port offered could be the wrong one."""
    hosts = []
    real = asyncio.start_server

    async def spy(handler, host=None, port=None, **kw):
        hosts.append(host)
        return await real(handler, host=host, port=port, **kw)
    monkeypatch.setattr(asyncio, "start_server", spy)
    h = await DccHarness(tmp_path).start()
    h.dcc.offer_chat(h.s.id, "friend")
    await h.srv.wait_for("PRIVMSG friend :\x01DCC CHAT chat")
    assert hosts[-1] == "0.0.0.0" and None not in hosts      # the last one is the DCC listener (before it: the test server)
    await h.stop()


def test_dcc_offers_cannot_point_at_this_computer():
    from xirc.core.dcc import DccError, peer_address
    import pytest
    for addr in ("2130706433", "127.0.0.1", "::1", "169.254.1.1", "fe80::1", "240.0.0.1"):
        with pytest.raises(DccError):
            peer_address(addr)
    assert peer_address("192.168.1.20") == "192.168.1.20"            # DCC between computers at home
    assert peer_address("2130706433", local_server=True) == "127.0.0.1"   # a server on this computer


def test_previews_never_open_private_addresses():
    import pytest
    from xirc.ui.previews import check_public_url
    for url in ("http://127.0.0.1:8080/", "http://localhost/admin", "http://192.168.1.1/", "http://10.0.0.5/",
                "http://[::1]/", "http://169.254.169.254/latest/meta-data/", "http://100.64.0.1/",
                "file:///etc/passwd", "ftp://example.org/x"):
        with pytest.raises(ValueError):
            check_public_url(url)
    check_public_url("https://93.184.216.34/page")         # a public address is fine
