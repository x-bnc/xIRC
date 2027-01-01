"""xBNC integration, read markers, history sync, certificate pinning, typing and reactions."""
import asyncio
import queue
import ssl
import time
from datetime import datetime, timezone

import pytest
import trustme

from conftest import make_session
from fake_server import FakeServer
from xirc.config.secrets import SecretStore
from xirc.config.settings import Config, ConfigStore, NetworkConfig, ServerEntry
from xirc.core import events as ev
from xirc.core.certs import KnownHosts, normalize_fp
from xirc.core.events import ConnState
from xirc.core.manager import Manager

XBNC_CAPS = {"server-time": "", "message-tags": "", "echo-message": "", "batch": "", "sasl": "PLAIN",
             "draft/chathistory": "", "draft/event-playback": "", "draft/read-marker": "",
             "soju.im/bouncer-networks": "", "soju.im/bouncer-networks-notify": "", "multi-prefix": ""}


async def connected(rec):
    return await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTED)


# ------------------------------------------------------------------ session level
async def test_xbnc_password_format_matches_the_panel():
    """xBNC panel: server password ``user/network@device:password`` (like ``/server host +6697 alice/ExampleNet@xirc:pw``)."""
    srv = await FakeServer(caps=XBNC_CAPS, xbnc_accounts={"alice": ("s3creto", ["ExampleNet", "SecondNet"])}).start()
    s, rec = make_session(srv.port, kind="xbnc", bnc_user="alice", bnc_device="xirc", bnc_network="ExampleNet",
                          has_server_password=True, secrets={"server_password": "s3creto"}, autojoin=["#chat"])
    s.start()
    await connected(rec)
    assert srv.client.password == "alice/ExampleNet@xirc:s3creto"
    assert srv.client.xbnc_network == "ExampleNet" and srv.client.xbnc_client == "xirc"
    assert not srv.client.xbnc_control
    # a per-network connection must not ask for bouncer-networks (it would turn into a control connection)
    assert not any("soju.im/bouncer-networks" in l for l in srv.received if l.startswith("CAP REQ"))
    await srv.wait_for("JOIN #chat")
    assert "s3creto" not in " ".join(l.text for l in rec.lines())  # the password is never shown
    await s.disconnect()
    await srv.stop()


async def test_xbnc_single_network_account_without_network():
    srv = await FakeServer(caps=XBNC_CAPS, xbnc_accounts={"ana": ("pw", ["SecondNet"])}).start()
    s, rec = make_session(srv.port, kind="xbnc", bnc_user="ana", has_server_password=True,
                          secrets={"server_password": "pw"})
    s.start()
    await connected(rec)
    assert srv.client.password.startswith("ana@xirc-") and srv.client.xbnc_network == "SecondNet"
    await s.disconnect()
    await srv.stop()


@pytest.mark.parametrize("cfg,pw,expected", [
    ({"bnc_network": "EFnet"}, "pw", 'There is no network called "EFnet"'),
    ({}, "pw", "Say which network"),
    ({"bnc_network": "ExampleNet"}, "mal", "Wrong user or password"),
])
async def test_xbnc_login_errors_are_shown_and_not_retried(cfg, pw, expected):
    """A refused login stops reconnection: xBNC blocks addresses after failed attempts."""
    srv = await FakeServer(caps=XBNC_CAPS, xbnc_accounts={"alice": ("pw", ["ExampleNet", "SecondNet"])}).start()
    s, rec = make_session(srv.port, kind="xbnc", bnc_user="alice", has_server_password=True,
                          secrets={"server_password": pw}, **cfg)
    s.start()
    await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.DISCONNECTED,
                   timeout=8)
    text = " ".join(l.text for l in rec.lines())
    assert expected in text
    assert "reconexión automática detenida" in text
    assert srv.connections == 1
    await s.disconnect()
    await srv.stop()


async def test_xbnc_control_connection_lists_networks():
    """Opt-in "all networks in one connection" mode (soju.im/bouncer-networks)."""
    srv = await FakeServer(caps=XBNC_CAPS, xbnc_accounts={"ana": ("pw", ["SecondNet", "ThirdNet red"])},
                           bnc_networks={"1": "name=SecondNet;host=irc.example.org;state=connected",
                                         "2": r"name=ThirdNet\sred;host=irc.example.net"}).start()
    s, rec = make_session(srv.port, kind="xbnc", bnc_user="ana", bnc_all_networks=True, has_server_password=True,
                          secrets={"server_password": "pw"})
    s.start()
    await connected(rec)
    assert srv.client.password.startswith("ana@xirc-") and srv.client.password.endswith(":pw")
    assert srv.client.xbnc_control
    await srv.wait_for("BOUNCER LISTNETWORKS")
    await rec.wait(lambda e: isinstance(e, ev.BouncerNetwork) and e.netid == "2")
    nets = {e.netid: e.attrs for e in rec.of(ev.BouncerNetwork)}
    assert nets["1"]["name"] == "SecondNet" and nets["2"]["name"] == "ThirdNet red"
    assert srv.count("JOIN") == 0   # the control connection never joins channels
    await s.disconnect()
    await srv.stop()


async def test_bind_is_sent_before_cap_end():
    srv = await FakeServer(caps=XBNC_CAPS).start()
    s, rec = make_session(srv.port, kind="xbnc", bnc_user="ana", has_server_password=True,
                          secrets={"server_password": "pw"}, bnc_netid="7", bnc_parent="acc")
    s.secret_owner = "acc"
    s.start()
    await connected(rec)
    i_bind = srv.received.index("BOUNCER BIND 7")
    i_end = srv.received.index("CAP END")
    assert i_bind < i_end
    assert srv.client.bound == "7"
    await s.disconnect()
    await srv.stop()


async def test_read_markers_both_ways():
    srv = await FakeServer(caps=XBNC_CAPS).start()
    s, rec = make_session(srv.port, autojoin=["#x"])
    s.start()
    await connected(rec)
    await srv.send(":fake.server MARKREAD #x timestamp=2026-03-01T10:00:00.000Z")
    m = await rec.wait(lambda e: isinstance(e, ev.ReadMarker))
    assert m.key == "#x" and m.timestamp.year == 2026 and m.timestamp.month == 3
    s.mark_read("#x", datetime(2026, 3, 2, 9, 30, tzinfo=timezone.utc))
    await srv.wait_for("MARKREAD #x timestamp=2026-03-02T09:30:00.000Z")
    await s.disconnect()
    await srv.stop()


async def test_history_targets_and_after():
    srv = await FakeServer(caps=XBNC_CAPS, history_targets=["amiga", "#canal"]).start()
    s, rec = make_session(srv.port, autojoin=["#hist"])
    last = datetime(2026, 2, 1, 12, 0, tzinfo=timezone.utc)
    s.history_lookup = lambda target: last if target == "#hist" else None
    s.last_seen_lookup = lambda: last
    s.start()
    await connected(rec)
    await srv.wait_for("CHATHISTORY TARGETS timestamp=2026-02-01T12:00:00.000Z")
    q = await rec.wait(lambda e: isinstance(e, ev.BufferOpened) and e.key == "amiga")
    assert q.kind == ev.BufferKind.QUERY
    await srv.wait_for("CHATHISTORY LATEST amiga")
    await srv.wait_for("CHATHISTORY AFTER #hist timestamp=2026-02-01T12:00:00.000Z")
    await s.disconnect()
    await srv.stop()


async def test_event_playback_in_history():
    srv = await FakeServer(caps=XBNC_CAPS).start()
    s, rec = make_session(srv.port, autojoin=["#ev"])
    s.start()
    await connected(rec)
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    await srv.send(":fake.server BATCH +h1 chathistory #ev")
    await srv.send("@batch=h1;time=2026-01-01T10:00:00Z;msgid=j1 :pepe!p@h JOIN #ev")
    await srv.send("@batch=h1;time=2026-01-01T10:01:00Z;msgid=m1 :pepe!p@h PRIVMSG #ev :hola")
    await srv.send(":fake.server BATCH -h1")
    await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.history and e.kind == "privmsg")
    joins = [l for l in rec.lines("join") if l.history]
    assert joins and joins[0].text == "pepe ha entrado"
    # the replayed JOIN must not change the live user list
    users = {u.nick for u in rec.of(ev.UserListChanged)[-1].users}
    assert "pepe" not in users
    await s.disconnect()
    await srv.stop()


async def test_typing_and_reactions():
    srv = await FakeServer(caps=XBNC_CAPS).start()
    s, rec = make_session(srv.port, autojoin=["#t"])
    s.start()
    await connected(rec)
    await srv.send("@+typing=active :ana!a@h TAGMSG #t")
    t = await rec.wait(lambda e: isinstance(e, ev.Typing))
    assert (t.key, t.nick, t.state) == ("#t", "ana", "active")
    await srv.send("@+draft/react=👍;+draft/reply=abc :ana!a@h TAGMSG #t")
    r = await rec.wait(lambda e: isinstance(e, ev.Reaction))
    assert (r.reaction, r.msgid) == ("👍", "abc")
    s.send_typing("#t", "active")
    s.send_typing("#t", "active")   # throttled: only one sent
    await srv.wait_for("@+typing=active TAGMSG #t")
    await asyncio.sleep(0.1)
    assert srv.count("@+typing=active") == 1
    s.say("#t", "respuesta", reply_to="abc")
    await srv.wait_for("@+draft/reply=abc PRIVMSG #t")
    s.send_reaction("#t", "abc", "🎉")
    await srv.wait_for("@+draft/react=🎉;+draft/reply=abc TAGMSG #t")
    await srv.send("@msgid=r1;+draft/reply=abc :ana!a@h PRIVMSG #t :contesto")
    line = await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.text == "contesto")
    assert line.reply_to == "abc"
    await s.disconnect()
    await srv.stop()


async def test_list_modes_events():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    await srv.send(":srv 367 tester #c *!*@bad.host op!o@h 1767225600")
    await srv.send(":srv 368 tester #c :End of ban list")
    await srv.send(":srv 348 tester #c *!*@good.host")
    end = await rec.wait(lambda e: isinstance(e, ev.ListModeEnd))
    entry = rec.of(ev.ListModeEntry)[0]
    assert (entry.mode, entry.mask, entry.setter) == ("b", "*!*@bad.host", "op!o@h") and entry.set_at.year == 2026
    assert end.mode == "b"
    await rec.wait(lambda e: isinstance(e, ev.ListModeEntry) and e.mode == "e")
    await s.disconnect()
    await srv.stop()


# --------------------------------------------------------------- certificates
def _ctx(ca, host="localhost"):
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ca.issue_cert(host).configure_cert(ctx)
    return ctx


async def test_self_signed_certificate_trust_on_first_use(tmp_path):
    ca = trustme.CA()
    srv = await FakeServer(caps=None, ssl_context=_ctx(ca)).start()
    known = KnownHosts(tmp_path / "known.json")
    s, rec = make_session(srv.port, host="localhost", tls=True, ip_preference="ipv4")
    s.known_hosts = known
    await asyncio.wait_for(s.start(), 10)
    untrusted = rec.of(ev.CertificateUntrusted)
    assert untrusted and len(untrusted[0].fingerprint) == 95
    assert not any(isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTED for e in rec.events)
    # the user trusts it -> connection accepted, fingerprint shown
    known.trust("localhost", srv.port, untrusted[0].fingerprint)
    s2, rec2 = make_session(srv.port, host="localhost", tls=True, ip_preference="ipv4")
    s2.known_hosts = KnownHosts(tmp_path / "known.json")
    s2.start()
    st = await connected(rec2)
    assert st.secure
    assert any("certificado de confianza fijado" in l.text for l in rec2.lines("info"))
    await s2.disconnect()
    await srv.stop()
    # a different certificate on the same host:port is rejected
    srv2 = await FakeServer(caps=None, ssl_context=_ctx(trustme.CA())).start()
    known.trust("localhost", srv2.port, untrusted[0].fingerprint)
    s3, rec3 = make_session(srv2.port, host="localhost", tls=True, ip_preference="ipv4", reconnect=False)
    s3.known_hosts = KnownHosts(tmp_path / "known.json")
    await asyncio.wait_for(s3.start(), 10)
    assert any("ha cambiado" in e.message for e in rec3.of(ev.CoreError))
    await srv2.stop()


def test_fingerprint_normalisation():
    fp = "aa" * 32
    assert normalize_fp(fp) == ":".join(["AA"] * 32)
    with pytest.raises(ValueError):
        normalize_fp("abc")


# ------------------------------------------------------------- manager level
async def test_manager_creates_and_binds_xbnc_networks(tmp_path):
    srv = await FakeServer(caps=XBNC_CAPS, bnc_networks={"10": "name=SecondNet;host=irc.example.org"}).start()
    cfg = Config(networks=[NetworkConfig(name="Mi xBNC", kind="xbnc", servers=[ServerEntry("127.0.0.1", srv.port, False)],
                                         bnc_user="ana", bnc_all_networks=True, has_server_password=True, nick="ana", reconnect=False)])
    acct = cfg.networks[0]
    q: queue.Queue = queue.Queue()
    secrets = SecretStore(use_keyring=False)
    secrets.set(acct.id, "server_password", "pw")
    mgr = Manager(cfg, ConfigStore(tmp_path / "cfg"), secrets, q.put, None, None, data_dir=tmp_path / "data")
    mgr.prefs.flood_burst, mgr.prefs.flood_rate = 50, 50.0
    mgr.start()
    try:
        mgr.connect(acct.id)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not any(c.bound == "10" for c in srv.clients):
            await asyncio.sleep(0.05)
        child = next(n for n in cfg.networks if n.bnc_parent == acct.id)
        assert child.bnc_netid == "10" and child.name == "SecondNet"
        bound = next(c for c in srv.clients if c.bound == "10")
        assert bound.password.startswith("ana@") and bound.password.endswith(":pw")
        # a network added on the bouncer appears automatically (bouncer-networks-notify)
        control = srv.clients[0]
        await srv.send(":fake.server BOUNCER NETWORK 11 name=oftc;host=irc.oftc.net", control)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not any(n.bnc_netid == "11" for n in cfg.networks):
            await asyncio.sleep(0.05)
        assert any(n.bnc_netid == "11" and n.name == "oftc" for n in cfg.networks)
        # and disappears when deleted
        await srv.send(":fake.server BOUNCER NETWORK 11 *", control)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and any(n.bnc_netid == "11" for n in cfg.networks):
            await asyncio.sleep(0.05)
        assert not any(n.bnc_netid == "11" for n in cfg.networks)
    finally:
        mgr.shutdown("bye", timeout=5)
        await srv.stop()


async def test_manager_history_store_deduplicates(tmp_path):
    srv = await FakeServer(caps=XBNC_CAPS).start()
    cfg = Config(networks=[NetworkConfig(name="Net", servers=[ServerEntry("127.0.0.1", srv.port, False)], nick="tester",
                                         autojoin=["#h"], reconnect=False)])
    q: queue.Queue = queue.Queue()
    mgr = Manager(cfg, None, SecretStore(use_keyring=False), q.put, None, None, data_dir=tmp_path)
    mgr.start()
    try:
        nid = cfg.networks[0].id
        mgr.connect(nid)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and srv.count("JOIN #h") == 0:
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.3)
        for _ in range(2):  # the same message replayed twice by the bouncer
            await srv.send(":fake.server BATCH +z chathistory #h")
            await srv.send("@batch=z;time=2026-01-05T10:00:00Z;msgid=dup1 :ana!a@h PRIVMSG #h :una sola vez")
            await srv.send(":fake.server BATCH -z")
        await srv.send("@msgid=live1 :ana!a@h PRIVMSG #h :en directo, tester")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and mgr.history.count() < 2:
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.2)
        rows = mgr.history.search("una sola vez")
        assert len(rows) == 1 and rows[0].buffer == "#h"
        assert mgr.history.search("directo", mentions_only=True)
        assert mgr.history.last_time(nid, "#h") is not None
    finally:
        mgr.shutdown("bye", timeout=5)
        await srv.stop()


def test_finds_the_xbnc_panel_on_any_port():
    """The panel is found where it answers like xBNC (GET /api/v1/health), with the certificate verified."""
    import http.server
    import json as _json
    import ssl
    import threading
    import trustme
    from xirc.core import xbnc as xb

    ca = trustme.CA()
    cert = ca.issue_cert("localhost")

    def serve(body: bytes, status: int = 200):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/api/v1/health":
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_error(404)

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        cert.configure_cert(ctx)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv

    client = ssl.create_default_context()
    ca.configure_trust(client)
    panel = serve(_json.dumps({"status": "ok", "version": "1.1.10", "language": "es"}).encode())
    other = serve(b"<html>not xBNC</html>")
    try:
        port = panel.server_address[1]
        assert xb.panel_candidates("bnc.example.com", 6697) == [
            "https://bnc.example.com/", "https://bnc.example.com:8443/", "https://bnc.example.com:6697/"]
        assert xb.find_panel("localhost", port, timeout=2, context=client) == f"https://localhost:{port}/"
        assert not xb.is_panel(f"https://localhost:{other.server_address[1]}/", 2, client)   # another website
        assert not xb.is_panel(f"https://localhost:{port}/", 2)          # not trusted by the system: not accepted
        assert not xb.is_panel(f"http://localhost:{port}/", 2, client)   # never without TLS
    finally:
        panel.shutdown()
        other.shutdown()


def test_several_connections_at_once():
    """One panel line per connection: servers, users, networks and devices can be mixed; every row is checked."""
    from xirc.core import xbnc as xb
    rows = xb.parse_connect_lines("""
        # my xBNC servers
        /server bnc.example.com +6697 alice/ExampleNet@laptop:pw1
        /server bnc.example.com +6697 alice/SecondNet@laptop:pw1
        /server other.example.net 7000 bob/Rizon@laptop:pw:with:colons
        /server third.example.org bob/EFnet@pc:pw3
        /server bad.example.org +6697 eve@laptop:pw
        /server x.example.org +6697 zoe/Net@pc:YOUR_PASSWORD
        alice/ExampleNet@laptop:pw1
    """)
    ok = {no: line for no, line, err in rows if line}
    bad = {no: err for no, line, err in rows if not line}
    assert sorted(ok) == [3, 4, 5, 6] and sorted(bad) == [7, 8, 9]
    assert (ok[3].host, ok[3].port, ok[3].tls, ok[3].user, ok[3].network, ok[3].device, ok[3].password) == \
        ("bnc.example.com", 6697, True, "alice", "ExampleNet", "laptop", "pw1")
    assert (ok[5].port, ok[5].tls, ok[5].password) == (7000, False, "pw:with:colons")   # no "+": no TLS, as in mIRC
    assert (ok[6].port, ok[6].tls) == (6697, True)                                       # port left out
    assert "red" in bad[7] and "contraseña" in bad[8] and "servidor" in bad[9].lower()
    assert xb.account_key(" BNC.example.com", "Alice") == ("bnc.example.com", "alice")


def test_manager_keeps_every_account_and_its_password(tmp_path):
    import queue
    from xirc.config.secrets import SecretStore
    from xirc.config.settings import Config, ConfigStore
    from xirc.core import xbnc as xb
    from xirc.core.manager import Manager
    cfg = Config(networks=[NetworkConfig(name="ExampleNet (xBNC)", servers=[ServerEntry("irc.example.org", 6667, False)],
                                         nick="ana")])
    mgr = Manager(cfg, ConfigStore(tmp_path / "cfg"), SecretStore(use_keyring=False), queue.Queue().put, None, None,
                  data_dir=tmp_path / "data")
    lines = [line for _no, line, _e in xb.parse_connect_lines(
        "/server bnc.example.com +6697 alice/ExampleNet@laptop:pw1\n"
        "/server bnc.example.com +6697 alice/SecondNet@laptop:pw1\n"
        "/server other.example.net +7000 bob/ExampleNet@laptop:pw2\n"
        "/server third.example.org +6697 carol/ThirdNet@laptop:pw3\n")]
    created, updated = mgr.add_xbnc_connections(lines, "ana")
    assert len(created) == 4 and not updated
    names = [n.name for n in created]
    assert len(set(n.lower() for n in names + ["ExampleNet (xBNC)"])) == 5        # no two entries with the same name
    assert names[0] == "ExampleNet (bnc.example.com)" and names[2] == "ExampleNet (other.example.net)"
    accounts = dict(mgr.xbnc_accounts())
    assert [n.bnc_network for n in accounts[("bnc.example.com", "alice")]] == ["ExampleNet", "SecondNet"]
    assert set(accounts) == {("bnc.example.com", "alice"), ("other.example.net", "bob"), ("third.example.org", "carol")}
    assert all(n.kind == "xbnc" and n.nick == "ana" and n.has_server_password for n in created)
    assert mgr.secrets.get(created[2].id, "server_password") == "pw2"
    # the same line again updates the entry (new port, device and password) instead of adding another one
    again = [line for _no, line, _e in xb.parse_connect_lines("/server BNC.example.com +7000 Alice/examplenet@pc:new")]
    created2, updated2 = mgr.add_xbnc_connections(again)
    assert not created2 and updated2 == [created[0]]
    assert (created[0].servers[0].port, created[0].bnc_device) == (7000, "pc")
    assert mgr.secrets.get(created[0].id, "server_password") == "new"
    # the password of a user is changed once for all its networks, and only for that account
    changed = mgr.set_xbnc_account_password("bnc.example.com", "alice", "s3cret")
    assert {n.bnc_network for n in changed} == {"ExampleNet", "SecondNet"}
    assert mgr.secrets.get(created[1].id, "server_password") == "s3cret"
    assert mgr.secrets.get(created[2].id, "server_password") == "pw2"
