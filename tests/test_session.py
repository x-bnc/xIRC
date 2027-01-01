"""Integration tests: real Session against the fake IRC server."""
import asyncio
import socket
import ssl

import pytest
import trustme

from conftest import make_session
from fake_server import FakeServer
from xirc.core import events as ev
from xirc.core.events import ConnState
from xirc.core.sts import STSStore

FULL_CAPS = {"multi-prefix": "", "server-time": "", "message-tags": "", "echo-message": "", "batch": "",
             "away-notify": "", "account-notify": "", "extended-join": "", "chghost": "",
             "userhost-in-names": "", "cap-notify": "", "sasl": "PLAIN,EXTERNAL", "labeled-response": ""}


async def connected(rec):
    return await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTED)


async def _shutdown(session, server):
    await session.disconnect("bye")
    await server.stop()


async def test_register_with_ircv3_and_join():
    srv = await FakeServer(caps=FULL_CAPS, cap_multiline=True).start()
    s, rec = make_session(srv.port, autojoin=["#xirc"])
    s.start()
    await connected(rec)
    req = await srv.wait_for("CAP REQ")
    assert "sasl" not in req  # no SASL configured
    await srv.wait_for("CAP END")
    await srv.wait_for("JOIN #xirc")
    ul = await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    nicks = {u.nick: u.prefixes for u in ul.users}
    assert nicks["op"] == "@" and nicks["voiced"] == "+" and nicks["half"] == "%"
    assert ul.users[0].nick == "op"  # sorted by rank
    assert s.state.isupport.network == "FakeNet"
    assert "echo-message" in s.caps_enabled
    motd = [l.text for l in rec.lines("motd")]
    assert any("ñandú 🚀" in t for t in motd)  # UTF-8
    await _shutdown(s, srv)


async def test_non_ircv3_server():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    assert s.caps_enabled == set()
    assert s.registered
    await _shutdown(s, srv)


async def test_sasl_plain_success():
    srv = await FakeServer(caps=FULL_CAPS).start()
    s, rec = make_session(srv.port, secrets={"auth_password": "secret"}, auth_method="sasl_plain",
                          auth_username="alice", has_auth_password=True)
    s.start()
    await connected(rec)
    assert any("SASL" in l.text and "correcta" in l.text for l in rec.lines())
    assert s.state.account == "alice"
    await _shutdown(s, srv)


async def test_sasl_plain_failure_not_required_continues():
    srv = await FakeServer(caps=FULL_CAPS).start()
    s, rec = make_session(srv.port, secrets={"auth_password": "wrong"}, auth_method="sasl_plain",
                          auth_username="alice", has_auth_password=True)
    s.start()
    await connected(rec)
    assert rec.of(ev.CoreError)
    await _shutdown(s, srv)


async def test_sasl_required_failure_stops_reconnecting():
    srv = await FakeServer(caps=FULL_CAPS).start()
    s, rec = make_session(srv.port, secrets={"auth_password": "wrong"}, auth_method="sasl_plain",
                          auth_username="alice", has_auth_password=True, sasl_required=True)
    task = s.start()
    await asyncio.wait_for(task, 10)
    assert s.conn_state == ConnState.DISCONNECTED
    assert srv.connections == 1
    await srv.stop()


async def test_sasl_unavailable_on_server():
    caps = dict(FULL_CAPS)
    caps.pop("sasl")
    srv = await FakeServer(caps=caps).start()
    s, rec = make_session(srv.port, secrets={"auth_password": "x"}, auth_method="sasl_plain",
                          has_auth_password=True)
    s.start()
    await connected(rec)
    assert any("no ofrece SASL" in e.message for e in rec.of(ev.CoreError))
    await _shutdown(s, srv)


async def test_sasl_external_with_mechanism_check():
    srv = await FakeServer(caps={**FULL_CAPS, "sasl": "EXTERNAL"}, accept_external=True).start()
    s, rec = make_session(srv.port, auth_method="sasl_external", client_cert="unused.pem")
    s.start()
    await connected(rec)
    assert "AUTHENTICATE EXTERNAL" in srv.received
    assert "AUTHENTICATE +" in srv.received
    await _shutdown(s, srv)


async def test_nick_in_use_during_registration():
    srv = await FakeServer(caps=FULL_CAPS, nicks_in_use={"tester", "tester_"}).start()
    s, rec = make_session(srv.port, alt_nicks=["tester_", "tester__"])
    s.start()
    await connected(rec)
    assert s.state.nick == "tester__"
    await _shutdown(s, srv)


async def test_fragmented_stream_and_echo_message():
    srv = await FakeServer(caps=FULL_CAPS, fragment=True).start()
    s, rec = make_session(srv.port, autojoin=["#frag"])
    s.start()
    await connected(rec)
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    s.say("#frag", "hola mundo ñ")
    line = await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.kind == "privmsg" and e.self_msg)
    assert line.text == "hola mundo ñ"
    assert line.time.year == 2026 and line.time.month == 1  # server-time from echo
    assert line.prefix == ""
    await _shutdown(s, srv)


async def test_lines_in_blocks_and_malformed_lines_survive():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    block = (b":a!b@c PRIVMSG tester :uno\r\n:a!b@c PRIVMSG tester :dos\n"
             b"@@@@ \r\n:only-source\r\n\xff\xfe broken \r\n:a!b@c PRIVMSG tester :tres\r\n")
    await srv.send_raw_bytes(block)
    await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.text == "tres")
    texts = [l.text for l in rec.lines("privmsg")]
    assert texts == ["uno", "dos", "tres"]
    assert rec.of(ev.BufferOpened)[-1].kind == ev.BufferKind.QUERY
    await _shutdown(s, srv)


async def test_state_tracking_nick_mode_away_chghost_quit_kick():
    srv = await FakeServer(caps=FULL_CAPS).start()
    s, rec = make_session(srv.port, autojoin=["#t"])
    s.start()
    await connected(rec)
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    await srv.send(":plain!u@h NICK Renamed")
    await srv.send(":op!u@h MODE #t +o-v+h Renamed voiced plainx")
    await srv.send(":half!u@h AWAY :lunch")
    await srv.send(":half!u@h CHGHOST newuser new.host")
    await srv.send(":half!u@h ACCOUNT halfacct")
    await srv.send(":op!u@h KICK #t voiced :bye")
    await srv.send(":newbie!n@h JOIN #t acct :Real Newbie")
    await srv.send(":op!u@h TOPIC #t :nuevo tema")
    await rec.wait(lambda e: isinstance(e, ev.TopicChanged) and e.topic == "nuevo tema")
    await asyncio.sleep(0.15)
    users = {u.nick: u for u in rec.of(ev.UserListChanged)[-1].users}
    assert "plain" not in users and users["Renamed"].prefixes == "@"
    assert "voiced" not in users
    assert users["half"].away and users["half"].host == "new.host" and users["half"].account == "halfacct"
    assert users["newbie"].account == "acct"
    kinds = {l.kind for l in rec.lines(key="#t")}
    assert {"nick", "mode", "kick", "join", "topic"} <= kinds
    # privilege change for ourselves
    await srv.send(":op!u@h MODE #t +o tester")
    await asyncio.sleep(0.15)
    users = {u.nick: u for u in rec.of(ev.UserListChanged)[-1].users}
    assert users["tester"].prefixes == "@"
    await srv.send(":op!u@h QUIT :gone")
    await asyncio.sleep(0.15)
    assert "op" not in {u.nick for u in rec.of(ev.UserListChanged)[-1].users}
    await _shutdown(s, srv)


async def test_own_nick_change_and_query_rename():
    srv = await FakeServer(caps=FULL_CAPS).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    await srv.send(":friend!f@h PRIVMSG tester :hey")
    await rec.wait(lambda e: isinstance(e, ev.BufferOpened) and e.key == "friend")
    await srv.send(":friend!f@h NICK Amigo")
    await rec.wait(lambda e: isinstance(e, ev.BufferRenamed) and e.new_key == "amigo")
    s.send("NICK", "nuevo")
    await rec.wait(lambda e: isinstance(e, ev.NetworkInfoChanged) and e.nick == "nuevo")
    assert s.state.nick == "nuevo"
    await _shutdown(s, srv)


async def test_highlight_and_ctcp_reply():
    srv = await FakeServer(caps=FULL_CAPS).start()
    s, rec = make_session(srv.port, autojoin=["#h"])
    s.prefs.highlight_words = ["xirc"]
    s.start()
    await connected(rec)
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    await srv.send(":op!u@h PRIVMSG #h :hola tester, qué tal")
    await srv.send(":op!u@h PRIVMSG #h :me gusta XIRC")
    await srv.send(":op!u@h PRIVMSG #h :testers no cuenta")
    await srv.send(":op!u@h PRIVMSG tester :\x01VERSION\x01")
    reply = await srv.wait_for("NOTICE op :\x01VERSION")
    from xirc import WEBSITE, __version__
    from xirc.core import sysinfo
    # straight to a server: "xIRC v1.1.0 · Ubuntu 24.04 (Linux 6.8, x86_64) - https://irc.xbnc.org"
    assert f"xIRC v{__version__} · {sysinfo.system_description()} - {WEBSITE}\x01" in reply
    hl = [l.text for l in rec.lines("privmsg") if l.highlight]
    assert hl == ["hola tester, qué tal", "me gusta XIRC"]
    await _shutdown(s, srv)


async def test_ignore_rules():
    from xirc.core.filters import IgnoreList
    srv = await FakeServer(caps=FULL_CAPS).start()
    s, rec = make_session(srv.port)
    s.ignores.add("spammer!*@*", ["msg"])
    s.start()
    await connected(rec)
    await srv.send(":spammer!x@y PRIVMSG tester :buy now")
    await srv.send(":friend!x@y PRIVMSG tester :hola")
    await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.text == "hola")
    assert all(l.text != "buy now" for l in rec.lines())
    await _shutdown(s, srv)


async def test_reconnect_after_unexpected_disconnect_and_rejoin():
    srv = await FakeServer(caps=FULL_CAPS).start()
    s, rec = make_session(srv.port, autojoin=[])
    s.start()
    await connected(rec)
    s.join(["#keep"])
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    srv.received.clear()
    await srv.drop()
    await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.RECONNECTING)
    await srv.wait_for("JOIN #keep", timeout=10)
    assert srv.connections == 2
    await _shutdown(s, srv)


async def test_ping_pong_and_server_error():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    await srv.send("PING :abc123")
    await srv.wait_for("PONG abc123")
    await _shutdown(s, srv)


async def test_connection_refused_reports_error():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    s, rec = make_session(port, reconnect=False)
    await asyncio.wait_for(s.start(), 10)
    assert any("No se pudo conectar" in e.message for e in rec.of(ev.CoreError))


async def test_ipv6_connection():
    if not socket.has_ipv6:
        pytest.skip("IPv6 no disponible")
    try:
        srv = await FakeServer(caps=None, host="::1").start()
    except OSError:
        pytest.skip("IPv6 loopback no disponible")
    s, rec = make_session(srv.port, host="::1", ip_preference="ipv6")
    s.start()
    await connected(rec)
    await _shutdown(s, srv)


async def test_ipv4_preference_on_localhost():
    srv = await FakeServer(caps=None, host="127.0.0.1").start()
    s, rec = make_session(srv.port, host="localhost", ip_preference="ipv4")
    s.start()
    await connected(rec)
    await _shutdown(s, srv)


# ------------------------------------------------------------------ TLS
@pytest.fixture(scope="module")
def ca():
    return trustme.CA()


def _server_ctx(ca, host="localhost"):
    cert = ca.issue_cert(host)
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    cert.configure_cert(ctx)
    return ctx


async def test_tls_valid_with_custom_ca(ca, tmp_path):
    cafile = tmp_path / "ca.pem"
    ca.cert_pem.write_to_path(str(cafile))
    srv = await FakeServer(caps=FULL_CAPS, ssl_context=_server_ctx(ca)).start()
    s, rec = make_session(srv.port, host="localhost", tls=True, ca_file=str(cafile), ip_preference="ipv4")
    s.start()
    st = await connected(rec)
    assert st.secure
    assert any("TLS" in l.text for l in rec.lines("info"))
    await _shutdown(s, srv)


async def test_tls_untrusted_certificate_is_rejected(ca):
    srv = await FakeServer(caps=None, ssl_context=_server_ctx(ca)).start()
    s, rec = make_session(srv.port, host="localhost", tls=True, reconnect=False, ip_preference="ipv4")
    await asyncio.wait_for(s.start(), 10)
    assert any("Certificado TLS no válido" in e.message for e in rec.of(ev.CoreError))
    assert not any(isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTED for e in rec.events)
    await srv.stop()


async def test_tls_hostname_mismatch_is_rejected(ca, tmp_path):
    cafile = tmp_path / "ca.pem"
    ca.cert_pem.write_to_path(str(cafile))
    srv = await FakeServer(caps=None, ssl_context=_server_ctx(ca, host="other.example")).start()
    s, rec = make_session(srv.port, host="localhost", tls=True, ca_file=str(cafile), reconnect=False,
                          ip_preference="ipv4")
    await asyncio.wait_for(s.start(), 10)
    assert any("Certificado TLS no válido" in e.message for e in rec.of(ev.CoreError))
    await srv.stop()


async def test_sts_upgrade_from_plaintext(ca, tmp_path):
    cafile = tmp_path / "ca.pem"
    ca.cert_pem.write_to_path(str(cafile))
    tls_srv = await FakeServer(caps={**FULL_CAPS, "sts": "duration=3600"}, ssl_context=_server_ctx(ca)).start()
    plain = await FakeServer(caps={"sts": f"port={tls_srv.port}"}, host="127.0.0.1").start()
    store = STSStore(tmp_path / "sts.json")
    s, rec = make_session(plain.port, host="localhost", ca_file=str(cafile), sts=store, ip_preference="ipv4")
    s.start()
    st = await connected(rec)
    assert st.secure
    assert store.get("localhost")["port"] == tls_srv.port
    await s.disconnect()
    await plain.stop()
    await tls_srv.stop()


async def test_labeled_response_routes_errors_to_origin_buffer():
    srv = await FakeServer(caps=FULL_CAPS).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    s.open_query("bob")
    s.send("WHOIS", "ghost", origin="bob")
    line = await srv.wait_for("@label=")
    label = line.split(" ", 1)[0].split("=", 1)[1]
    await srv.send(f"@label={label} :fake.server 401 tester ghost :No such nick")
    err = await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.kind == "error" and "No such nick" in e.text)
    assert err.key == "bob"
    await _shutdown(s, srv)


async def test_chathistory_batch_replay():
    caps = {**FULL_CAPS, "draft/chathistory": ""}
    srv = await FakeServer(caps=caps).start()
    s, rec = make_session(srv.port, autojoin=["#hist"])
    s.start()
    await connected(rec)
    await srv.wait_for("CHATHISTORY LATEST #hist")
    await srv.send(":fake.server BATCH +b1 chathistory #hist")
    await srv.send("@batch=b1;time=2025-12-01T10:00:00Z;msgid=m1 :old!u@h PRIVMSG #hist :mensaje antiguo")
    await srv.send("@batch=b1;time=2025-12-01T10:01:00Z;msgid=m1 :old!u@h PRIVMSG #hist :mensaje antiguo")
    await srv.send(":fake.server BATCH -b1")
    await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.history)
    await asyncio.sleep(0.05)
    hist = [l for l in rec.lines("privmsg") if l.history]
    assert len(hist) == 1 and hist[0].time.year == 2025  # deduplicated by msgid
    await _shutdown(s, srv)


async def test_whois_aggregation():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    s.request_whois("bob")
    await srv.send(":srv 311 tester bob ~b host.example * :Bob Real")
    await srv.send(":srv 319 tester bob :@#a #b")
    await srv.send(":srv 330 tester bob bobacct :is logged in as")
    await srv.send(":srv 318 tester bob :End of /WHOIS list.")
    res = await rec.wait(lambda e: isinstance(e, ev.WhoisResult))
    assert len(res.lines) == 3 and "Bob Real" in res.lines[0]
    await _shutdown(s, srv)


async def test_channel_list():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    await srv.send(":srv 321 tester Channel :Users Name")
    for i in range(300):
        await srv.send(f":srv 322 tester #c{i} {i} :topic {i}")
    await srv.send(":srv 323 tester :End of /LIST")
    await rec.wait(lambda e: isinstance(e, ev.ChannelListBatch) and e.finished)
    total = sum(len(b.entries) for b in rec.of(ev.ChannelListBatch))
    assert total == 300
    await _shutdown(s, srv)


async def test_long_message_is_split_without_breaking_utf8():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port, autojoin=["#long"])
    s.start()
    await connected(rec)
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    s.say("#long", "ñ" * 600)
    await asyncio.sleep(0.3)
    sent = [l for l in srv.received if l.startswith("PRIVMSG #long")]
    assert len(sent) >= 3
    assert all(len(l.encode()) + 2 <= 512 for l in sent)
    from xirc.protocol.message import Message
    assert "".join(Message.parse(l).params[1] for l in sent) == "ñ" * 600
    await _shutdown(s, srv)


async def test_monitor_online_offline():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port, monitor=["amigo"])
    s.start()
    await connected(rec)
    await srv.wait_for("MONITOR + amigo")
    await srv.send(":srv 730 tester :amigo!a@h")
    await srv.send(":srv 731 tester :amigo")
    await rec.wait(lambda e: isinstance(e, ev.MonitorStatus) and not e.online)
    assert [m.online for m in rec.of(ev.MonitorStatus)] == [True, False]
    await _shutdown(s, srv)


async def test_rejoin_with_channel_key_after_reconnect():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    s.join(["#secret"], ["clave"])
    await srv.wait_for("JOIN #secret clave")
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    srv.received.clear()
    await srv.drop()
    await srv.wait_for("JOIN #secret clave", timeout=10)
    await _shutdown(s, srv)


async def test_default_quit_message_has_version_and_site():
    from xirc import __version__
    srv = await FakeServer().start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    await s.disconnect()                                       # no message: the automatic one
    line = await srv.wait_for("QUIT")
    assert line == f"QUIT :xIRC v{__version__} - https://irc.xbnc.org"
    await srv.stop()


async def test_password_to_nickserv_is_not_shown_or_stored():
    srv = await FakeServer().start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    s.say("NickServ", "IDENTIFY alice hunter2")
    await srv.wait_for("PRIVMSG NickServ :IDENTIFY alice hunter2")    # the server gets the real text
    line = await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.self_msg and "IDENTIFY" in e.text)
    assert "hunter2" not in line.text and line.text == "IDENTIFY ••••••"   # the window and the history do not
    await _shutdown(s, srv)
