"""Import networks from HexChat and mIRC, so moving to xIRC keeps your servers, nicks, channels and commands.

* HexChat: ``servlist.conf`` (one network per ``N=`` line; ``S=host/+port``, ``J=#chan,key``, ``C=command``,
  ``F=`` flags, ``L=``/``P=`` login) and, for the nicks of networks that use the global ones, ``hexchat.conf``.
* mIRC: ``servers.ini`` (``nN=DescriptionSERVER:host:portsGROUP:network``, ``+`` before the port for TLS),
  ``mirc.ini`` (nicks) and ``aliases.ini`` (aliases).

Passwords found in those files are returned apart (``ImportedNetwork.password``), so the caller saves them in
the system's password store and never in xIRC's configuration file.
"""
from __future__ import annotations

import configparser
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ..config.settings import NetworkConfig, ServerEntry
from ..i18n import _

# HexChat (src/common/servlist.h)
HC_FLAG_USE_GLOBAL = 2
HC_FLAG_USE_SSL = 4
HC_FLAG_AUTO_CONNECT = 8
HC_LOGIN = {1: "nickserv", 2: "nickserv", 6: "sasl_plain", 7: "server", 10: "sasl_external"}


@dataclass
class ImportedNetwork:
    network: NetworkConfig
    password: str = ""          # where it goes: the server password or the login password (auth_method)
    password_kind: str = ""     # "server_password" | "auth_password" | ""


@dataclass
class ImportResult:
    source: str
    networks: list[ImportedNetwork] = field(default_factory=list)
    aliases: dict[str, str] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)   # what could not be read, said in words


def _read(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _server(spec: str, network_tls: bool, default_port: int) -> ServerEntry | None:
    host, _sep, port = spec.strip().rpartition("/") if "/" in spec else (spec.strip(), "", "")
    tls = network_tls
    if port.startswith("+"):
        tls, port = True, port[1:]
    try:
        number = int(port) if port else (6697 if tls else default_port)
    except ValueError:
        return None
    entry = ServerEntry(host.strip(), number, tls)
    try:
        entry.validate()
    except ValueError:
        return None
    return entry


# ------------------------------------------------------------------ HexChat

def hexchat_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", "")) / "HexChat"
    for p in (Path.home() / ".config" / "hexchat", Path.home() / ".var/app/io.github.Hexchat/config/hexchat",
              Path.home() / "snap/hexchat/current/.config/hexchat"):
        if (p / "servlist.conf").exists():
            return p
    return Path.home() / ".config" / "hexchat"


def _hexchat_globals(folder: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    conf = folder / "hexchat.conf"
    if conf.exists():
        for line in _read(conf).splitlines():
            key, sep, value = line.partition(" = ")
            if sep and key.strip() in ("irc_nick1", "irc_nick2", "irc_nick3", "irc_user_name", "irc_real_name"):
                out[key.strip()] = value.strip()
    return out


def import_hexchat(folder: Path | None = None) -> ImportResult:
    folder = folder or hexchat_dir()
    result = ImportResult("HexChat")
    servlist = folder / "servlist.conf"
    if not servlist.exists():
        result.skipped.append(_("{path}: no existe").format(path=servlist))
        return result
    glob = _hexchat_globals(folder)
    blocks: list[dict[str, list[str]]] = []
    for line in _read(servlist).splitlines():
        key, sep, value = line.partition("=")
        if not sep or len(key) != 1:
            continue
        if key == "N":
            blocks.append({"N": [value]})
        elif blocks:
            blocks[-1].setdefault(key, []).append(value)
    for b in blocks:
        name = b["N"][0].strip() or "HexChat"
        one = lambda k, default="": (b.get(k) or [default])[0]       # noqa: E731
        try:
            flags = int(one("F", "0") or 0)
        except ValueError:
            flags = 0
        tls = bool(flags & HC_FLAG_USE_SSL)
        servers = [s for s in (_server(v, tls, 6667) for v in b.get("S", [])) if s]
        if not servers:
            result.skipped.append(_("{name}: sin servidores válidos").format(name=name))
            continue
        use_global = bool(flags & HC_FLAG_USE_GLOBAL) or not one("I")
        nick = (glob.get("irc_nick1") if use_global else one("I")) or "xirc_user"
        alt = [n for n in ((glob.get("irc_nick2"), glob.get("irc_nick3")) if use_global else (one("i"),)) if n]
        net = NetworkConfig(name=name, servers=servers, nick=nick, alt_nicks=alt,
                            username=(glob.get("irc_user_name") if use_global else one("U")) or "xirc",
                            realname=(glob.get("irc_real_name") if use_global else one("R")) or "xIRC user",
                            autoconnect=bool(flags & HC_FLAG_AUTO_CONNECT))
        for j in b.get("J", []):
            chan, _sep, key = j.partition(",")
            if chan.strip():
                net.autojoin.append(f"{chan.strip()} {key.strip()}".strip())
        net.perform = [c.strip() for c in b.get("C", []) if c.strip()]
        item = ImportedNetwork(net)
        password = one("P")
        try:
            login = HC_LOGIN.get(int(one("L", "0") or 0), "server" if password else "")
        except ValueError:
            login = ""
        if password:
            if login in ("", "server"):
                item.password, item.password_kind = password, "server_password"
                net.has_server_password = True
            elif login != "sasl_external":
                net.auth_method = login
                net.auth_username = nick
                item.password, item.password_kind = password, "auth_password"
                net.has_auth_password = True
        if login == "sasl_external":
            net.auth_method = "sasl_external"
        result.networks.append(item)
    return result


# ------------------------------------------------------------------ mIRC

def mirc_dir() -> Path:
    return Path(os.environ.get("APPDATA", str(Path.home()))) / "mIRC"


SERVER_RE = re.compile(r"SERVER:(?P<host>[^:\s]+):(?P<ports>[^\s]*?)(?=GROUP:|PASS:|$)(?:GROUP:(?P<group>[^\s]*?))?"
                       r"(?:PASS:(?P<pass>.*))?$")


def _ini(path: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    cp.read_string(_read(path))
    return cp


def import_mirc(folder: Path | None = None) -> ImportResult:
    folder = folder or mirc_dir()
    result = ImportResult("mIRC")
    nick, anick, real = "xirc_user", [], "xIRC user"
    if (folder / "mirc.ini").exists():
        try:
            ini = _ini(folder / "mirc.ini")
            if ini.has_section("mirc"):
                nick = ini.get("mirc", "nick", fallback="") or nick
                anick = [n for n in [ini.get("mirc", "anick", fallback="")] if n]
                real = ini.get("mirc", "user", fallback="") or real
        except configparser.Error as exc:
            result.skipped.append(f"mirc.ini: {exc}")
    servers_ini = folder / "servers.ini"
    if servers_ini.exists():
        groups: dict[str, list[ServerEntry]] = {}
        passwords: dict[str, str] = {}
        try:
            ini = _ini(servers_ini)
        except configparser.Error as exc:
            ini = None
            result.skipped.append(f"servers.ini: {exc}")
        if ini is not None and ini.has_section("servers"):
            for _key, value in ini.items("servers"):
                m = SERVER_RE.search(value)
                if not m:
                    continue
                ports = (m.group("ports") or "").split(",")[0]
                tls = ports.startswith("+")
                first = ports.lstrip("+").split("-")[0]
                entry = _server(f"{m.group('host')}/{'+' if tls else ''}{first}", tls, 6667)
                if entry is None:
                    continue
                group = m.group("group") or m.group("host")
                groups.setdefault(group, []).append(entry)
                if m.group("pass"):
                    passwords.setdefault(group, m.group("pass"))
        for group, servers in groups.items():
            net = NetworkConfig(name=group, servers=servers[:8], nick=nick, alt_nicks=anick, realname=real)
            item = ImportedNetwork(net)
            if passwords.get(group):
                item.password, item.password_kind = passwords[group], "server_password"
                net.has_server_password = True
            result.networks.append(item)
    else:
        result.skipped.append(_("{path}: no existe").format(path=servers_ini))
    aliases = folder / "aliases.ini"
    if aliases.exists():
        try:
            ini = _ini(aliases)
            for section in ini.sections():
                for _key, line in ini.items(section):
                    m = re.match(r"\s*/?([A-Za-z][\w-]*)\s+(.+)$", line)
                    if not m:
                        continue
                    name, body = m.group(1).lower(), m.group(2).strip()
                    if "{" in body or "}" in body:
                        # a block of mIRC script: that belongs in a script file, not in an alias
                        result.skipped.append(_("alias /{name}: es un bloque de script; pégalo en el editor de scripts (Alt+R)").format(name=name))
                        continue
                    # mIRC: "#" alone is the current channel ($chan in xIRC); " | " separates commands
                    body = re.sub(r"(?<![\w#$])#(?![\w$#])", "$chan", body)
                    result.aliases[name] = "\n".join(part.strip() for part in body.split(" | "))
        except configparser.Error as exc:
            result.skipped.append(f"aliases.ini: {exc}")
    return result


def apply_import(result: ImportResult, config, secrets) -> tuple[list[NetworkConfig], list[str]]:
    """Add the imported networks that xIRC does not have yet (same name and first server), save their passwords
    in the password store, and add the aliases that do not clash with yours. Returns (added, skipped names)."""
    have = {(n.name.lower(), n.servers[0].host.lower()) for n in config.networks if n.servers}
    added, skipped = [], []
    for item in result.networks:
        n = item.network
        if (n.name.lower(), n.servers[0].host.lower()) in have:
            skipped.append(n.name)
            continue
        config.networks.append(n)
        if item.password and item.password_kind:
            secrets.set(n.id, item.password_kind, item.password)
        added.append(n)
    for name, body in result.aliases.items():
        config.aliases.setdefault(name, body)
    return added, skipped
