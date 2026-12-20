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
async def test_xbnc_password_format_with_device_and_network():
    srv = await FakeServer(caps=XBNC_CAPS).start()
    s, rec = make_session(srv.port, kind="xbnc", bnc_user="ana", bnc_device="portatil", bnc_network="libera",
                          has_server_password=True, secrets={"server_password": "s3creto"})
    s.start()
    await connected(rec)
    assert srv.client.password == "ana@portatil/libera:s3creto"
    assert "PASS" not in str(rec.lines())  # never echoed
    await s.disconnect()
    await srv.stop()


async def test_xbnc_control_connection_lists_networks():
    srv = await FakeServer(caps=XBNC_CAPS, bnc_networks={"1": "name=libera;host=irc.libera.chat;state=connected",
                                                          "2": r"name=OFTC\sred;host=irc.oftc.net"}).start()
    s, rec = make_session(srv.port, kind="xbnc", bnc_user="ana", has_server_password=True,
                          secrets={"server_password": "pw"})
    s.start()
    await connected(rec)
    assert srv.client.password.startswith("ana@xirc-") and srv.client.password.endswith(":pw")
    await srv.wait_for("BOUNCER LISTNETWORKS")
    await rec.wait(lambda e: isinstance(e, ev.BouncerNetwork) and e.netid == "2")
    nets = {e.netid: e.attrs for e in rec.of(ev.BouncerNetwork)}
    assert nets["1"]["name"] == "libera" and nets["2"]["name"] == "OFTC red"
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
    srv = await FakeServer(caps=XBNC_CAPS, bnc_networks={"10": "name=libera;host=irc.libera.chat"}).start()
    cfg = Config(networks=[NetworkConfig(name="Mi xBNC", kind="xbnc", servers=[ServerEntry("127.0.0.1", srv.port, False)],
                                         bnc_user="ana", has_server_password=True, nick="ana", reconnect=False)])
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
        assert child.bnc_netid == "10" and child.name == "libera"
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
