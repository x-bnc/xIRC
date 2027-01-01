import pytest

from xirc.protocol import ctcp, formatting
from xirc.protocol.isupport import ISupport, casefold, parse_modes
from xirc.protocol.message import (Message, Prefix, ProtocolError, escape_tag_value, split_text_for_line,
                                   unescape_tag_value, decode_line)


def test_parse_simple():
    m = Message.parse(":nick!user@host PRIVMSG #chan :hello world")
    assert m.command == "PRIVMSG"
    assert m.params == ["#chan", "hello world"]
    assert m.prefix == Prefix("nick", "user", "host")
    assert m.nick == "nick"


def test_parse_tags_and_escaping():
    m = Message.parse(r"@time=2026-01-01T00:00:00.000Z;msgid=abc;x=a\sb\:c\\d\n;flag :n!u@h PRIVMSG #c :hi")
    assert m.tags["x"] == "a b;c\\d\n"
    assert m.tags["flag"] == ""
    assert m.time.year == 2026


def test_tag_escape_roundtrip():
    for v in ["a b", "x;y", "back\\slash", "line\r\nbreak", "end\\"]:
        assert unescape_tag_value(escape_tag_value(v)) == v


def test_trailing_backslash_dropped():
    assert unescape_tag_value("abc\\") == "abc"


def test_parse_numeric_and_empty_trailing():
    m = Message.parse(":srv 001 me :")
    assert m.params == ["me", ""]
    m = Message.parse("PING :token with spaces")
    assert m.params == ["token with spaces"]


def test_parse_colon_in_trailing():
    m = Message.parse(":a!b@c PRIVMSG #x ::) smile")
    assert m.params[1] == ":) smile"


def test_parse_multiple_spaces():
    m = Message.parse(":srv  MODE   #chan  +o  nick")
    assert m.params == ["#chan", "+o", "nick"]


@pytest.mark.parametrize("bad", ["", "   ", "@tags-only", ":src-only", ":src 12 x", "PRIV\0MSG x"])
def test_parse_malformed(bad):
    with pytest.raises(ProtocolError):
        Message.parse(bad)


def test_serialize_and_injection_protection():
    assert Message("PRIVMSG", ["#c", "hi there"]).serialize() == "PRIVMSG #c :hi there"
    assert Message("PRIVMSG", ["#c", ":)"]).serialize() == "PRIVMSG #c ::)"
    assert Message("JOIN", ["#c"]).serialize() == "JOIN #c"
    with pytest.raises(ProtocolError):
        Message("PRIVMSG", ["#c", "hi\r\nQUIT :pwned"]).serialize()
    with pytest.raises(ProtocolError):
        Message("PRIVMSG", ["#c x", "text"]).serialize()


def test_serialize_tags():
    line = Message("TAGMSG", ["#c"], {"+typing": "active", "label": "a b"}).serialize()
    assert line == r"@+typing=active;label=a\sb TAGMSG #c"


def test_decode_fallback():
    assert decode_line("ñ".encode("utf-8")) == "ñ"
    assert decode_line("ñ".encode("latin-1")) == "ñ"


def test_split_text_respects_utf8_and_words():
    text = "palabra " * 100 + "🚀" * 50
    chunks = split_text_for_line(text, 100)
    assert all(len(c.encode()) <= 100 for c in chunks)
    assert "".join(chunks).replace(" ", "") == text.replace(" ", "")


def test_casemapping():
    assert casefold("Nick[]\\^") == "nick{}|~"
    assert casefold("Nick[]", "ascii") == "nick[]"
    assert casefold("A^", "strict-rfc1459") == "a^"


def test_isupport_and_modes():
    i = ISupport()
    i.update(["PREFIX=(qaohv)~&@%+", "CHANMODES=beI,k,l,imnpst", "NETWORK=Libera\\x20Chat", "CASEMAPPING=ascii",
              "TARGMAX=PRIVMSG:4,NOTICE:", "MONITOR=100", "STATUSMSG=@+"])
    assert i.network == "Libera Chat"
    assert i.symbol_for_mode("h") == "%"
    assert i.split_prefixes("@+nick") == ("@+", "nick")
    assert i.targmax_for("PRIVMSG") == 4 and i.targmax_for("NOTICE") == 0 and i.targmax_for("KICK") == 1
    assert i.is_channel("#a") and i.is_channel("@#a") and not i.is_channel("nick")
    changes = parse_modes("+ov-k+lb", ["alice", "bob", "key", "10", "*!*@x"], i)
    assert changes == [(True, "o", "alice"), (True, "v", "bob"), (False, "k", "key"),
                       (True, "l", "10"), (True, "b", "*!*@x")]
    assert parse_modes("-l", [], i) == [(False, "l", None)]
    i.update(["-NETWORK"])
    assert i.network is None


def test_ctcp():
    assert ctcp.parse("\x01VERSION\x01") == ("VERSION", "")
    assert ctcp.parse("\x01ACTION waves\x01") == ("ACTION", "waves")
    assert ctcp.parse("\x01ACTION unterminated") == ("ACTION", "unterminated")
    assert ctcp.parse("normal") is None
    assert ctcp.encode("PING", "123") == "\x01PING 123\x01"
    with pytest.raises(ValueError):
        ctcp.encode("PING", "a\x01b")


def test_formatting():
    spans = formatting.parse("\x02bold\x02 \x0304,01red\x03 \x1ditalic\x0f plain \x04ff8800hex")
    assert spans[0].text == "bold" and spans[0].style.bold
    red = next(s for s in spans if s.text == "red")
    assert red.style.fg == "#ff0000" and red.style.bg == "#000000"
    assert next(s for s in spans if s.text == "italic").style.italic
    assert next(s for s in spans if s.text == " plain ").style.plain
    assert next(s for s in spans if s.text == "hex").style.fg == "#ff8800"
    assert formatting.strip("\x02a\x0312,4b\x0fc") == "abc"
    # comma not followed by digit is text
    assert formatting.strip("\x034,text") == ",text"


def test_line_reader_lone_cr_ends_line():
    from xirc.core.transport import LineReader
    r = LineReader()
    assert r.feed(b"PING :a\rPRIVMSG #c :hola\r") == [b"PING :a"]
    assert r.feed(b"\nX\r\n") == [b"PRIVMSG #c :hola", b"X"]     # CRLF split across chunks is one line end


def test_isupport_follows_modern_irc_defaults():
    from xirc.protocol.isupport import ISupport
    i = ISupport()
    assert i.is_channel("#a") and i.is_channel("&b")             # CHANTYPES not advertised: "#&"
    assert i.targmax_for("JOIN") == 0 and i.targmax_for("PRIVMSG") == 1
    i.update(["CHANTYPES=", "NICKLEN=9", "TARGMAX=PRIVMSG:3"])
    assert not i.is_channel("#a")                                 # empty CHANTYPES: no channels at all
    assert i.nicklen == 9 and i.targmax_for("PRIVMSG") == 3 and i.targmax_for("JOIN") == 1
    i.update(["-CHANTYPES", "-NICKLEN", "-TARGMAX"])              # negation: back to the defaults
    assert i.is_channel("#a") and i.nicklen == 30 and i.targmax == {}
