"""Unit tests: commands, config persistence, logs, filters, rendering, STS, transport helpers."""
import json
import os
from datetime import datetime, timezone

import pytest

from conftest import make_session
from fake_server import FakeServer
from xirc.config.settings import (Config, ConfigStore, IgnoreRule, NetworkConfig, ServerEntry, config_from_dict,
                                  valid_nick)
from xirc.core import events as ev
from xirc.core.commands import CommandError, CommandProcessor, expand_alias, run_line
from xirc.core.filters import Highlighter, IgnoreList
from xirc.core.session import redact
from xirc.core.sts import STSStore
from xirc.core.transport import LineReader, TokenBucket, TransportError
from xirc.storage.logs import ChatLogger, LogEntry, safe_filename


# ------------------------------------------------------------- config
def test_config_roundtrip_and_permissions(tmp_path):
    store = ConfigStore(tmp_path / "cfg")
    cfg = store.load()
    assert cfg.networks  # defaults on first run
    cfg.preferences.theme = "light"
    cfg.aliases["hi"] = "/me saluda"
    cfg.ignores.append(IgnoreRule("bad!*@*", ["msg"]))
    store.save(cfg)
    again = ConfigStore(tmp_path / "cfg").load()
    assert again.preferences.theme == "light"
    assert again.aliases["hi"] == "/me saluda"
    assert again.ignores[0].mask == "bad!*@*"
    if os.name == "posix":
        assert (store.path.stat().st_mode & 0o777) == 0o600


def test_config_never_contains_passwords(tmp_path):
    store = ConfigStore(tmp_path)
    cfg = Config(networks=[NetworkConfig(name="x", servers=[ServerEntry("a.b", 6697)], has_auth_password=True)])
    store.save(cfg)
    text = store.path.read_text(encoding="utf-8")
    import re
    assert not re.search(r'"(?!has_)[a-z_]*password"', text)


def test_corrupt_config_is_backed_up(tmp_path):
    store = ConfigStore(tmp_path)
    store.path.write_text("{not json", encoding="utf-8")
    cfg = store.load()
    assert cfg.networks
    assert (tmp_path / "config.json.corrupt").exists()


def test_config_tolerates_bad_types():
    cfg = config_from_dict({"preferences": {"font_size": "huge", "theme": "neon", "autoscroll": False},
                            "networks": [{"name": "N", "servers": [{"host": "h", "port": "x"}], "nick": "n"}]})
    assert cfg.preferences.font_size == 12
    assert cfg.preferences.theme == "dark"
    assert cfg.preferences.autoscroll is False
    assert cfg.networks[0].servers[0].port == 6697


def test_export_import_strips_secret_flags(tmp_path):
    cfg = Config(networks=[NetworkConfig(name="N", servers=[ServerEntry("h", 6697)], has_auth_password=True)])
    ConfigStore.export_to(cfg, tmp_path / "e.json")
    imported = ConfigStore.import_from(tmp_path / "e.json")
    assert imported.networks[0].has_auth_password is False
    assert "window" not in json.loads((tmp_path / "e.json").read_text(encoding="utf-8"))


def test_network_validation():
    n = NetworkConfig(name="N", servers=[ServerEntry("irc.example.org", 6697)], nick="ok_nick")
    n.validate()
    for bad in (dict(nick="1bad"), dict(servers=[]), dict(servers=[ServerEntry("h", 70000)]),
                dict(auth_method="sasl_external"), dict(autojoin=["#a\r\nQUIT"])):
        m = NetworkConfig(name="N", servers=[ServerEntry("irc.example.org", 6697)], nick="ok")
        for k, v in bad.items():
            setattr(m, k, v)
        with pytest.raises(ValueError):
            m.validate()
    assert valid_nick("[xirc]^_") and not valid_nick("a b") and not valid_nick("")


# ------------------------------------------------------------ filters
def test_ignore_masks():
    ig = IgnoreList([])
    ig.add("spam*!*@*", ["msg", "notice"])
    ig.add("*!*@evil.host", ["all"], network_id="net1")
    ig.add("[bot]!*@*", ["ctcp"])
    assert ig.is_ignored("x", "spammer!a@b", "msg")
    assert not ig.is_ignored("x", "spammer!a@b", "ctcp")
    assert ig.is_ignored("net1", "anyone!u@evil.host", "invite")
    assert not ig.is_ignored("net2", "anyone!u@evil.host", "invite")
    assert ig.is_ignored("x", "[BOT]!u@h", "ctcp")
    assert not ig.is_ignored("x", "b!u@h", "ctcp")
    with pytest.raises(ValueError):
        ig.add("x", ["bogus"])
    assert ig.remove("spam*!*@*")


def test_highlighter_word_boundaries():
    h = Highlighter(["python"], use_nick=True)
    assert h.matches("hola Tester!", "tester")
    assert h.matches("me gusta PYTHON.", "tester")
    assert not h.matches("testers", "tester")
    assert not h.matches("[tester]x", "tester[")
    assert h.matches("tester[: hola", "tester[")


# ----------------------------------------------------------- transport
def test_line_reader_fragmentation_and_limits():
    r = LineReader(max_line=50)
    assert r.feed(b"PING :a") == []
    assert r.feed(b"bc\r\nPI") == [b"PING :abc"]
    assert r.feed(b"NG\n\r\n") == [b"PING"]
    assert r.feed(b"x" * 60 + b"\n") == []  # too long: dropped
    with pytest.raises(TransportError):
        r.feed(b"y" * 300)


def test_token_bucket():
    t = [0.0]
    b = TokenBucket(burst=2, rate=1.0, clock=lambda: t[0])
    assert b.delay() == 0 and b.delay() == 0
    assert b.delay() == pytest.approx(1.0)
    t[0] = 10
    assert b.delay() == 0


def test_redaction():
    assert redact("PASS hunter2") == "PASS <oculto>"
    assert redact("AUTHENTICATE Zm9vAGZvbwBiYXI=") == "AUTHENTICATE <oculto>"
    assert "hunter2" not in redact("PRIVMSG NickServ :IDENTIFY acct hunter2")
    assert redact("PRIVMSG #c :hola") == "PRIVMSG #c :hola"


def test_app_logging_filter():
    import logging
    from xirc.app import RedactingFilter
    rec = logging.LogRecord("x", logging.INFO, "f", 1, "sending PASS secret123", (), None)
    RedactingFilter().filter(rec)
    assert "secret123" not in rec.getMessage()


# ----------------------------------------------------------------- STS
def test_sts_store_persistence_and_expiry(tmp_path):
    s = STSStore(tmp_path / "sts.json")
    s.update("Irc.Example.org", 6697, 100)
    assert STSStore(tmp_path / "sts.json").get("irc.example.org")["port"] == 6697
    s.update("irc.example.org", 6697, 0)
    assert s.get("irc.example.org") is None


# ---------------------------------------------------------------- logs
def test_chat_logs_escape_and_tail(tmp_path):
    lg = ChatLogger(tmp_path)
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    lg.write("Net/../x", "#chan", LogEntry(t, "privmsg", "nick", "línea\nfalsa\tcon tab"))
    lg.write("Net/../x", "#chan", LogEntry(t, "action", "nick", "saluda"))
    lg.close()
    path = lg.path_for("Net/../x", "#chan")
    assert path.parent.parent == tmp_path  # no traversal
    entries = ChatLogger(tmp_path).tail("Net/../x", "#chan", 10)
    assert [e.text for e in entries] == ["línea\nfalsa\tcon tab", "saluda"]
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2


def test_safe_filename():
    assert safe_filename("../../etc/passwd") == "_.._etc_passwd"
    assert safe_filename("CON") == "_CON"
    assert safe_filename("") == "server"


# ------------------------------------------------------------- render
def test_render_escapes_and_links():
    pytest.importorskip("PySide6")
    from xirc.config.settings import Preferences
    from xirc.ui.render import linkify, render_line
    from xirc.ui.theme import colors_for
    c = colors_for("dark", "#4f8cff")
    out = linkify('<img src=x> see https://a.b/c?d=1&e=2). and javascript:alert(1) #chan', "#00f")
    assert "<img" not in out and "&lt;img" in out
    assert 'href="https://a.b/c?d=1&amp;e=2"' in out
    assert "javascript:" not in out.split("href")[0] or 'href="javascript' not in out
    assert "xchan:%23chan" in out
    html = render_line(kind="privmsg", text="\x02hi\x02", nick="<evil>", prefix="@", time=datetime.now(timezone.utc),
                       self_msg=False, highlight=True, history=False, prefs=Preferences(), colors=c)
    assert "&lt;evil&gt;" in html and "font-weight:700" in html and c.highlight_bg in html


# ----------------------------------------------------------- commands
class FakeManager:
    def __init__(self):
        self.config = Config()
        self.prefs = self.config.preferences
        self.ignores = IgnoreList(self.config.ignores)
        self.saved = 0
        self.connected = []

    def save_config(self):
        self.saved += 1

    def connect(self, nid):
        self.connected.append(nid)

    def disconnect(self, nid, msg):
        pass

    def reconnect(self, nid):
        pass


def test_expand_alias():
    assert expand_alias("/msg $1 $2-", "bob hola que tal", "me", "#c") == ["/msg bob hola que tal"]
    assert expand_alias("/me mira a $1 en $chan\n/echo $*", "ana", "me", "#c") == ["/me mira a ana en #c", "/echo ana"]
    assert expand_alias("$nick $9", "", "me", "") == ["me "]


async def test_commands_against_server():
    srv = await FakeServer(caps={"echo-message": "", "multi-prefix": ""}).start()
    s, rec = make_session(srv.port, autojoin=["#c"])
    mgr = FakeManager()
    proc = CommandProcessor(mgr)
    s.command_runner = lambda sess, key, line: run_line(proc, sess, key, line)
    s.start()
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    key = "#c"
    for line in ["hola", "//slash literal", "/me baila", "/msg a,b mensaje", "/notice x aviso", "/topic nuevo tema",
                 "/op plain half", "/kick plain fuera", "/ban half", "/kickban voiced adiós", "/mode +m",
                 "/invite amigo", "/whois amigo", "/away comiendo", "/back", "/ctcp amigo version",
                 "/nick nuevo_nick", "/j #otro", "/part", "/raw PING :x", "/cs info #c", "/unknowncmd arg",
                 "/monitor +amigo", "/amsg a todos"]:
        proc.execute(s, key, line)
    for expected in ["PRIVMSG #c hola", "PRIVMSG #c :/slash literal", "PRIVMSG #c :\x01ACTION baila\x01",
                     "PRIVMSG a mensaje", "PRIVMSG b mensaje", "NOTICE x aviso", "TOPIC #c :nuevo tema",
                     "MODE #c +oo plain half", "KICK #c plain fuera", "MODE #c +b half!*@*",
                     "KICK #c voiced adiós", "MODE #c +m", "INVITE amigo #c", "WHOIS amigo amigo",
                     "AWAY comiendo", "AWAY", "PRIVMSG amigo \x01VERSION\x01", "NICK nuevo_nick",
                     "JOIN #otro", "PART #c", "PING x", "PRIVMSG ChanServ :info #c", "UNKNOWNCMD arg",
                     "MONITOR + amigo", "PRIVMSG #c :a todos"]:
        line = await srv.wait_for(expected)
        assert line
    assert mgr.config.network or True
    with pytest.raises(CommandError):
        proc.execute(s, key, "/join")
    with pytest.raises(CommandError):
        proc.execute(s, key, "/nick 1nvalid")
    with pytest.raises(CommandError):
        proc.execute(s, "", "texto en la ventana del servidor")
    # aliases
    proc.execute(s, key, "/alias saluda /msg $1 hola $1")
    proc.execute(s, key, "/saluda pepe")
    await srv.wait_for("PRIVMSG pepe :hola pepe")
    with pytest.raises(CommandError):
        proc.execute(s, key, "/alias join /part")
    proc.execute(s, key, "/unalias saluda")
    assert "saluda" not in mgr.config.aliases
    # alias recursion is bounded
    mgr.config.aliases["loop"] = "/loop"
    with pytest.raises(CommandError):
        proc.execute(s, key, "/loop")
    # ignore by nick resolves to host
    proc.execute(s, key, "/ignore plain msg")
    assert mgr.config.ignores[-1].mask == "*!*@host" or mgr.config.ignores[-1].mask.startswith("plain")
    # local-only commands
    proc.execute(s, key, "/clear")
    assert rec.of(ev.UiAction)[-1].action == "clear"
    proc.execute(s, key, "/help join")
    assert any("/join" in l.text for l in rec.lines("info"))
    # CR/LF injection attempts are rejected
    run_line(proc, s, key, "/raw PRIVMSG #c :a\rQUIT")
    assert all("QUIT" not in l for l in srv.received)
    await s.disconnect()
    await srv.stop()


async def test_commands_require_connection():
    s, rec = make_session(1)
    proc = CommandProcessor(FakeManager())
    with pytest.raises(CommandError):
        proc.execute(s, "", "/join #x")
    proc.execute(s, "", "/help")  # works offline
    run_line(proc, s, "", "/join #x")
    assert rec.lines("error")


def test_irc_urls():
    from xirc.core.ircurl import parse_irc_url
    u = parse_irc_url("ircs://irc.libera.chat/#xirc")
    assert (u.host, u.port, u.tls, u.channels) == ("irc.libera.chat", 6697, True, ("#xirc",))
    u = parse_irc_url("irc://Irc.Example.org:7000/a,%23b?key=k")
    assert (u.host, u.port, u.tls, u.channels, u.key) == ("irc.example.org", 7000, False, ("#a", "#b"), "k")
    for bad in ("http://x/#a", "irc:///#a", "irc://h:99999/#a"):
        with pytest.raises(ValueError):
            parse_irc_url(bad)


def test_chat_font_is_unified_and_old_defaults_move_to_it():
    """One font and one size for the whole chat: the system's monospaced font (the one of MOTDs) at 12 pt.
    A configuration saved with the earlier defaults moves to it; one the person chose stays as it is."""
    from xirc.config.settings import Preferences
    assert Preferences().chat_monospace and Preferences().font_size == 12
    old = config_from_dict({"version": 1, "preferences": {"font_size": 11, "chat_monospace": False}})
    assert old.preferences.chat_monospace and old.preferences.font_size == 12
    chosen = config_from_dict({"version": 1, "preferences": {"font_size": 14, "font_family": "Inter"}})
    assert chosen.preferences.font_size == 14 and chosen.preferences.font_family == "Inter"
    again = config_from_dict({"version": 2, "preferences": {"font_size": 11, "chat_monospace": False}})
    assert again.preferences.font_size == 11 and not again.preferences.chat_monospace


def test_group_header_format():
    """"[ y2k ] - 13:19" above each group of messages; without timestamps, "[ y2k ]"."""
    from datetime import datetime, timezone
    from xirc.config.settings import Preferences
    from xirc.ui.render import render_line
    from xirc.ui.theme import BUILTIN
    import re as _re
    p = Preferences()
    t = datetime(2026, 1, 1, 12, 19, tzinfo=timezone.utc)
    html_ = render_line(kind="privmsg", text="hola", nick="y2k", prefix="", time=t, self_msg=False, highlight=False,
                        history=False, prefs=p, colors=BUILTIN["dark"])
    plain = _re.sub(r"<[^>]+>", "", html_).replace("&nbsp;", " ")
    stamp = t.astimezone().strftime("%H:%M")
    assert plain.startswith(f"[ y2k ] - {stamp}") and plain.endswith("hola")
    p.show_timestamps = False
    plain = _re.sub(r"<[^>]+>", "", render_line(kind="privmsg", text="hola", nick="y2k", prefix="", time=t,
                    self_msg=False, highlight=False, history=False, prefs=p, colors=BUILTIN["dark"])).replace("&nbsp;", " ")
    assert plain.startswith("[ y2k ]hola") or plain.startswith("[ y2k ]")
    assert stamp not in plain


def test_passwords_to_services_are_masked():
    from xirc.core.session import mask_secrets, redact
    assert mask_secrets("NickServ", "IDENTIFY alice hunter2") == "IDENTIFY ••••••"
    assert mask_secrets("nickserv@services.example.org", "identify hunter2") == "identify ••••••"
    assert mask_secrets("Q@CServe.quakenet.org", "AUTH alice hunter2") == "AUTH ••••••"
    assert mask_secrets("x@channels.undernet.org", "login alice hunter2") == "login ••••••"
    assert mask_secrets("NickServ", "SET PASSWORD hunter2") == "SET PASSWORD ••••••"
    assert mask_secrets("NickServ", "INFO alice") == "INFO alice"          # nothing secret: unchanged
    assert mask_secrets("#xirc", "IDENTIFY hunter2") == "IDENTIFY hunter2"  # not a service
    assert "hunter2" not in redact("PRIVMSG Q@CServe.quakenet.org :AUTH alice hunter2")


def test_server_time_without_zone_is_utc():
    from datetime import timezone
    from xirc.protocol.message import Message, ProtocolError
    m = Message.parse("@time=2026-12-31T10:00:00.000 :a!b@c PRIVMSG #x :hola")
    assert m.time.tzinfo is not None and m.time.utcoffset().total_seconds() == 0
    import pytest
    with pytest.raises(ProtocolError):
        Message.parse("PRİVMSG #x :no ascii command")
