"""Property-based fuzzing of everything that parses untrusted input.

Each parser must either succeed or raise its documented error; it must never crash with another
exception, hang, or produce output that breaks the next step. Run more examples with:

    XIRC_FUZZ_EXAMPLES=20000 python -m pytest tests/test_fuzz.py
"""
import os

import pytest

hypothesis = pytest.importorskip("hypothesis")
from hypothesis import HealthCheck, given, settings, strategies as st  # noqa: E402

from xirc.core.ircurl import parse_irc_url  # noqa: E402
from xirc.core.mscript import ScriptError, parse_script, safe_calc, split_statements, wildmatch  # noqa: E402
from xirc.core.transport import LineReader  # noqa: E402
from xirc.protocol import ctcp, formatting  # noqa: E402
from xirc.protocol.isupport import ISupport, parse_modes  # noqa: E402
from xirc.protocol.message import Message, ProtocolError  # noqa: E402

N = int(os.environ.get("XIRC_FUZZ_EXAMPLES", "600"))
FUZZ = settings(max_examples=N, deadline=None, suppress_health_check=list(HealthCheck), derandomize=True)

# IRC-ish alphabet so the fuzzer reaches the interesting branches, plus arbitrary unicode
irc_chars = st.sampled_from(list("@;=:!# \\abcAZ019-_.,*+%&~\x01\x02\x03\x0f\x16\x1d\x1f\x00\r\n\u2068é漢🚀"))
irc_text = st.one_of(st.text(irc_chars, max_size=300), st.text(max_size=300))


@FUZZ
@given(irc_text)
def test_message_parse_never_crashes(line):
    try:
        m = Message.parse(line)
    except ProtocolError:
        return
    assert m.command and m.command == m.command.upper()
    again = Message.parse(m.to_line()) if hasattr(m, "to_line") else m
    assert again.command == m.command and again.params == m.params


@FUZZ
@given(st.lists(st.binary(max_size=700), max_size=12))
def test_line_reader_chunks(chunks):
    r = LineReader()
    for c in chunks:
        for line in r.feed(c):
            assert b"\n" not in line and b"\r" not in line


@FUZZ
@given(irc_text)
def test_formatting(text):
    spans = formatting.parse(text)
    plain = formatting.strip(text)
    assert "".join(s.text for s in spans) == plain
    assert not any(ch in plain for ch in "\x02\x03\x0f\x16\x1d\x1f\x1e\x11\x04")


@FUZZ
@given(irc_text)
def test_ctcp(text):
    r = ctcp.parse(text)
    if r is not None:
        cmd, _arg = r
        assert isinstance(cmd, str)


@FUZZ
@given(st.lists(irc_text, max_size=8), irc_text, st.lists(irc_text, max_size=6))
def test_isupport_and_modes(tokens, modestring, args):
    isup = ISupport()
    isup.update(tokens)
    out = parse_modes(modestring, args, isup)
    assert all(isinstance(t[1], str) and len(t[1]) == 1 for t in out)


@FUZZ
@given(st.one_of(st.text(max_size=120), st.builds(lambda a, b: f"irc{a}://{b}", st.sampled_from(["", "s"]), irc_text)))
def test_irc_urls(url):
    try:
        u = parse_irc_url(url)
    except ValueError:
        return
    assert u.host and 0 < u.port < 65536


@FUZZ
@given(st.text(st.sampled_from(list("{}()|$%,;: \n\tabcifwhlesvartn=<>!&*#0123456789+-")), max_size=400))
def test_script_parser(text):
    try:
        parse_script(text, "fuzz")
    except ScriptError:
        pass
    split_statements(text)


@FUZZ
@given(st.text(st.sampled_from(list("0123456789+-*/%().^ abe")), max_size=60))
def test_calc_is_safe(expr):
    try:
        v = safe_calc(expr)
    except (ScriptError, ValueError, ZeroDivisionError, OverflowError, SyntaxError):
        return
    float(v)                       # $calc returns the number as text


@FUZZ
@given(st.text(st.sampled_from(list("*?ab")), max_size=30), st.text(st.sampled_from(list("ab")), max_size=30))
def test_wildmatch_terminates(pattern, text):
    assert wildmatch(pattern, text) in (True, False)
