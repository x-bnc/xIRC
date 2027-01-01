"""Parsing and serialisation of IRC messages (RFC 1459/2812 + IRCv3 message-tags).

This module is pure (no I/O) and is the only place where raw protocol lines are
turned into structured objects and back.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

# RFC 1459: 512 bytes including CRLF. IRCv3 message-tags: tags section up to
# 8191 bytes (server->client) on top of that.
MAX_LINE_BYTES = 512
MAX_TAGS_BYTES = 8191
MAX_INCOMING_LINE_BYTES = MAX_LINE_BYTES + MAX_TAGS_BYTES + 2

_FORBIDDEN = ("\r", "\n", "\0")


class ProtocolError(ValueError):
    """Raised for malformed lines or attempts to build invalid lines."""


_TAG_UNESCAPE = {":": ";", "s": " ", "\\": "\\", "r": "\r", "n": "\n"}
_TAG_ESCAPE = {";": "\\:", " ": "\\s", "\\": "\\\\", "\r": "\\r", "\n": "\\n"}


def unescape_tag_value(value: str) -> str:
    out = []
    i = 0
    while i < len(value):
        ch = value[i]
        if ch == "\\":
            if i + 1 >= len(value):
                break  # trailing backslash is dropped
            nxt = value[i + 1]
            out.append(_TAG_UNESCAPE.get(nxt, nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def escape_tag_value(value: str) -> str:
    return "".join(_TAG_ESCAPE.get(c, c) for c in value)


@dataclass(frozen=True)
class Prefix:
    nick: str
    user: str | None = None
    host: str | None = None

    @classmethod
    def parse(cls, raw: str) -> "Prefix":
        nick, user, host = raw, None, None
        if "@" in nick:
            nick, host = nick.split("@", 1)
        if "!" in nick:
            nick, user = nick.split("!", 1)
        return cls(nick, user, host)

    @property
    def is_server(self) -> bool:
        return self.user is None and self.host is None and "." in self.nick

    def __str__(self) -> str:
        s = self.nick
        if self.user is not None:
            s += "!" + self.user
        if self.host is not None:
            s += "@" + self.host
        return s


@dataclass
class Message:
    command: str
    params: list[str] = field(default_factory=list)
    tags: dict[str, str] = field(default_factory=dict)
    source: str | None = None

    # ------------------------------------------------------------------ parse
    @classmethod
    def parse(cls, line: str) -> "Message":
        line = line.rstrip("\r\n")
        if not line or not line.strip():
            raise ProtocolError("empty line")
        if "\0" in line:
            raise ProtocolError("NUL byte in line")
        pos = 0
        tags: dict[str, str] = {}
        if line.startswith("@"):
            end = line.find(" ")
            if end == -1:
                raise ProtocolError("line has only tags")
            raw_tags = line[1:end]
            for item in raw_tags.split(";"):
                if not item:
                    continue
                if "=" in item:
                    k, v = item.split("=", 1)
                    tags[k] = unescape_tag_value(v)
                else:
                    tags[item] = ""
            pos = end + 1
            while pos < len(line) and line[pos] == " ":
                pos += 1
        source = None
        if pos < len(line) and line[pos] == ":":
            end = line.find(" ", pos)
            if end == -1:
                raise ProtocolError("line has only a source")
            source = line[pos + 1:end]
            pos = end + 1
            while pos < len(line) and line[pos] == " ":
                pos += 1
        rest = line[pos:]
        if not rest:
            raise ProtocolError("missing command")
        params: list[str] = []
        trailing = None
        if " :" in rest:
            rest, trailing = rest.split(" :", 1)
        parts = [p for p in rest.split(" ") if p]
        if not parts:
            raise ProtocolError("missing command")
        command = parts[0].upper()
        if not command.isascii() or not (command.isalpha() or (len(command) == 3 and command.isdigit())):
            raise ProtocolError(f"invalid command {command!r}")
        params = parts[1:]
        if trailing is not None:
            params.append(trailing)
        return cls(command, params, tags, source)

    # ------------------------------------------------------------- serialise
    def serialize(self) -> str:
        """Return the line *without* CRLF. Raises ProtocolError if unsafe."""
        if not self.command or any(c in self.command for c in " \r\n\0:"):
            raise ProtocolError("invalid command")
        out = []
        if self.tags:
            items = []
            for k, v in self.tags.items():
                if not k or any(c in k for c in " ;=\r\n\0"):
                    raise ProtocolError(f"invalid tag key {k!r}")
                items.append(k if v in (None, "") else f"{k}={escape_tag_value(v)}")
            out.append("@" + ";".join(items))
        if self.source:
            out.append(":" + self.source)
        out.append(self.command)
        for i, p in enumerate(self.params):
            if any(c in p for c in _FORBIDDEN):
                raise ProtocolError("parameter contains CR, LF or NUL")
            last = i == len(self.params) - 1
            if last and (p == "" or " " in p or p.startswith(":")):
                out.append(":" + p)
            else:
                if p == "" or " " in p or p.startswith(":"):
                    raise ProtocolError("only the last parameter may contain spaces")
                out.append(p)
        return " ".join(out)

    # ---------------------------------------------------------------- helpers
    @property
    def prefix(self) -> Prefix | None:
        return Prefix.parse(self.source) if self.source else None

    @property
    def nick(self) -> str | None:
        p = self.prefix
        return p.nick if p else None

    def param(self, index: int, default: str = "") -> str:
        try:
            return self.params[index]
        except IndexError:
            return default

    @property
    def time(self) -> datetime:
        """server-time tag if present and valid, otherwise current UTC time."""
        raw = self.tags.get("time")
        if raw:
            try:
                t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                pass
            else:
                # the spec requires UTC with "Z"; a time without a zone is taken as UTC so that it can be
                # compared with every other time (a naive datetime would raise TypeError when sorting)
                return t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc)


def build(command: str, *params: str, tags: dict[str, str] | None = None) -> str:
    return Message(command, list(params), tags or {}).serialize()


def decode_line(raw: bytes, fallback: str = "cp1252") -> str:
    """Decode a raw line as UTF-8, falling back to a legacy encoding."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode(fallback, errors="replace")


def split_text_for_line(text: str, max_bytes: int) -> list[str]:
    """Split *text* into chunks of at most *max_bytes* UTF-8 bytes.

    Prefers splitting at whitespace and never cuts inside a code point.
    """
    if max_bytes < 16:
        max_bytes = 16
    chunks: list[str] = []
    remaining = text
    while remaining:
        encoded = remaining.encode("utf-8")
        if len(encoded) <= max_bytes:
            chunks.append(remaining)
            break
        cut = encoded[:max_bytes].decode("utf-8", errors="ignore")
        space = cut.rfind(" ")
        if space > len(cut) // 2:
            piece = cut[:space]
            remaining = remaining[space + 1:]
        else:
            piece = cut
            remaining = remaining[len(cut):]
        chunks.append(piece)
    return chunks
