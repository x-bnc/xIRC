"""DCC: file transfers (SEND/RESUME/ACCEPT, active and passive) and DCC CHAT.

Incoming offers are never accepted without the user's consent unless the user
enabled auto-accept. Received file names are sanitised and existing files are
never overwritten.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import re
import secrets
import socket
import struct
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from ..protocol import ctcp
from . import events as ev
from ..i18n import _

if TYPE_CHECKING:  # pragma: no cover
    from .manager import Manager
    from .session import Session

log = logging.getLogger(__name__)

CHUNK = 64 * 1024
CONNECT_TIMEOUT = 30
WAIT_TIMEOUT = 180
MAX_PENDING_OFFERS = 20
FINAL_STATES = ("done", "failed", "cancelled", "rejected")


class DccError(Exception):
    pass


@dataclass(frozen=True)
class DccInfo:
    """Immutable snapshot sent to the UI."""
    id: int
    network_id: str
    nick: str
    kind: str              # send | recv | chat
    filename: str
    size: int
    transferred: int
    state: str             # offered | waiting | connecting | active | done | failed | cancelled | rejected
    path: str = ""
    speed: float = 0.0     # bytes/s
    error: str = ""
    passive: bool = False


@dataclass(frozen=True)
class DccChanged(ev.Event):
    info: DccInfo


@dataclass
class Transfer:
    id: int
    network_id: str
    nick: str
    kind: str
    filename: str
    size: int = 0
    path: str = ""
    state: str = "offered"
    transferred: int = 0
    offset: int = 0
    peer_host: str = ""
    peer_port: int = 0
    token: str = ""
    passive: bool = False
    error: str = ""
    started: float = 0.0
    task: asyncio.Task | None = None
    server: asyncio.base_events.Server | None = None
    writer: asyncio.StreamWriter | None = None
    listen_port: int = 0
    accept_event: asyncio.Event = field(default_factory=asyncio.Event)
    last_emit: float = 0.0

    def info(self) -> DccInfo:
        elapsed = max(0.001, time.monotonic() - self.started) if self.started else 0
        speed = (self.transferred / elapsed) if elapsed else 0.0
        return DccInfo(self.id, self.network_id, self.nick, self.kind, self.filename, self.size,
                       self.offset + self.transferred, self.state, self.path, speed, self.error, self.passive)


_BAD_CHARS = re.compile(r'[\x00-\x1f<>:"/\\|?*]')


def sanitize_filename(name: str) -> str:
    name = name.replace("\\", "/").split("/")[-1]
    name = _BAD_CHARS.sub("_", name).strip().lstrip(".")
    if not name or name in (".", ".."):
        name = "archivo"
    stem = name.split(".")[0].upper()
    if stem in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"(COM|LPT)\d", stem):
        name = "_" + name
    return name[:200]


def unique_path(directory: Path, name: str) -> Path:
    p = directory / name
    if not p.exists():
        return p
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    for i in range(1, 10000):
        cand = directory / (f"{stem} ({i}).{ext}" if ext else f"{stem} ({i})")
        if not cand.exists():
            return cand
    raise DccError(_("No se encontró un nombre de archivo libre"))


def split_dcc_args(arg: str) -> list[str]:
    """Split a DCC argument string honouring a quoted file name."""
    out: list[str] = []
    i = 0
    while i < len(arg):
        if arg[i] == " ":
            i += 1
            continue
        if arg[i] == '"':
            end = arg.find('"', i + 1)
            if end == -1:
                end = len(arg)
            out.append(arg[i + 1:end])
            i = end + 1
        else:
            end = arg.find(" ", i)
            if end == -1:
                end = len(arg)
            out.append(arg[i:end])
            i = end
    return out


def decode_ip(value: str) -> str:
    if value.isdigit():
        n = int(value)
        if n <= 0 or n > 0xFFFFFFFF:
            raise DccError(_("Dirección IP no válida"))
        return str(ipaddress.IPv4Address(n))
    try:
        ip = ipaddress.ip_address(value)
    except ValueError as exc:
        raise DccError(_("Dirección IP no válida")) from exc
    if ip.is_unspecified or ip.is_multicast:
        raise DccError(_("Dirección IP no válida"))
    return str(ip)


def peer_address(value: str, local_server: bool = False) -> str:
    """The address a DCC offer asks xIRC to connect to. Never this computer itself (127.0.0.1, ::1) or a
    link-local or reserved address: otherwise an offer could make xIRC talk to services that only listen
    locally. Addresses of the local network are allowed (DCC between two computers at home), and this computer
    too when the IRC server itself runs on it (local_server)."""
    ip = ipaddress.ip_address(decode_ip(value))
    if (ip.is_loopback and not local_server) or ip.is_link_local or ip.is_reserved:
        raise DccError(_("la oferta apunta a una dirección de este equipo o reservada ({ip})").format(ip=ip))
    return str(ip)


def _local_server(session) -> bool:
    """True when the IRC server (or bouncer) of this session is this computer."""
    conn = getattr(session, "conn", None)
    host = getattr(getattr(conn, "params", None), "host", "") or ""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def encode_ip(ip: str) -> str:
    addr = ipaddress.ip_address(ip)
    return str(int(addr)) if addr.version == 4 else str(addr)


def quote_name(name: str) -> str:
    return f'"{name}"' if " " in name else name


class DccManager:
    def __init__(self, manager: "Manager"):
        self.manager = manager
        self.transfers: dict[int, Transfer] = {}
        self._next = 1

    # --------------------------------------------------------------- utils
    @property
    def prefs(self):
        return self.manager.prefs

    def download_dir(self) -> Path:
        d = self.prefs.dcc_download_dir
        if d:
            return Path(d).expanduser()
        from platformdirs import user_downloads_dir
        return Path(user_downloads_dir())

    def _emit(self, t: Transfer, force: bool = True) -> None:
        now = time.monotonic()
        if not force and now - t.last_emit < 0.4:
            return
        t.last_emit = now
        self.manager._emit(DccChanged(t.network_id, t.info()))

    def _say(self, t: Transfer, text: str, kind: str = "info", key: str | None = None) -> None:
        from .session import ACTIVE
        self.manager._emit(ev.ChatLine(t.network_id, key or ACTIVE, kind, text, datetime.now(timezone.utc)))

    def _new(self, **kw) -> Transfer:
        t = Transfer(id=self._next, **kw)
        self._next += 1
        self.transfers[t.id] = t
        return t

    def _session(self, network_id: str) -> "Session":
        s = self.manager.sessions.get(network_id)
        if s is None or not s.connected:
            raise DccError(_("La red no está conectada"))
        return s

    def _local_ip(self, session: "Session") -> str:
        if self.prefs.dcc_public_ip:
            return decode_ip(self.prefs.dcc_public_ip.strip())
        w = session.conn.writer if session.conn else None
        sock = w.get_extra_info("sockname") if w else None
        if not sock:
            raise DccError(_("No se pudo determinar tu dirección IP; indícala en Preferencias → DCC"))
        return sock[0]

    async def _listen(self, t: Transfer, handler) -> int:
        lo, hi = self.prefs.dcc_port_min, self.prefs.dcc_port_max
        ports = [0] if not lo or not hi or hi < lo else list(range(lo, hi + 1))
        last = None
        for port in ports:
            try:
                # IPv4 only: a DCC offer carries an IPv4 address and one port. host=None would open an IPv4 and an
                # IPv6 socket, each with its own random port, and the port offered could be the IPv6 one.
                t.server = await asyncio.start_server(handler, host="0.0.0.0", port=port)  # nosec B104 - the peer connects from outside
                t.listen_port = t.server.sockets[0].getsockname()[1]
                return t.listen_port
            except OSError as exc:
                last = exc
        raise DccError(_('No hay ningún puerto DCC libre ({last})').format(last=last))

    def _finish(self, t: Transfer, state: str, error: str = "") -> None:
        if t.state in FINAL_STATES:
            return
        t.state = state
        t.error = error
        if t.server:
            t.server.close()
            t.server = None
        if t.writer:
            t.writer.close()
            t.writer = None
        self._emit(t)
        if t.kind == "chat":
            self._say(t, _('Chat DCC con {nick} cerrado').format(nick=t.nick) + (f": {error}" if error else ""), key=f"={t.nick.lower()}")
        elif state == "done":
            verb = _("recibido") if t.kind == "recv" else _("enviado")
            self._say(t, _('DCC: archivo {filename} {verb} ({x} bytes)').format(filename=t.filename, verb=verb, x=t.offset + t.transferred)
                      + (f" → {t.path}" if t.kind == "recv" else ""))
        elif state == "failed":
            self._say(t, _('DCC: transferencia de {filename} con {nick} fallida: {error}').format(filename=t.filename, nick=t.nick, error=error), kind="error")

    # ------------------------------------------------------- incoming CTCP
    def handle_ctcp(self, session: "Session", nick: str, hostmask: str, arg: str) -> None:
        parts = split_dcc_args(arg)
        if not parts:
            return
        sub = parts[0].upper()
        try:
            if sub == "SEND":
                self._on_send(session, nick, parts[1:])
            elif sub == "CHAT":
                self._on_chat(session, nick, parts[1:])
            elif sub == "RESUME":
                self._on_resume(session, nick, parts[1:])
            elif sub == "ACCEPT":
                self._on_accept(session, nick, parts[1:])
            else:
                session._info("\x00active", _('Petición DCC {sub} de {nick} no soportada').format(sub=sub, nick=nick), kind="ctcp")
        except (DccError, ValueError, IndexError) as exc:
            session._info("\x00active", _('Petición DCC no válida de {nick}: {exc}').format(nick=nick, exc=exc), kind="error")

    def _pending(self) -> int:
        return sum(1 for t in self.transfers.values() if t.state == "offered")

    def _on_send(self, session: "Session", nick: str, p: list[str]) -> None:
        if len(p) < 4:
            raise DccError(_("faltan parámetros"))
        name, ip, port, size = p[0], p[1], int(p[2]), int(p[3])
        token = p[4] if len(p) > 4 else ""
        if not 0 <= port <= 65535 or size < 0:
            raise DccError(_("puerto o tamaño no válido"))
        # reply to our own passive offer: peer tells us where to connect
        if port and token:
            for t in self.transfers.values():
                if t.kind == "send" and t.passive and t.token == token and t.state == "waiting":
                    t.peer_host, t.peer_port = peer_address(ip, _local_server(session)), port
                    t.accept_event.set()
                    return
        if self._pending() >= MAX_PENDING_OFFERS:
            raise DccError(_("demasiadas ofertas pendientes"))
        passive = port == 0
        if passive and not token:
            raise DccError(_("oferta pasiva sin token"))
        t = self._new(network_id=session.id, nick=nick, kind="recv", filename=sanitize_filename(name), size=size,
                      peer_host="" if passive else peer_address(ip, _local_server(session)), peer_port=port, token=token, passive=passive)
        t._remote_name = name  # type: ignore[attr-defined]
        self._emit(t)
        human = _human(size)
        self._say(t, _('{nick} quiere enviarte «{filename}» ({human}). Acepta en Herramientas → Transferencias DCC o con /dcc get {nick}').format(nick=nick, filename=t.filename, human=human), kind="invite")
        if self.prefs.dcc_auto_accept:
            self.accept(t.id)

    def _on_chat(self, session: "Session", nick: str, p: list[str]) -> None:
        if len(p) < 3 or p[0].lower() != "chat":
            raise DccError(_("faltan parámetros"))
        ip, port = p[1], int(p[2])
        token = p[3] if len(p) > 3 else ""
        if port and token:
            for t in self.transfers.values():
                if t.kind == "chat" and t.passive and t.token == token and t.state == "waiting":
                    t.peer_host, t.peer_port = peer_address(ip, _local_server(session)), port
                    t.accept_event.set()
                    return
        if self._pending() >= MAX_PENDING_OFFERS:
            raise DccError(_("demasiadas ofertas pendientes"))
        passive = port == 0
        t = self._new(network_id=session.id, nick=nick, kind="chat", filename="chat",
                      peer_host="" if passive else peer_address(ip, _local_server(session)), peer_port=port, token=token, passive=passive)
        self._emit(t)
        self._say(t, _('{nick} te ofrece un chat DCC. Acepta en Herramientas → Transferencias DCC o con /dcc chat {nick}').format(nick=nick),
                  kind="invite")

    def _on_resume(self, session: "Session", nick: str, p: list[str]) -> None:
        # RESUME <file> <port> <position> [token]
        name, port, pos = p[0], int(p[1]), int(p[2])
        token = p[3] if len(p) > 3 else ""
        for t in self.transfers.values():
            if t.kind == "send" and t.state == "waiting" and t.nick.lower() == nick.lower() and \
                    ((token and t.token == token) or (port and t.listen_port == port)):
                if not 0 <= pos < t.size:
                    raise DccError(_("posición de reanudación no válida"))
                t.offset = pos
                session.send_ctcp(nick, "DCC", f"ACCEPT {quote_name(t.filename)} {port} {pos}" + (f" {token}" if token else ""))
                return
        raise DccError(_("RESUME para una transferencia desconocida"))

    def _on_accept(self, session: "Session", nick: str, p: list[str]) -> None:
        name, port, pos = p[0], int(p[1]), int(p[2])
        token = p[3] if len(p) > 3 else ""
        for t in self.transfers.values():
            if t.kind == "recv" and t.state == "resuming" and t.nick.lower() == nick.lower() and \
                    ((token and t.token == token) or (port and t.peer_port == port)):
                t.offset = pos
                t.accept_event.set()
                return
        raise DccError(_("ACCEPT para una transferencia desconocida"))

    # --------------------------------------------------------- user actions
    def accept(self, transfer_id: int, resume: bool = True) -> None:
        t = self.transfers.get(transfer_id)
        if t is None or t.state != "offered":
            raise DccError(_("No hay ninguna oferta pendiente con ese número"))
        if t.kind == "chat":
            t.task = asyncio.get_running_loop().create_task(self._run_chat_incoming(t))
            return
        directory = self.download_dir()
        directory.mkdir(parents=True, exist_ok=True)
        existing = directory / t.filename
        if resume and existing.exists() and 0 < existing.stat().st_size < t.size:
            t.path = str(existing)
            t.offset = existing.stat().st_size
            t.state = "resuming"
        else:
            t.path = str(unique_path(directory, t.filename))
        t.task = asyncio.get_running_loop().create_task(self._run_recv(t))

    def reject(self, transfer_id: int) -> None:
        t = self.transfers.get(transfer_id)
        if t and t.state == "offered":
            self._finish(t, "rejected")

    def cancel(self, transfer_id: int) -> None:
        t = self.transfers.get(transfer_id)
        if t is None or t.state in FINAL_STATES:
            return
        if t.task and not t.task.done():
            t.task.cancel()
        self._finish(t, "cancelled")

    def clear_finished(self) -> None:
        for tid in [i for i, t in self.transfers.items() if t.state in FINAL_STATES]:
            del self.transfers[tid]

    def find_offer(self, network_id: str, nick: str, kind: str) -> Transfer | None:
        for t in reversed(list(self.transfers.values())):
            if t.network_id == network_id and t.nick.lower() == nick.lower() and t.kind == kind and t.state == "offered":
                return t
        return None

    def send_file(self, network_id: str, nick: str, path: str) -> Transfer:
        session = self._session(network_id)
        p = Path(path).expanduser()
        if not p.is_file():
            raise DccError(_('No existe el archivo {p}').format(p=p))
        size = p.stat().st_size
        passive = self.prefs.dcc_passive
        t = self._new(network_id=network_id, nick=nick, kind="send", filename=sanitize_filename(p.name), size=size,
                      path=str(p), passive=passive, token=secrets.token_hex(4) if passive else "", state="waiting")
        t.task = asyncio.get_running_loop().create_task(self._run_send(t, session))
        self._emit(t)
        return t

    def offer_chat(self, network_id: str, nick: str) -> Transfer:
        session = self._session(network_id)
        passive = self.prefs.dcc_passive
        t = self._new(network_id=network_id, nick=nick, kind="chat", filename="chat", passive=passive,
                      token=secrets.token_hex(4) if passive else "", state="waiting")
        t.task = asyncio.get_running_loop().create_task(self._run_chat_outgoing(t, session))
        self._emit(t)
        return t

    def chat_send(self, network_id: str, nick: str, text: str) -> None:
        t = self.chat_for(network_id, nick)
        if t is None or t.writer is None:
            raise DccError(_('No hay un chat DCC activo con {nick}').format(nick=nick))
        for line in text.split("\n"):
            if any(c in line for c in "\r\0"):
                raise DccError(_("Caracteres de control no permitidos"))
            t.writer.write(line.encode("utf-8") + b"\n")
            me = self.manager.sessions[network_id].state.nick if network_id in self.manager.sessions else "yo"
            self.manager._emit(ev.ChatLine(network_id, f"={nick.lower()}", "privmsg", line, datetime.now(timezone.utc),
                                           nick=me, self_msg=True))

    def chat_for(self, network_id: str, nick: str) -> Transfer | None:
        for t in self.transfers.values():
            if t.kind == "chat" and t.network_id == network_id and t.nick.lower() == nick.lower() and t.state == "active":
                return t
        return None

    # --------------------------------------------------------------- tasks
    async def _connect(self, t: Transfer) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        t.state = "connecting"
        self._emit(t)
        try:
            return await asyncio.wait_for(asyncio.open_connection(t.peer_host, t.peer_port), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError) as exc:
            raise DccError(_('no se pudo conectar con {peer_host}:{peer_port} ({x})').format(peer_host=t.peer_host, peer_port=t.peer_port, x=exc or _('tiempo agotado'))) from exc

    async def _wait_incoming(self, t: Transfer) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        fut: asyncio.Future = asyncio.get_running_loop().create_future()

        async def handler(reader, writer):
            if fut.done():
                writer.close()
                return
            fut.set_result((reader, writer))
            if t.server:
                t.server.close()  # one connection only
        await self._listen(t, handler)
        return fut  # type: ignore[return-value]

    async def _run_recv(self, t: Transfer) -> None:
        session = None
        try:
            session = self._session(t.network_id)
            remote = getattr(t, "_remote_name", t.filename)
            if t.state == "resuming":
                port = t.peer_port if not t.passive else 0
                session.send_ctcp(t.nick, "DCC", f"RESUME {quote_name(remote)} {port} {t.offset}"
                                  + (f" {t.token}" if t.token else ""))
                self._emit(t)
                try:
                    await asyncio.wait_for(t.accept_event.wait(), WAIT_TIMEOUT)
                except asyncio.TimeoutError:
                    raise DccError(_("el emisor no aceptó la reanudación"))
            if t.passive:
                fut = await self._wait_incoming(t)
                ip = self._local_ip(session)
                session.send_ctcp(t.nick, "DCC", f"SEND {quote_name(remote)} {encode_ip(ip)} {t.listen_port} {t.size} {t.token}")
                t.state = "waiting"
                self._emit(t)
                reader, writer = await asyncio.wait_for(fut, WAIT_TIMEOUT)
            else:
                reader, writer = await self._connect(t)
            t.writer = writer
            t.state = "active"
            t.started = time.monotonic()
            self._emit(t)
            mode = "ab" if t.offset else "xb"
            with open(t.path, mode) as fh:
                if t.offset:
                    fh.truncate(t.offset)
                while True:
                    data = await asyncio.wait_for(reader.read(CHUNK), 120)
                    if not data:
                        break
                    if t.size:
                        data = data[:max(0, t.size - t.offset - t.transferred)]   # never more than announced
                    fh.write(data)
                    t.transferred += len(data)
                    pos = t.offset + t.transferred
                    writer.write(struct.pack(">I", pos & 0xFFFFFFFF))
                    self._emit(t, force=False)
                    if t.size and pos >= t.size:
                        break
            await writer.drain()
            if t.size and t.offset + t.transferred < t.size:
                raise DccError(_("la conexión se cerró antes de terminar"))
            self._finish(t, "done")
        except asyncio.CancelledError:
            self._finish(t, "cancelled")
            raise
        except (DccError, OSError, asyncio.TimeoutError) as exc:
            self._finish(t, "failed", str(exc) or _("tiempo agotado"))

    async def _run_send(self, t: Transfer, session: "Session") -> None:
        try:
            ip = self._local_ip(session)
            name = quote_name(t.filename)
            if t.passive:
                session.send_ctcp(t.nick, "DCC", f"SEND {name} {encode_ip(ip)} 0 {t.size} {t.token}")
                self._say(t, _('DCC: ofreciendo «{filename}» a {nick} (modo pasivo)…').format(filename=t.filename, nick=t.nick))
                await asyncio.wait_for(t.accept_event.wait(), WAIT_TIMEOUT)
                reader, writer = await self._connect(t)
            else:
                fut = await self._wait_incoming(t)
                session.send_ctcp(t.nick, "DCC", f"SEND {name} {encode_ip(ip)} {t.listen_port} {t.size}")
                self._say(t, _('DCC: ofreciendo «{filename}» a {nick} en el puerto {listen_port}…').format(filename=t.filename, nick=t.nick, listen_port=t.listen_port))
                reader, writer = await asyncio.wait_for(fut, WAIT_TIMEOUT)
            t.writer = writer
            t.state = "active"
            t.started = time.monotonic()
            self._emit(t)
            acked = 0

            async def read_acks():
                nonlocal acked
                buf = b""
                while True:
                    data = await reader.read(4096)
                    if not data:
                        return
                    buf += data
                    while len(buf) >= 4:
                        acked = struct.unpack(">I", buf[:4])[0]
                        buf = buf[4:]
            ack_task = asyncio.create_task(read_acks())
            try:
                with open(t.path, "rb") as fh:
                    fh.seek(t.offset)
                    while True:
                        chunk = fh.read(CHUNK)
                        if not chunk:
                            break
                        writer.write(chunk)
                        await writer.drain()
                        t.transferred += len(chunk)
                        self._emit(t, force=False)
                deadline = time.monotonic() + 60
                target = (t.offset + t.transferred) & 0xFFFFFFFF
                while acked != target and not ack_task.done() and time.monotonic() < deadline:
                    await asyncio.sleep(0.05)
            finally:
                ack_task.cancel()
            self._finish(t, "done")
        except asyncio.CancelledError:
            self._finish(t, "cancelled")
            raise
        except asyncio.TimeoutError:
            self._finish(t, "failed", _("nadie aceptó la oferta a tiempo"))
        except (DccError, OSError) as exc:
            self._finish(t, "failed", str(exc))

    async def _chat_loop(self, t: Transfer, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        t.writer = writer
        t.state = "active"
        t.started = time.monotonic()
        key = f"={t.nick.lower()}"
        self.manager._emit(ev.BufferOpened(t.network_id, f"={t.nick}", key, ev.BufferKind.DCC_CHAT, True))
        self._emit(t)
        self._say(t, _('Chat DCC con {nick} establecido').format(nick=t.nick), key=key)
        while True:
            line = await reader.readline()
            if not line:
                break
            text = line.rstrip(b"\r\n").decode("utf-8", errors="replace")
            parsed = ctcp.parse(text)
            kind, body = ("action", parsed[1]) if parsed and parsed[0] == "ACTION" else ("privmsg", text)
            self.manager._emit(ev.ChatLine(t.network_id, key, kind, body, datetime.now(timezone.utc), nick=t.nick))
        self._finish(t, "done")

    async def _run_chat_incoming(self, t: Transfer) -> None:
        try:
            if t.passive:
                session = self._session(t.network_id)
                fut = await self._wait_incoming(t)
                session.send_ctcp(t.nick, "DCC", f"CHAT chat {encode_ip(self._local_ip(session))} {t.listen_port} {t.token}")
                t.state = "waiting"
                self._emit(t)
                reader, writer = await asyncio.wait_for(fut, WAIT_TIMEOUT)
            else:
                reader, writer = await self._connect(t)
            await self._chat_loop(t, reader, writer)
        except asyncio.CancelledError:
            self._finish(t, "cancelled")
            raise
        except (DccError, OSError, asyncio.TimeoutError) as exc:
            self._finish(t, "failed", str(exc) or _("tiempo agotado"))

    async def _run_chat_outgoing(self, t: Transfer, session: "Session") -> None:
        try:
            ip = encode_ip(self._local_ip(session))
            if t.passive:
                session.send_ctcp(t.nick, "DCC", f"CHAT chat {ip} 0 {t.token}")
                await asyncio.wait_for(t.accept_event.wait(), WAIT_TIMEOUT)
                reader, writer = await self._connect(t)
            else:
                fut = await self._wait_incoming(t)
                session.send_ctcp(t.nick, "DCC", f"CHAT chat {ip} {t.listen_port}")
                reader, writer = await asyncio.wait_for(fut, WAIT_TIMEOUT)
            await self._chat_loop(t, reader, writer)
        except asyncio.CancelledError:
            self._finish(t, "cancelled")
            raise
        except asyncio.TimeoutError:
            self._finish(t, "failed", _("nadie aceptó el chat a tiempo"))
        except (DccError, OSError) as exc:
            self._finish(t, "failed", str(exc))

    def shutdown(self) -> None:
        for t in self.transfers.values():
            if t.task and not t.task.done():
                t.task.cancel()


def _human(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def human_size(n: int) -> str:
    return _human(n)
