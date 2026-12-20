"""CTCP encoding/decoding (Client-To-Client Protocol)."""
from __future__ import annotations

DELIM = "\x01"


def is_ctcp(text: str) -> bool:
    return len(text) >= 2 and text.startswith(DELIM)


def parse(text: str) -> tuple[str, str] | None:
    """Return (COMMAND, argument) for a CTCP payload, or None."""
    if not is_ctcp(text):
        return None
    body = text[1:]
    if body.endswith(DELIM):
        body = body[:-1]
    if not body:
        return None
    cmd, _, arg = body.partition(" ")
    cmd = cmd.upper()
    if not cmd or not all(c.isalnum() or c in "-_" for c in cmd):
        return None
    return cmd, arg


def encode(command: str, argument: str = "") -> str:
    command = command.upper()
    if DELIM in command or DELIM in argument:
        raise ValueError("CTCP payload may not contain \\x01")
    return f"{DELIM}{command}{(' ' + argument) if argument else ''}{DELIM}"


def action(text: str) -> str:
    return encode("ACTION", text)
