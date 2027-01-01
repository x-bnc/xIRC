"""Parsing of irc:// and ircs:// URLs (draft-butcher-irc-url)."""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import unquote, urlsplit
from ..i18n import _


@dataclass(frozen=True)
class IrcUrl:
    host: str
    port: int
    tls: bool
    channels: tuple[str, ...]
    key: str = ""


def parse_irc_url(url: str) -> IrcUrl:
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    if scheme not in ("irc", "ircs"):
        raise ValueError(_("La URL debe empezar por irc:// o ircs://"))
    host = parts.hostname or ""
    if not host or any(c in host for c in " \r\n\0/"):
        raise ValueError(_("La URL no contiene un servidor válido"))
    tls = scheme == "ircs"
    try:
        port = parts.port or (6697 if tls else 6667)
    except ValueError as exc:
        raise ValueError(_("Puerto no válido en la URL")) from exc
    path = unquote(parts.path.lstrip("/"))
    chans = []
    for item in path.split(","):
        item = item.strip()
        if not item or item.lower() in ("isnick", "isserver", "needpass", "needkey"):
            continue
        if any(c in item for c in " \r\n\0\x07"):
            raise ValueError(_("Nombre de canal no válido en la URL"))
        chans.append(item if item[0] in "#&+!" else "#" + item)
    key = ""
    for q in parts.query.split("&"):
        if q.startswith("key="):
            key = unquote(q[4:])
            if any(c in key for c in " ,\r\n\0"):
                raise ValueError(_("Clave de canal no válida en la URL"))
    # irc://host/#chan is parsed by urlsplit as an empty path plus a fragment
    if not chans and parts.fragment:
        frag = unquote(parts.fragment)
        if frag and not any(c in frag for c in " \r\n\0\x07"):
            chans.append("#" + frag)
    return IrcUrl(host.lower(), port, tls, tuple(chans), key)
