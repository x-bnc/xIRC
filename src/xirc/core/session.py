"""IRC session: one connection to one network.

Handles registration, IRCv3 capability negotiation, SASL, state tracking,
keep-alive, reconnection and turns server traffic into :mod:`events`.
All methods run on the core asyncio loop.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import random
import re
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Callable

from .. import WEBSITE, __version__
from ..config.settings import NETWORK_PRESETS, NetworkConfig, Preferences
from ..protocol import ctcp
from ..protocol.isupport import parse_modes
from ..protocol.message import Message, Prefix, ProtocolError, decode_line, split_text_for_line
from . import events as ev
from . import fish, sysinfo
from .events import BufferKind, ConnState
from .filters import Highlighter, IgnoreList
from .state import NetworkState
from .proxy import ProxyConfig
from .sts import STSStore, parse_sts_value
from .transport import (ConnectParams, Connection, LineReader, TLSVerificationError, TokenBucket,
                        TransportError, UntrustedCertificate)
from ..i18n import _

log = logging.getLogger(__name__)

ACTIVE = "\x00active"   # pseudo buffer key: "the buffer the user is looking at"
SERVER = ""             # server buffer key

XBNC_BRAND = re.compile(r"\bxBNC v(\d[\w.+-]*) - (https://\S+)")   # how xBNC introduces itself
INTRO_TAIL = 2.0      # seconds the introduction stays open after joining the channels

WANTED_CAPS = {
    "message-tags", "server-time", "account-tag", "extended-join", "away-notify",
    "account-notify", "chghost", "multi-prefix", "userhost-in-names", "batch",
    "labeled-response", "cap-notify", "echo-message", "invite-notify", "setname",
    "draft/chathistory", "chathistory", "sasl", "draft/event-playback", "draft/read-marker",
    "soju.im/bouncer-networks", "soju.im/bouncer-networks-notify",
    "draft/metadata-2",          # profile pictures (the registered "avatar" key) and other user metadata
}

AVATAR_KEY = "avatar"            # IRCv3 registry: a URL, with an optional {size} in pixels


def _added_modes(modes: str) -> set[str]:
    """Letters that a mode string such as "+ix-w" adds."""
    out: set[str] = set()
    adding = True
    for c in modes:
        if c in "+-":
            adding = c == "+"
        elif adding:
            out.add(c)
        else:
            out.discard(c)
    return out


def bnc_login(cfg: NetworkConfig, bound: bool = False) -> str:
    """The xBNC login exactly as its panel shows it: ``user/network@device``."""
    login = cfg.bnc_user
    if cfg.bnc_network and not bound:
        login += f"/{cfg.bnc_network}"
    return f"{login}@{cfg.bnc_device or default_device_name()}"


def default_device_name() -> str:
    import platform
    import re as _re
    host = _re.sub(r"[^A-Za-z0-9_-]", "", platform.node().split(".")[0])[:24] or "pc"
    return f"xirc-{host}".lower()


def parse_attrs(text: str) -> dict:
    from ..protocol.message import unescape_tag_value
    out = {}
    for item in text.split(";"):
        if not item:
            continue
        k, _, v = item.partition("=")
        out[k] = unescape_tag_value(v)
    return out

SENSITIVE_COMMANDS = {"PASS", "AUTHENTICATE", "OPER"}


def _ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


# Messages to account services that carry a password: shown, stored and logged without it.
SERVICE_NICKS = {"nickserv", "ns", "chanserv", "cs", "q", "authserv", "x", "hostserv", "operserv", "botserv",
                 "memoserv", "userserv"}
SECRET_WORDS = {"IDENTIFY", "ID", "REGISTER", "GHOST", "RECOVER", "REGAIN", "RELEASE", "AUTH", "LOGIN", "PASS",
                "PASSWORD", "CONFIRM", "VERIFY", "RESETPASS", "SETPASS"}
HIDDEN = "••••••"


def mask_secrets(target: str, text: str) -> str:
    """'IDENTIFY alice hunter2' to NickServ (or Q, AuthServ, X…) -> 'IDENTIFY ••••••'."""
    if target.split("@", 1)[0].lower() not in SERVICE_NICKS:
        return text
    words = text.split()
    if not words:
        return text
    first = words[0].upper()
    if first in SECRET_WORDS and len(words) > 1:
        return f"{words[0]} {HIDDEN}"
    if first == "SET" and len(words) > 2 and words[1].upper() in ("PASSWORD", "PASS"):
        return f"{words[0]} {words[1]} {HIDDEN}"
    return text


def redact(line: str) -> str:
    """Remove secrets from a raw line before it is ever logged."""
    try:
        msg = Message.parse(line)
    except ProtocolError:
        return _("<línea no válida>")
    if msg.command in SENSITIVE_COMMANDS:
        return f"{msg.command} <oculto>"
    if msg.command in ("PRIVMSG", "NOTICE", "SQUERY") and len(msg.params) >= 2:
        masked = mask_secrets(msg.params[0], msg.params[1])
        if masked != msg.params[1]:
            return f"{msg.command} {msg.params[0]} :{masked}"
    return line


class Session:
    def __init__(self, config: NetworkConfig, *, emit: Callable[[ev.Event], None],
                 prefs: Preferences, ignores: IgnoreList, sts: STSStore,
                 secret_lookup: Callable[[str, str], str | None],
                 command_runner: Callable[["Session", str, str], None] | None = None):
        self.config = config
        self.id = config.id
        self.emit = emit
        self.prefs = prefs
        self.ignores = ignores
        self.sts = sts
        self.secret_lookup = secret_lookup
        self.command_runner = command_runner
        self.dcc_handler: Callable[["Session", str, str, str], None] | None = None
        self.identities: list = []
        self.known_hosts = None                     # certs.KnownHosts
        self.secret_owner = config.bnc_parent or config.id
        self.bind_netid = config.bnc_netid or ""    # soju.im/bouncer-networks child connection
        self.history_lookup: Callable[[str], datetime | None] | None = None
        self.last_seen_lookup: Callable[[], datetime | None] | None = None
        self.filehost: str = ""
        self._typing_sent: dict[str, float] = {}
        self.raw_hooks: list[Callable[["Session", Message], None]] = []
        self.fish = None                      # FishKeyStore (set by the Manager)
        self._dh: dict[str, tuple] = {}       # nick -> pending DH1080 exchange
        self.state = NetworkState()
        self.conn: Connection | None = None
        self.conn_state = ConnState.DISCONNECTED
        self.queries: dict[str, str] = {}          # folded nick -> display
        self.caps_available: dict[str, str] = {}
        self.caps_enabled: set[str] = set()
        self.registered = False
        self.server_name = ""
        self._stop = False
        self._quit_message: str | None = None
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._out: asyncio.Queue[str] = asyncio.Queue()
        self._bucket = TokenBucket(prefs.flood_burst, prefs.flood_rate)
        self._server_index = 0
        self._attempt = 0
        self._last_rx = time.monotonic()
        self._lag_sent: float | None = None
        self.lag_ms: int | None = None
        self._nick_candidates: list[str] = []
        self._cap_negotiating = False
        self._cap_pending = 0
        self._cap_ls_buffer: dict[str, str] = {}
        self._sasl_state: str | None = None
        self._sasl_failed = False
        self._fatal: str | None = None
        self._wait_host = False          # waiting for the hidden host (396) before autojoin
        self._wait_login = False         # waiting for the services login before autojoin
        self._login_target: str | None = None
        self._join_wait_task: asyncio.Task | None = None
        self._rejoin: dict[str, str | None] = {}   # channel -> key, kept across reconnects
        self._rejoin_names: dict[str, str] = {}
        self._join_keys: dict[str, str] = {}
        self._pending_focus: set[str] = set()
        self._dirty_lists: set[str] = set()
        self._flush_handle: asyncio.TimerHandle | None = None
        self._batches: dict[str, dict] = {}
        self.avatars: dict[str, str] = {}   # folded nick -> https URL of their profile picture
        self._labels: dict[str, str] = {}
        self._label_seq = 0
        self._reply_key: str | None = None
        self._whois: dict[str, list[str]] = {}
        self._who_requested: set[str] = set()
        self._list_buffer: list[ev.ChannelListEntry] = []
        self._seen_msgids: dict[str, deque] = {}
        self._ctcp_times: deque[float] = deque(maxlen=4)
        self._sts_upgrade: tuple[str, int] | None = None
        self._highlighter = Highlighter(prefs.highlight_words, prefs.highlight_nick)
        self.state.nick = config.nick

    # =================================================================== API
    @property
    def connected(self) -> bool:
        return self.conn_state in (ConnState.REGISTERING, ConnState.CONNECTED)

    def start(self) -> asyncio.Task:
        if self._task is None or self._task.done():
            self._stop = False
            self._fatal = None
            self._attempt = 0
            self._task = asyncio.get_running_loop().create_task(self.run(), name=f"session-{self.id}")
        return self._task

    async def disconnect(self, message: str | None = None) -> None:
        """User-requested disconnect: send QUIT and do not reconnect."""
        self._stop = True
        from ..config.settings import default_quit_message
        self._quit_message = message if message is not None else (self.prefs.quit_message.strip()
                                                                   or default_quit_message())
        if self.conn and self.connected:
            try:
                self.conn.write_line(Message("QUIT", [self._quit_message]).serialize())
                await asyncio.wait_for(self.conn.drain(), 2)
            except (TransportError, OSError, asyncio.TimeoutError, ProtocolError):
                pass
            await asyncio.sleep(0.2)
        if self.conn:
            await self.conn.close()
        self._wake.set()
        if self._task:
            try:
                await asyncio.wait_for(asyncio.shield(self._task), 5)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()

    def send(self, command: str, *params: str, tags: dict[str, str] | None = None,
             priority: bool = False, origin: str | None = None) -> None:
        """Queue a protocol message. Raises ProtocolError on unsafe input."""
        if tags is None:
            tags = {}
        if origin is not None and "labeled-response" in self.caps_enabled and "batch" in self.caps_enabled:
            self._label_seq += 1
            label = f"x{self._label_seq}"
            tags = {**tags, "label": label}
            self._labels[label] = origin
            if len(self._labels) > 200:
                self._labels.pop(next(iter(self._labels)))
        line = Message(command.upper(), list(params), tags if "message-tags" in self.caps_enabled else {}).serialize()
        if priority:
            self._write_now(line)
        else:
            self._out.put_nowait(line)

    def send_raw(self, line: str) -> None:
        msg = Message.parse(line)  # validates and rejects CR/LF injection
        self._out.put_nowait(msg.serialize())

    def max_text_bytes(self, command: str, target: str) -> int:
        me = self.state.users.get(self.state.fold(self.state.nick))
        user = (me.user if me and me.user else "x" * 10)
        host = (me.host if me and me.host else "x" * 63)
        overhead = len(f":{self.state.nick}!{user}@{host} {command} {target} :".encode()) + 2
        return max(64, 512 - overhead)

    def say(self, target: str, text: str, *, notice: bool = False, action: bool = False,
            origin: str | None = None, reply_to: str = "") -> None:
        if not self.connected:
            raise TransportError(_("No conectado"))
        command = "NOTICE" if notice else "PRIVMSG"
        limit = self.max_text_bytes(command, target) - (10 if action else 0)
        fk = self.fish.get(self.id, target) if self.fish is not None else None
        if fk is None and self.fish is not None and getattr(self.fish, "missing", lambda *a: False)(self.id, target):
            raise TransportError(_('{target} está marcado como cifrado pero su clave FiSH no está disponible: usa /setkey o /delkey. El mensaje no se ha enviado.').format(target=target))
        if fk:
            limit = fish.max_plain_bytes(limit, fk[1])
        # a pasted CRLF or a lone CR is a line break too, and NUL can never be sent: no line is refused for it
        text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\0", "")
        for line in text.split("\n"):
            if not line:
                continue
            for chunk in split_text_for_line(line, limit):
                body = fish.encrypt(fk[0], fk[1], chunk) if fk else chunk
                payload = ctcp.action(body) if action else body
                tags = {"+draft/reply": reply_to} if reply_to and "message-tags" in self.caps_enabled else None
                self.send(command, target, payload, origin=origin, tags=tags)
                reply_to = ""
                if "echo-message" not in self.caps_enabled:
                    self._local_echo(target, chunk, notice=notice, action=action, encrypted=bool(fk))

    def send_ctcp(self, target: str, command: str, arg: str = "") -> None:
        self.send("PRIVMSG", target, ctcp.encode(command, arg))

    def open_query(self, nick: str, focus: bool = True) -> str:
        key = self.state.fold(nick)
        if key not in self.queries:
            self.queries[key] = nick
            self.emit(ev.BufferOpened(self.id, nick, key, BufferKind.QUERY, focus))
        elif focus:
            self.emit(ev.BufferOpened(self.id, self.queries[key], key, BufferKind.QUERY, True))
        return key

    def close_buffer(self, key: str) -> None:
        if key in self.queries:
            del self.queries[key]
        elif key in self.state.channels:
            ch = self.state.channels[key]
            if ch.joined and self.connected:
                self.send("PART", ch.name, self.prefs.part_message) if self.prefs.part_message \
                    else self.send("PART", ch.name)
            self.state.remove_channel(ch.name)
            self._rejoin.pop(key, None)
        self.emit(ev.BufferClosed(self.id, key))

    def join(self, channels: list[str], keys: list[str] | None = None, focus: bool = True) -> None:
        keys = keys or []
        for i, c in enumerate(channels):
            if focus:
                self._pending_focus.add(self.state.fold(c))
            if i < len(keys) and keys[i]:
                self._join_keys[self.state.fold(c)] = keys[i]
        self.send("JOIN", ",".join(channels), *( [",".join(keys)] if keys else []))

    def is_channel(self, name: str) -> bool:
        return self.state.isupport.is_channel(name)

    def buffer_key(self, name: str) -> str:
        return self.state.fold(name) if name else SERVER

    # ============================================================ main loop
    async def run(self) -> None:
        self.emit(ev.BufferOpened(self.id, "", SERVER, BufferKind.SERVER, False))
        while not self._stop:
            server = self._pick_server()
            try:
                await self._connect_once(server)
            except asyncio.CancelledError:
                raise
            except UntrustedCertificate as exc:
                from .certs import describe_cert
                self._error(_('{exc} — huella SHA-256: {fingerprint}. La conexión se ha detenido hasta que decidas si confías en este certificado.').format(exc=exc, fingerprint=exc.fingerprint))
                self.emit(ev.CertificateUntrusted(self.id, exc.host, exc.port, exc.fingerprint, exc.reason,
                                                  describe_cert(exc.der)))
                self._fatal = _("Certificado no verificado")
            except TLSVerificationError as exc:
                self._error(str(exc) + _(" — la conexión se ha rechazado por seguridad. "
                            "Si el servidor usa una CA propia, añádela en la configuración de la red."))
            except TransportError as exc:
                self._error(str(exc))
            except Exception as exc:  # never let the loop die silently
                log.exception("Error inesperado en la sesión %s", self.config.name)
                self._error(_('Error interno: {exc}').format(exc=exc))
            finally:
                await self._cleanup_connection()
            if self._stop:
                break
            if self._fatal:
                self._error(self._fatal + _(" — reconexión automática detenida."))
                break
            if self._sts_upgrade:
                continue  # reconnect immediately using TLS
            if not self.config.reconnect:
                break
            self._attempt += 1
            if self.config.reconnect_max_attempts and self._attempt > self.config.reconnect_max_attempts:
                self._error(_("Número máximo de reintentos alcanzado."))
                break
            delay = min(self.config.reconnect_max_delay,
                        self.config.reconnect_delay * (2 ** min(self._attempt - 1, 10)))
            delay = delay * (0.8 + random.random() * 0.4)
            self._set_state(ConnState.RECONNECTING, _('Reintentando en {x} s (intento {attempt})').format(x=int(delay), attempt=self._attempt))
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
        self._set_state(ConnState.DISCONNECTED, _("Desconectado"))

    def reconnect_now(self) -> None:
        self._wake.set()

    def _pick_server(self) -> ConnectParams:
        if self._sts_upgrade:
            host, port = self._sts_upgrade
            self._sts_upgrade = None
            entry_tls, entry_host, entry_port = True, host, port
        else:
            servers = self.config.servers
            s = servers[self._server_index % len(servers)]
            if self._attempt > 0 and len(servers) > 1:
                self._server_index += 1
                s = servers[self._server_index % len(servers)]
            entry_tls, entry_host, entry_port = s.tls, s.host, s.port
            pol = self.sts.get(s.host) if not s.tls else None
            if pol:
                entry_tls, entry_port = True, int(pol.get("port", 6697))
                self._info(SERVER, _('Política STS activa para {host}: usando TLS en el puerto {entry_port}').format(host=s.host, entry_port=entry_port))
        proxy = None
        if self.config.proxy_type in ("socks5", "http") and self.config.proxy_host:
            pw = self.secret_lookup(self.id, "proxy_password") if self.config.has_proxy_password else ""
            proxy = ProxyConfig(self.config.proxy_type, self.config.proxy_host, self.config.proxy_port,
                                self.config.proxy_username, pw or "")
        pinned = self.known_hosts.pinned(entry_host, entry_port) if self.known_hosts and entry_tls else None
        return ConnectParams(
            host=entry_host, port=entry_port, tls=entry_tls, timeout=float(self.config.connect_timeout),
            ip_preference=self.config.ip_preference, client_cert=self.config.client_cert,
            client_key=self.config.client_key, ca_file=self.config.ca_file, proxy=proxy,
            pinned_fingerprint=pinned, local_address="" if proxy else self.config.local_address)

    async def _connect_once(self, params: ConnectParams) -> None:
        self.behind_xbnc = self.config.kind == "xbnc"      # also found out from xBNC's own messages (below)
        self.xbnc_brand: tuple[str, str] | None = None     # (version, site) as xBNC announces itself
        self._set_state(ConnState.CONNECTING,
                        _('Conectando a {host}:{port}{x}…').format(host=params.host, port=params.port, x=' (TLS)' if params.tls else ''),
                        server=params.host)
        # once per network while xIRC runs (reconnections do not repeat it); the status bar keeps "⚠ sin cifrar"
        if not params.tls and not getattr(self, "_warned_plain", False):
            self._warned_plain = True
            host = params.host.lower().rstrip(".")
            preset = next((n for n in NETWORK_PRESETS if not n.tls
                           and (host == n.host or host.endswith("." + n.host.split(".", 1)[-1]))), None)
            if preset:
                self._info(SERVER, _("Aviso: conexión sin cifrar ({network} no ofrece TLS).").format(
                    network=preset.name), kind="error")
            else:
                self._info(SERVER, _("Aviso: conexión sin cifrar. Se recomienda TLS (puerto 6697)."), kind="error")
        conn = Connection(params)
        await conn.open()
        self.conn = conn
        self._bucket = TokenBucket(self.prefs.flood_burst, self.prefs.flood_rate)
        self._out = asyncio.Queue()
        self.state.reset()
        self.state.nick = self.identity()[0]
        self.caps_available.clear()
        self.caps_enabled.clear()
        self.registered = False
        self._sasl_state = None
        self._sasl_failed = False
        self._batches.clear()
        tls_info = conn.tls_info()
        self._info(SERVER, _('Conectado a {peer}:{port}').format(peer=conn.peer, port=params.port) + (f" — {tls_info}" if tls_info else "")
                   + (_(' (a través de proxy {via_proxy})').format(via_proxy=conn.via_proxy) if conn.via_proxy else ""))
        if conn.fingerprint and conn.pinned:
            # a certificate you trusted yourself (self-signed): worth seeing; a CA-verified one is in the TLS label
            self._info(SERVER, _('Huella SHA-256 del certificado: {fingerprint}').format(fingerprint=conn.fingerprint)
                       + _(" (certificado de confianza fijado por ti)"))
        self.cert_fingerprint = conn.fingerprint or ""
        self._set_state(ConnState.REGISTERING, _("Registrando…"), server=params.host, secure=conn.secure)
        self._last_rx = time.monotonic()
        self._register()
        writer = asyncio.create_task(self._writer_loop())
        pinger = asyncio.create_task(self._ping_loop())
        try:
            await self._reader_loop(conn)
        finally:
            # If the event loop is already closed (the program is ending and this coroutine is being
            # discarded), there is nothing left to cancel: touching the loop would only raise.
            if not writer.get_loop().is_closed():
                for t in (writer, pinger):
                    t.cancel()
                await asyncio.gather(writer, pinger, return_exceptions=True)

    async def _cleanup_connection(self) -> None:
        was_connected = self.registered
        if self._join_wait_task:
            self._join_wait_task.cancel()
            self._join_wait_task = None
        self._wait_host = self._wait_login = False
        if self.conn:
            await self.conn.close()
        self.conn = None
        # remember channels so we rejoin after reconnecting
        for key, ch in self.state.channels.items():
            if ch.joined:
                self._rejoin[key] = ch.key
        self._rejoin_names.update({k: ch.name for k, ch in self.state.channels.items()})
        for key in list(self.state.channels):
            self.emit(ev.UserListChanged(self.id, key, ()))
        if was_connected:
            for key in list(self.state.channels) + list(self.queries):
                self._info(key, _("Desconectado del servidor"), kind="error")
        self.registered = False
        self.state.reset()

    async def _reader_loop(self, conn: Connection) -> None:
        reader = LineReader()
        while True:
            try:
                data = await conn.read()
            except (ConnectionError, OSError) as exc:
                raise TransportError(_('Conexión perdida: {exc}').format(exc=exc)) from exc
            if not data:
                if self._stop:
                    return
                raise TransportError(_("El servidor cerró la conexión"))
            self._last_rx = time.monotonic()
            for raw in reader.feed(data):
                line = decode_line(raw, self.config.fallback_encoding)
                try:
                    msg = Message.parse(line)
                except ProtocolError as exc:
                    log.debug("Línea malformada ignorada (%s): %r", exc, line[:200])
                    continue
                try:
                    self._dispatch(msg)
                except Exception:
                    log.exception("Error procesando: %s", redact(line)[:300])
            if self._sts_upgrade:
                return

    async def _writer_loop(self) -> None:
        while True:
            line = await self._out.get()
            delay = self._bucket.delay()
            if delay > 0:
                await asyncio.sleep(delay)
            self._write_now(line)
            await self.conn.drain() if self.conn else None

    def _write_now(self, line: str) -> None:
        if not self.conn:
            raise TransportError(_("No conectado"))
        log.debug(">> %s", redact(line))
        self.conn.write_line(line)

    async def _ping_loop(self) -> None:
        interval = max(15, self.config.ping_interval)
        timeout = max(10, self.config.ping_timeout)
        while True:
            await asyncio.sleep(5)
            idle = time.monotonic() - self._last_rx
            if self._lag_sent is not None and time.monotonic() - self._lag_sent > timeout:
                self._lag_sent = None
                if self.conn:
                    self._error(_('Sin respuesta del servidor en {timeout} s (ping timeout)').format(timeout=timeout))
                    await self.conn.close()
                return
            if self.registered and self._lag_sent is None and idle >= interval:
                self._lag_sent = time.monotonic()
                try:
                    self._write_now(f"PING :xirc-lag-{int(self._lag_sent * 1000)}")
                except TransportError:
                    return

    # ======================================================== registration
    def identity(self) -> tuple[str, list[str], str, str]:
        cfg = self.config
        if cfg.identity_id:
            for ident in self.identities:
                if ident.id == cfg.identity_id:
                    return ident.nick, list(ident.alt_nicks), ident.username, ident.realname
        return cfg.nick, list(cfg.alt_nicks), cfg.username, cfg.realname

    @property
    def wants_bouncer_networks(self) -> bool:
        """True for an xBNC "all networks" control connection or one of its per-network children."""
        return self.config.kind == "xbnc" and bool(self.bind_netid or
                                                   (self.config.bnc_all_networks and not self.config.bnc_network))

    def bnc_login(self) -> str:
        """xBNC login, as the panel shows it: user/network@device (network left out for BIND children)."""
        return bnc_login(self.config, bound=bool(self.bind_netid))

    def _bnc_password(self) -> str | None:
        """xBNC server password: user/network@device:password (same format as the panel and mIRC)."""
        pw = self.secret_lookup(self.secret_owner, "server_password")
        if not pw:
            return None
        return f"{self.bnc_login()}:{pw}"

    def _loc_password(self) -> str | None:
        """Undernet Login on Connect, sent as the server password: "<flags> <account> <password>"."""
        cfg = self.config
        pw = self.secret_lookup(self.id, "auth_password") if cfg.has_auth_password else None
        if not pw or not cfg.auth_username:
            return None
        flags = cfg.loc_flags.strip()
        return f"{flags} {cfg.auth_username} {pw}" if flags else f"{cfg.auth_username} {pw}"

    def _register(self) -> None:
        self._cap_negotiating = True
        self._cap_answered = False       # servers without IRCv3 (ircu: Undernet…) never answer CAP LS
        self._intro = f"{self.id}:{datetime.now(timezone.utc).timestamp()}"   # the introduction block
        self._cap_pending = 0
        self._cap_ls_buffer = {}
        self._write_now("CAP LS 302")
        if self.config.kind == "xbnc":
            server_pw = self._bnc_password()
            if server_pw is None:
                self._fatal = _("No hay contraseña de xBNC guardada para esta cuenta")
            else:
                self._info(SERVER, _('Iniciando sesión en xBNC como {x}').format(x=self.bnc_login()))
        elif self.config.auth_method == "undernet_loc":
            server_pw = self._loc_password()
            if server_pw is None:
                self._error(_("Login on Connect: falta la cuenta o la contraseña; se conecta sin iniciar sesión"))
            else:
                self._info(SERVER, _('Login on Connect con la cuenta {auth_username} (modos {x})').format(auth_username=self.config.auth_username, x=self.config.loc_flags or _('ninguno')))
        else:
            server_pw = self.secret_lookup(self.id, "server_password") if self.config.has_server_password else None
        if server_pw:
            self._write_now(Message("PASS", [server_pw]).serialize())
        nick, alts, username, realname = self.identity()
        cands = [nick] + [n for n in alts if n]
        self._nick_candidates = cands[1:]
        self.state.nick = cands[0]
        self._write_now(Message("NICK", [cands[0]]).serialize())
        self._write_now(Message("USER", [username, "0", "*", realname or nick]).serialize())

    def _next_nick(self) -> str:
        if self._nick_candidates:
            return self._nick_candidates.pop(0)
        base = self.identity()[0][: max(1, self.state.isupport.nicklen - 3)]
        return f"{base}{random.randint(100, 999)}"

    def _end_cap(self) -> None:
        if self._cap_negotiating:
            self._cap_negotiating = False
            try:
                if self.bind_netid and "soju.im/bouncer-networks" in self.caps_enabled:
                    self._write_now(Message("BOUNCER", ["BIND", self.bind_netid]).serialize())
                self._write_now("CAP END")
            except TransportError:
                pass

    def _on_registered(self) -> None:
        self.registered = True
        self.avatars: dict[str, str] = {}
        supported = "draft/metadata-2" in self.caps_enabled
        self.emit(ev.AvatarSupport(self.id, supported))
        if supported:
            self.send("METADATA", "*", "SUB", AVATAR_KEY)
            self.publish_avatar()
        if self._cap_negotiating and not getattr(self, "_cap_answered", True):
            # the server registered us without ever answering CAP LS: it has no IRCv3, and a CAP END
            # now would only earn "421 CAP Unknown command"
            self._cap_negotiating = False
            self._info(SERVER, _("El servidor no admite IRCv3 (CAP): se usa IRC clásico"), kind="motd")
        self._end_cap()
        self._attempt = 0
        self._set_state(ConnState.CONNECTED, _('Conectado a {x}').format(x=self.server_name or self.config.name),
                        server=self.server_name, secure=bool(self.conn and self.conn.secure))
        self._network_info()

    def _after_motd(self) -> None:
        if getattr(self, "_post_connect_done", False):
            return
        self._post_connect_done = True
        cfg = self.config
        if self.is_bouncer_control:
            self.send("BOUNCER", "LISTNETWORKS")
            self._info(SERVER, _("Cuenta xBNC conectada: obteniendo la lista de redes…"))
            return
        self._request_history_targets()
        if cfg.user_modes:
            self.send("MODE", self.state.nick, cfg.user_modes, priority=True)
        login_target = self._send_login()
        if self.command_runner:
            for line in cfg.perform:
                try:
                    self.command_runner(self, SERVER, line)
                except Exception as exc:
                    self._error(_('Error en comando de inicio «{line}»: {exc}').format(line=line, exc=exc))
        # Hold the automatic joins until the login (or the hidden host) is confirmed, so the real
        # address is not shown in channels and channels that need an account let us in.
        logs_in = (login_target is not None or bool(self.state.account)
                   or (cfg.auth_method in ("undernet_loc", "sasl_plain", "sasl_external") and cfg.has_auth_password))
        self._wait_host = cfg.wait_for_login and logs_in and "x" in _added_modes(cfg.user_modes) \
            and "x" not in self.state.user_modes and cfg.kind != "xbnc"
        self._wait_login = cfg.wait_for_login and login_target is not None and not self.state.account
        self._login_target = login_target
        if (self._wait_host or self._wait_login) and cfg.login_wait_timeout > 0:
            what = _("la IP oculta (+x)") if self._wait_host else _("el inicio de sesión")
            self._info(SERVER, _('Esperando {what} antes de entrar en los canales (máx. {login_wait_timeout} s)').format(what=what, login_wait_timeout=cfg.login_wait_timeout))
            self._join_wait_task = asyncio.get_running_loop().create_task(self._join_timeout(cfg.login_wait_timeout))
            return
        self._autojoin()

    def _send_login(self) -> str | None:
        """Log in with NickServ or another services bot. Returns the nick whose reply confirms it."""
        cfg = self.config
        if cfg.auth_method not in ("nickserv", "service") or not cfg.has_auth_password:
            return None
        pw = self.secret_lookup(self.id, "auth_password")
        if not pw:
            self._error(_("No hay contraseña de inicio de sesión guardada para esta red"))
            return None
        if cfg.auth_method == "nickserv":
            args = f"{cfg.auth_username} {pw}" if cfg.auth_username else pw
            self.send("PRIVMSG", "NickServ", f"IDENTIFY {args}", priority=True)
            self._info(SERVER, _("Identificación enviada a NickServ"))
            return "nickserv"
        text = cfg.auth_command.replace("{account}", cfg.auth_username).replace("{password}", pw)
        self.send("PRIVMSG", cfg.auth_service, text, priority=True)
        self._info(SERVER, _('Inicio de sesión enviado a {auth_service} con la cuenta {auth_username}').format(auth_service=cfg.auth_service, auth_username=cfg.auth_username))
        return cfg.auth_service.split("@", 1)[0].lower()

    async def _join_timeout(self, seconds: int) -> None:
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            return
        if self._wait_host or self._wait_login:
            what = _("la IP oculta") if self._wait_host else _("la confirmación del inicio de sesión")
            self._error(_('No llegó {what} en {seconds} s; se entra en los canales igualmente').format(what=what, seconds=seconds))
            self._wait_host = self._wait_login = False
            self._join_wait_task = None
            self._autojoin()

    def _login_progress(self, *, host_hidden: bool = False, logged_in: bool = False) -> None:
        if host_hidden:
            self._wait_host = False
        if logged_in:
            self._wait_login = False
        if self._join_wait_task and not (self._wait_host or self._wait_login):
            self._join_wait_task.cancel()
            self._join_wait_task = None
            self._autojoin()

    def _close_intro(self, intro: str) -> None:
        if getattr(self, "_intro", None) == intro:
            self._info(SERVER, self.server_name, kind="motd_end")
            self._intro = None

    def _autojoin(self) -> None:
        cfg = self.config
        if getattr(self, "_intro", None):
            # servers send a few more notices right after the MOTD (Undernet: "on 1 ca 1(4)…"): they still
            # belong to the introduction
            intro = self._intro
            asyncio.get_running_loop().call_later(INTRO_TAIL, self._close_intro, intro)
        # autojoin + rejoin after reconnect
        chans: dict[str, tuple[str, str | None]] = {}
        for entry in cfg.autojoin:
            parts = entry.split()
            if parts:
                chans[self.state.fold(parts[0])] = (parts[0], parts[1] if len(parts) > 1 else None)
        for key, k in self._rejoin.items():
            nm = self._rejoin_names.get(key, key)
            if key not in chans:
                chans[key] = (nm, k)
        self._join_many(list(chans.values()))
        self._monitor_on_connect()

    def _monitor_on_connect(self) -> None:
        cfg = self.config
        if self.state.isupport.monitor is not None:
            if cfg.monitor:
                self.monitor_add(cfg.monitor)
        else:
            self._start_ison()

    def _join_many(self, chans: list[tuple[str, str | None]]) -> None:
        keyed = [(c, k) for c, k in chans if k]
        plain = [c for c, k in chans if not k]
        batch: list[tuple[str, str | None]] = []
        def flush() -> None:
            if batch:
                names = ",".join(c for c, _ in batch)
                keys = ",".join(k for _, k in batch if k)
                self.send("JOIN", names, *([keys] if keys else []))
                batch.clear()
        for c, k in keyed + [(c, None) for c in plain]:
            if k:
                self._join_keys[self.state.fold(c)] = k
            batch.append((c, k))
            if len(",".join(x for x, _ in batch)) > 300:
                flush()
        flush()

    # ISON polling: fallback for servers without MONITOR
    def _start_ison(self) -> None:
        if getattr(self, "_ison_task", None) and not self._ison_task.done():
            return
        self._ison_online: set[str] = set()
        self._ison_task = asyncio.get_running_loop().create_task(self._ison_loop())

    async def _ison_loop(self) -> None:
        try:
            while self.registered:
                self._send_ison()
                await asyncio.sleep(60)
        except (TransportError, asyncio.CancelledError):
            pass

    def _send_ison(self) -> None:
        nicks = [n for n in self.config.monitor if n]
        self._ison_pending = set(self.state.fold(n) for n in nicks)
        chunk: list[str] = []
        for n in nicks:
            chunk.append(n)
            if len(" ".join(chunk)) > 400:
                self.send("ISON", " ".join(chunk))
                chunk = []
        if chunk:
            self.send("ISON", " ".join(chunk))

    def _on_ison_reply(self, online_text: str) -> None:
        watched = {self.state.fold(n): n for n in self.config.monitor}
        now_online = {self.state.fold(n) for n in online_text.split()} & set(watched)
        prev = getattr(self, "_ison_online", set())
        for key in now_online - prev:
            self.emit(ev.MonitorStatus(self.id, watched[key], True))
            self._info(SERVER, _('{x} se ha conectado').format(x=watched[key]), kind="info")
        for key in (prev - now_online) & set(watched):
            self.emit(ev.MonitorStatus(self.id, watched[key], False))
            self._info(SERVER, _('{x} se ha desconectado').format(x=watched[key]), kind="info")
        if not prev and not now_online:
            for key, n in watched.items():
                self.emit(ev.MonitorStatus(self.id, n, False))
        self._ison_online = now_online

    @property
    def is_bouncer_control(self) -> bool:
        return (self.config.kind == "xbnc" and self.config.bnc_all_networks and not self.config.bnc_network
                and not self.bind_netid and "soju.im/bouncer-networks" in self.caps_enabled)

    @property
    def has_chathistory(self) -> bool:
        return bool({"draft/chathistory", "chathistory"} & self.caps_enabled) and "batch" in self.caps_enabled \
            and "server-time" in self.caps_enabled

    def _request_history_targets(self) -> None:
        """Ask which conversations have messages we have not seen (private messages while away)."""
        if not self.has_chathistory or not self.config.request_history:
            return
        since = self.last_seen_lookup() if self.last_seen_lookup else None
        if since is None:
            since = datetime.now(timezone.utc) - timedelta(days=1)
        now = datetime.now(timezone.utc)
        self.send("CHATHISTORY", "TARGETS", f"timestamp={_ts(since)}", f"timestamp={_ts(now)}", "50")

    def request_history(self, target: str) -> None:
        if not self.has_chathistory:
            return
        limit = self.state.isupport.tokens.get("CHATHISTORY", "100")
        try:
            n = min(500, int(limit) or 100)
        except ValueError:
            n = 100
        last = self.history_lookup(target) if self.history_lookup else None
        if last is not None:
            self.send("CHATHISTORY", "AFTER", target, f"timestamp={_ts(last)}", str(n))
        else:
            self.send("CHATHISTORY", "LATEST", target, "*", str(min(n, 100)))

    def mark_read(self, target: str, when: datetime) -> None:
        if "draft/read-marker" in self.caps_enabled and self.connected and target:
            self.send("MARKREAD", target, f"timestamp={_ts(when)}")

    def send_typing(self, target: str, state: str) -> None:
        if "message-tags" not in self.caps_enabled or not self.connected or not target:
            return
        now = time.monotonic()
        if state == "active" and now - self._typing_sent.get(target, 0) < 3:
            return
        self._typing_sent[target] = now if state == "active" else 0
        try:
            self.send("TAGMSG", target, tags={"+typing": state})
        except ProtocolError:
            pass

    def send_reaction(self, target: str, msgid: str, reaction: str) -> None:
        if "message-tags" not in self.caps_enabled:
            raise TransportError(_("El servidor no admite etiquetas de mensaje (reacciones)"))
        self.send("TAGMSG", target, tags={"+draft/react": reaction, "+draft/reply": msgid})
        self.emit(ev.Reaction(self.id, self.buffer_key(target), self.state.nick, reaction, msgid))

    def bouncer(self, *args: str) -> None:
        self.send("BOUNCER", *args)

    def monitor_add(self, nicks: list[str]) -> None:
        if self.state.isupport.monitor is None:
            if self.registered:
                self._start_ison()
                self._send_ison()
            return
        chunk: list[str] = []
        for n in nicks:
            chunk.append(n)
            if len(",".join(chunk)) > 400:
                self.send("MONITOR", "+", ",".join(chunk))
                chunk = []
        if chunk:
            self.send("MONITOR", "+", ",".join(chunk))

    # ============================================================ dispatch
    def _dispatch(self, msg: Message) -> None:
        if msg.prefix and msg.prefix.nick == "*status" and msg.prefix.user == "xbnc":
            self.behind_xbnc = True          # xBNC speaks as *status!xbnc@…, whatever kind of entry this is
            if msg.command == "NOTICE":
                brand = XBNC_BRAND.search(msg.param(-1))
                if brand:                    # "xBNC v1.1.12 - https://xbnc.org", sent when attaching
                    self.xbnc_brand = (brand.group(1), brand.group(2))
        log.debug("<< %s %s", msg.command, " ".join(msg.params)[:200] if msg.command not in ("AUTHENTICATE",) else "<oculto>")
        # batches
        batch_ref = msg.tags.get("batch")
        if batch_ref and batch_ref in self._batches and msg.command != "BATCH":
            b = self._batches[batch_ref]
            if b["type"] in ("chathistory", "draft/chathistory", "draft/chathistory-targets",
                             "chathistory-targets", "soju.im/bouncer-networks"):
                b["messages"].append(msg)
                return
        for hook in list(self.raw_hooks):
            try:
                hook(self, msg)
            except Exception:
                log.exception("Error en un gancho de plugin")
        label = msg.tags.get("label")
        prev_reply = self._reply_key
        if label and label in self._labels:
            self._reply_key = self._labels.get(label)
        elif batch_ref and batch_ref in self._batches and self._batches[batch_ref].get("reply"):
            self._reply_key = self._batches[batch_ref]["reply"]
        try:
            handler = getattr(self, f"_on_{msg.command.lower()}", None)
            if handler:
                handler(msg)
            elif msg.command.isdigit():
                self._on_numeric(msg)
            else:
                log.debug("Comando no gestionado: %s", msg.command)
        finally:
            self._reply_key = prev_reply

    # ----------------------------------------------------------- metadata (profile pictures)
    def publish_avatar(self) -> None:
        """Tell the network your profile picture (Preferences → Chat), or remove it when there is none."""
        if not self.registered or "draft/metadata-2" not in self.caps_enabled:
            return
        url = self.prefs.avatar_url.strip()
        if url:
            self.send("METADATA", "*", "SET", AVATAR_KEY, url)
        elif getattr(self, "_avatar_published", False):
            self.send("METADATA", "*", "SET", AVATAR_KEY)       # no value: removes it
        self._avatar_published = bool(url)

    def _set_avatar(self, target: str, url: str) -> None:
        if self.is_channel(target) or target == "*":
            return
        key = self.state.fold(target)
        if url and not url.lower().startswith("https://"):
            url = ""                     # only https pictures are ever downloaded
        if (self.avatars.get(key) or "") == url:
            return
        if url:
            self.avatars[key] = url
        else:
            self.avatars.pop(key, None)
        self.emit(ev.AvatarChanged(self.id, target, url))

    def _on_metadata(self, msg: Message) -> None:
        # METADATA <target> <key> <visibility> :<value>
        if len(msg.params) >= 3 and msg.param(1).lower() == AVATAR_KEY:
            self._set_avatar(msg.param(0), msg.param(3) if len(msg.params) >= 4 else "")

    # ----------------------------------------------------------- basics
    def _on_ping(self, msg: Message) -> None:
        self._write_now(Message("PONG", msg.params[:1] or [""]).serialize())

    def _on_pong(self, msg: Message) -> None:
        token = msg.params[-1] if msg.params else ""
        if token.startswith("xirc-lag-") and self._lag_sent is not None:
            self.lag_ms = int((time.monotonic() - self._lag_sent) * 1000)
            self._lag_sent = None
            self._network_info()

    def _on_error(self, msg: Message) -> None:
        text = msg.param(0)
        self._info(SERVER, _('Error del servidor: {text}').format(text=text), kind="error")
        low = text.lower()
        if any(w in low for w in ("k-lined", "g-lined", "banned", "z-lined")):
            self._fatal = _("Has sido bloqueado (ban) en este servidor")
        elif self.config.kind == "xbnc" and not self.registered and not self._fatal:
            # Before registration xBNC only closes the link for problems in the login (wrong password,
            # unknown network, blocked account…). Retrying would not help and failed logins block the IP.
            self._fatal = _("xBNC ha rechazado el inicio de sesión. Revisa el usuario, la red y la contraseña " \
                          "(el formato es usuario/red@dispositivo:contraseña)")

    def _on_cap(self, msg: Message) -> None:
        self._cap_answered = True
        sub = msg.param(1).upper()
        if sub == "LS":
            more = len(msg.params) >= 4 and msg.params[2] == "*"
            caps = msg.params[-1]
            for tok in caps.split():
                k, _, v = tok.partition("=")
                self._cap_ls_buffer[k] = v
            if more:
                return
            self.caps_available.update(self._cap_ls_buffer)
            self._cap_ls_buffer = {}
            if self._handle_sts():
                return
            self._request_caps(set(self.caps_available))
        elif sub == "ACK":
            for c in msg.params[-1].split():
                if c.startswith("-"):
                    self.caps_enabled.discard(c[1:])
                else:
                    self.caps_enabled.add(c)
            self.emit(ev.CapabilitiesChanged(self.id, tuple(sorted(self.caps_enabled))))
            self._cap_pending = max(0, self._cap_pending - 1)
            if self._cap_pending == 0:
                self._maybe_start_sasl()
        elif sub == "NAK":
            log.info("CAP NAK: %s", msg.params[-1])
            self._cap_pending = max(0, self._cap_pending - 1)
            if self._cap_pending == 0:
                self._maybe_start_sasl()
        elif sub == "NEW":
            new = {}
            for tok in msg.params[-1].split():
                k, _, v = tok.partition("=")
                new[k] = v
            self.caps_available.update(new)
            self._request_caps(set(new))
        elif sub == "DEL":
            for c in msg.params[-1].split():
                self.caps_available.pop(c, None)
                self.caps_enabled.discard(c)
            self.emit(ev.CapabilitiesChanged(self.id, tuple(sorted(self.caps_enabled))))

    def _handle_sts(self) -> bool:
        """Process an advertised STS policy. Returns True if we must reconnect via TLS."""
        if "sts" not in self.caps_available or not self.conn:
            return False
        pol = parse_sts_value(self.caps_available["sts"])
        host = self.conn.params.host
        if self.conn.secure:
            try:
                duration = int(pol.get("duration", "0"))
            except ValueError:
                return False
            self.sts.update(host, self.conn.params.port, duration)
            return False
        port = pol.get("port")
        if port and port.isdigit():
            self._info(SERVER, _('El servidor exige TLS (STS). Reconectando de forma segura al puerto {port}…').format(port=port))
            self._sts_upgrade = (host, int(port))
            return True
        return False

    def _request_caps(self, offered: set[str]) -> None:
        want = sorted(c for c in offered & WANTED_CAPS if c not in self.caps_enabled)
        if "sasl" in want and not self._wants_sasl():
            want.remove("sasl")
        if not self.wants_bouncer_networks:
            # With soju.im/bouncer-networks and no network in the login, a bouncer opens a "control"
            # connection instead of a network: only ask for it when that is what the user chose.
            want = [c for c in want if not c.startswith("soju.im/bouncer-networks")]
        if not want:
            if self._cap_negotiating:
                self._maybe_start_sasl()
            return
        line: list[str] = []
        for c in want:
            line.append(c)
            if len(" ".join(line)) > 400:
                self._cap_pending += 1
                self._write_now(Message("CAP", ["REQ", " ".join(line)]).serialize())
                line = []
        if line:
            self._cap_pending += 1
            self._write_now(Message("CAP", ["REQ", " ".join(line)]).serialize())

    def _wants_sasl(self) -> bool:
        return self.config.auth_method in ("sasl_plain", "sasl_external")

    def _maybe_start_sasl(self) -> None:
        if not self._cap_negotiating:
            return
        if self._sasl_state is not None:
            return
        if self._wants_sasl() and "sasl" in self.caps_enabled:
            mech = "PLAIN" if self.config.auth_method == "sasl_plain" else "EXTERNAL"
            mechs = self.caps_available.get("sasl", "")
            if mechs and mech not in mechs.upper().split(","):
                self._sasl_fail(_('El servidor no admite SASL {mech} (admite: {mechs})').format(mech=mech, mechs=mechs))
                return
            self._sasl_state = mech
            self._write_now(f"AUTHENTICATE {mech}")
            return
        if self._wants_sasl() and "sasl" not in self.caps_available:
            self._sasl_fail(_("El servidor no ofrece SASL"))
            return
        # wait until every pending REQ is answered: simple approach, end now
        self._end_cap()

    def _on_authenticate(self, msg: Message) -> None:
        if msg.param(0) != "+" or not self._sasl_state:
            return
        if self._sasl_state == "PLAIN":
            pw = self.secret_lookup(self.id, "auth_password") if self.config.has_auth_password else None
            if not pw:
                self._write_now("AUTHENTICATE *")
                self._sasl_fail(_("No hay contraseña SASL guardada para esta red"))
                return
            user = self.config.auth_username or self.config.nick
            payload = base64.b64encode(f"{user}\0{user}\0{pw}".encode("utf-8")).decode("ascii")
        else:
            payload = ""
        self._send_authenticate(payload)

    def _send_authenticate(self, payload: str) -> None:
        if not payload:
            self._write_now("AUTHENTICATE +")
            return
        chunks = [payload[i:i + 400] for i in range(0, len(payload), 400)]
        for c in chunks:
            self._write_now(f"AUTHENTICATE {c}")
        if len(chunks[-1]) == 400:
            self._write_now("AUTHENTICATE +")

    def _sasl_fail(self, reason: str) -> None:
        self._sasl_failed = True
        self._sasl_state = "failed"
        self._error(_('Autenticación SASL fallida: {reason}').format(reason=reason))
        if self.config.sasl_required:
            self._fatal = _("Autenticación SASL obligatoria fallida")
            if self.conn:
                try:
                    self._write_now("QUIT :SASL failed")
                except TransportError:
                    pass
                asyncio.get_running_loop().create_task(self.conn.close())
            return
        self._end_cap()

    # ------------------------------------------------------------- numerics
    def _on_numeric(self, msg: Message) -> None:
        code = msg.command
        p = msg.params
        text = " ".join(p[1:]) if len(p) > 1 else ""
        if code == "001":
            if p:
                self.state.nick = p[0]
            self.server_name = msg.source or ""
            self._post_connect_done = False
            self._on_registered()
            self._info(SERVER, msg.param(-1) if p else "")
        elif code in ("002", "003", "004"):
            self._info(SERVER, " ".join(p[1:]), kind="motd")
        elif code == "005":
            self.state.isupport.update(p[1:-1] if len(p) > 2 else [])
            self.filehost = self.state.isupport.tokens.get("SOJU.IM/FILEHOST", self.filehost)
            self._network_info()
        elif code in ("375", "372"):
            if code == "375" and not getattr(self, "_intro", None):
                self._late_block = f"{self.id}:{datetime.now(timezone.utc).timestamp()}"   # /motd later on
            self._info(SERVER, msg.param(-1), kind="motd")
        elif code in ("376", "422"):
            if code == "422":
                self._info(SERVER, msg.param(-1), kind="motd")
            if getattr(self, "_late_block", None):
                self._info(SERVER, self.server_name, kind="motd_end")
                self._late_block = None
            self._after_motd()
        elif code in ("252", "253", "254"):            # <count> :operator(s) online
            self._info(SERVER, " ".join(p[1:]), kind="motd")
        elif code in ("250", "251", "255", "265", "266"):  # [<u> <m>] :Current local users u, max m
            self._info(SERVER, msg.param(-1), kind="motd")
        elif code in ("432", "433", "436", "437") and not self.registered:
            new = self._next_nick()
            self._info(SERVER, _('El nick {x} no está disponible; probando {new}').format(x=msg.param(1), new=new))
            self.state.nick = new
            self._write_now(Message("NICK", [new]).serialize())
        elif code in ("900",):
            self.state.account = msg.param(2) or None
            self._info(SERVER, msg.param(-1))
            self._login_progress(logged_in=True)
        elif code in ("464", "465") and not self.registered:
            self._info(SERVER, msg.param(-1), kind="error")
            self._fatal = (_("Contraseña del servidor incorrecta") if code == "464" else
                           _("El servidor no te deja conectar (ban)")) + \
                _(" — no se reintenta para no bloquear tu IP por intentos fallidos")
        elif code == "903":
            self._info(SERVER, _("Autenticación SASL correcta"))
            self._sasl_state = "done"
            self._end_cap()
        elif code in ("902", "904", "905", "906"):
            if self._sasl_state not in (None, "done", "failed"):
                self._sasl_fail(msg.param(-1))
            else:
                self._info(SERVER, msg.param(-1), kind="error")
        elif code == "901":
            self.state.account = None
            self._info(SERVER, msg.param(-1))
        elif code == "907":
            self._info(SERVER, msg.param(-1))
            if self._sasl_state not in (None, "done", "failed"):
                self._sasl_state = "done"              # already logged in: nothing left to do
                self._end_cap()
        elif code == "908":
            self._info(SERVER, _("Mecanismos SASL disponibles: {mechs}").format(mechs=msg.param(1)))
        elif code == "221":
            self.state.user_modes = set(msg.param(1).lstrip("+"))
            self._network_info()
        elif code == "301":
            self._whois_line(msg.param(1), _('está ausente: {x}').format(x=msg.param(-1)), away_reply=True)
        elif code in ("311", "314"):
            nick, user, host, real = msg.param(1), msg.param(2), msg.param(3), msg.param(-1)
            if code == "311":
                u = self.state.users.get(self.state.fold(nick))
                if u:
                    u.user, u.host, u.realname = user, host, real
            self._whois_line(nick, f"{'era ' if code == '314' else ''}{nick}!{user}@{host} ({real})")
        elif code == "312":
            self._whois_line(msg.param(1), _('servidor: {x} ({x2})').format(x=msg.param(2), x2=msg.param(-1)))
        elif code == "313":
            self._whois_line(msg.param(1), msg.param(-1))
        elif code == "317":
            try:
                idle = int(msg.param(2))
                signon = datetime.fromtimestamp(int(msg.param(3)))
                self._whois_line(msg.param(1), _('inactivo {x}h {x2}m {x3}s, conectado desde {signon:%Y-%m-%d %H:%M}').format(x=idle // 3600, x2=idle % 3600 // 60, x3=idle % 60, signon=signon))
            except ValueError:
                self._whois_line(msg.param(1), " ".join(p[2:]))
        elif code == "319":
            self._whois_line(msg.param(1), _('canales: {x}').format(x=msg.param(-1)))
        elif code == "330":
            self._whois_line(msg.param(1), _('identificado como {x}').format(x=msg.param(2)))
        elif code in ("671", "276", "320", "307", "378", "379", "338"):
            self._whois_line(msg.param(1), " ".join(p[2:]))
        elif code in ("318", "369"):
            nick = msg.param(1)
            lines = self._whois.pop(self.state.fold(nick), [])
            self.emit(ev.WhoisResult(self.id, nick, tuple(lines)))
            self._info(self._reply(), _('Fin de {x} de {nick}').format(x='WHOIS' if code == '318' else 'WHOWAS', nick=nick), kind="whois")
        elif code == "406":
            self._info(self._reply(), _('No hay información histórica de {x}').format(x=msg.param(1)), kind="error")
        elif code == "332":
            self._topic(msg.param(1), msg.param(-1), None, None, announce=False)
        elif code == "333":
            ch = self.state.channel(msg.param(1))
            if ch:
                ch.topic_setter = msg.param(2)
                try:
                    ch.topic_time = datetime.fromtimestamp(int(msg.param(3)), tz=timezone.utc)
                except ValueError:
                    pass
                self.emit(ev.TopicChanged(self.id, self.state.fold(ch.name), ch.topic, ch.topic_setter, ch.topic_time))
                self._info(self.state.fold(ch.name), _('Tema establecido por {nick}').format(nick=Prefix.parse(ch.topic_setter).nick)
                           + (f" el {ch.topic_time.astimezone():%Y-%m-%d %H:%M}" if ch.topic_time else ""), kind="topic")
        elif code == "331":
            self._topic(msg.param(1), "", None, None, announce=False)
        elif code == "353":
            self._names(msg.param(2), msg.param(-1))
        elif code == "366":
            ch = self.state.channel(msg.param(1))
            if ch:
                ch.names_in_progress = False
                self._mark_dirty(self.state.fold(ch.name))
            elif self._reply_key is not None or msg.param(1) not in self.state.channels:
                pass
        elif code == "324":
            ch = self.state.channel(msg.param(1))
            if ch:
                ch.modes = {}
                for adding, mode, arg in parse_modes(msg.param(2), p[3:], self.state.isupport):
                    if adding:
                        ch.modes[mode] = arg
                        if mode == "k" and arg and arg != "*":
                            ch.key = arg
                self.emit(ev.ChannelModesChanged(self.id, self.state.fold(ch.name), ch.mode_string()))
        elif code == "329":
            ch = self.state.channel(msg.param(1))
            try:
                created = datetime.fromtimestamp(int(msg.param(2)), tz=timezone.utc).astimezone()
            except (ValueError, OverflowError, OSError):
                created = None
            if created:
                target = self.state.fold(ch.name) if ch else self._reply()
                self._info(target, _('Canal {channel} creado el {date:%Y-%m-%d %H:%M}').format(
                    channel=msg.param(1), date=created), kind="topic")
        elif code == "352":
            # <me> <channel> <user> <host> <server> <nick> <flags> :<hops> <realname>
            nick = msg.param(5)
            u = self.state.get_user(nick, create=False)
            if u:
                u.user, u.host = msg.param(2), msg.param(3)
                u.away = msg.param(6).startswith("G")
                u.realname = msg.param(-1).split(" ", 1)[-1]
                for ck in self.state.common_channels(nick):
                    self._mark_dirty(ck)
            if self.state.fold(msg.param(1)) in self._who_requested:
                self._info(self._reply(), " ".join(p[1:]), kind="whois")
        elif code == "315":
            key = self.state.fold(msg.param(1))
            if key in self._who_requested:
                self._who_requested.discard(key)
                self._info(self._reply(), _('Fin de WHO {x}').format(x=msg.param(1)), kind="whois")
        elif code == "321":
            self._list_buffer = []
        elif code == "322":
            try:
                n = int(msg.param(2))
            except ValueError:
                n = 0
            self._list_buffer.append(ev.ChannelListEntry(msg.param(1), n, msg.param(-1) if len(p) > 3 else ""))
            if len(self._list_buffer) >= 250:
                self.emit(ev.ChannelListBatch(self.id, tuple(self._list_buffer)))
                self._list_buffer = []
        elif code == "323":
            self.emit(ev.ChannelListBatch(self.id, tuple(self._list_buffer), finished=True))
            self._list_buffer = []
        elif code in ("730", "731"):
            for target in msg.param(-1).split(","):
                nick = target.split("!", 1)[0]
                online = code == "730"
                self.emit(ev.MonitorStatus(self.id, nick, online))
                self._info(SERVER, f"{nick} {_('se ha conectado') if online else _('se ha desconectado')}", kind="info")
        elif code == "303":
            self._on_ison_reply(msg.param(-1))
        elif code == "732":
            self._info(self._reply(), _('Lista MONITOR: {x}').format(x=msg.param(-1)), kind="info")
        elif code == "734":
            self._info(self._reply(), _('Lista MONITOR llena (máximo {x})').format(x=msg.param(1)), kind="error")
        elif code == "305":
            self.state.away = False
            self._info(self._reply(), msg.param(-1))
            self._network_info()
        elif code == "306":
            self.state.away = True
            self._info(self._reply(), msg.param(-1))
            self._network_info()
        elif code == "396":
            u = self.state.get_user(self.state.nick)
            if u:
                u.host = msg.param(1)
            self.state.user_modes.add("x")
            self._info(SERVER, " ".join(p[1:]))
            self._login_progress(host_hidden=True)
        elif code == "341":
            self._info(self._reply(), _('Has invitado a {x} a {x2}').format(x=msg.param(1), x2=msg.param(2)))
        elif code in ("367", "348", "346", "728"):
            mode = {"367": "b", "348": "e", "346": "I", "728": "q"}[code]
            args = p[2:]
            if code == "728" and args:
                args = args[1:]  # 728 <me> <chan> q <mask> ...
            mask = args[0] if args else ""
            setter = args[1] if len(args) > 1 else ""
            when = None
            if len(args) > 2 and args[2].isdigit():
                when = datetime.fromtimestamp(int(args[2]), tz=timezone.utc)
            self.emit(ev.ListModeEntry(self.id, msg.param(1), mode, mask, setter, when))
            self._info(self._reply(), f"{msg.param(1)} +{mode} {mask}" + (_(' (por {setter})').format(setter=setter) if setter else ""), kind="info")
        elif code in ("368", "349", "347", "729"):
            mode = {"368": "b", "349": "e", "347": "I", "729": "q"}[code]
            self.emit(ev.ListModeEnd(self.id, msg.param(1), mode))
        elif code in ("760", "761"):                     # <target> <key> <visibility> :<value>
            if msg.param(2).lower() == AVATAR_KEY:
                self._set_avatar(msg.param(1), msg.param(-1) if len(p) >= 5 else "")
        elif code == "766":                              # <target> <key> :key not set
            if msg.param(2).lower() == AVATAR_KEY:
                self._set_avatar(msg.param(1), "")
        elif code == "774":                              # <target> [<retry after>]: ask again later
            target = msg.param(1)
            try:
                wait = max(1, min(300, int(msg.param(2)))) if len(p) >= 3 and msg.param(2).isdigit() else 5
            except ValueError:
                wait = 5
            asyncio.get_running_loop().call_later(wait, lambda: self.registered and self.send(
                "METADATA", target, "SYNC"))
        elif code in ("770", "771", "772"):              # subscriptions confirmed: nothing to show
            pass
        elif code == "391":                              # <server> [<ts> [<offset>]] :<human time>
            self._info(self._reply(), _('Hora en {server}: {time}').format(server=msg.param(1), time=msg.param(-1)))
        elif code == "010":                              # <hostname> <port> :<info>
            self._info(SERVER, _('El servidor propone usar {host}, puerto {port}: {info}').format(
                host=msg.param(1), port=msg.param(2), info=msg.param(-1)))
        elif code == "263":                              # <command> :Please wait a while and try again.
            self._info(self._reply(), f"{msg.param(1)}: {msg.param(-1)}", kind="error")
        elif code == "336":                              # <channel> (you are invited to)
            self._info(self._reply(), _('Invitación pendiente a {channel}').format(channel=msg.param(1)))
        elif code in ("704", "705", "706"):              # <subject> :<help line>
            self._info(self._reply(), msg.param(-1), kind="help")
        elif code == "696":                              # <target> <mode char> <parameter> :<description>
            self._info(self._error_target(msg.param(1)), _('Modo {mode} {param} no válido en {target}: {x}').format(
                mode=msg.param(2), param=msg.param(3), target=msg.param(1), x=msg.param(-1)), kind="error")
        elif code in ("691", "723"):                     # STARTTLS failed / missing oper privilege
            self._info(self._reply(), " ".join(p[1:]), kind="error")
        elif code == "421" and msg.param(1).upper() == "CAP":
            self._cap_answered = True
            self._cap_negotiating = False
            self._info(SERVER, _("El servidor no admite IRCv3 (CAP): se usa IRC clásico"), kind="motd")
        elif code.startswith("4") or code.startswith("5"):
            if code in ("433", "432") and self.registered:
                self._info(self._reply(), _('No se puede cambiar el nick: {x} — {x2}').format(x=msg.param(1), x2=msg.param(-1)), kind="error")
            elif code in ("471", "473", "474", "475", "477", "403", "405", "437", "520"):
                self._info(self._reply(), _('No se puede entrar en {x}: {x2}').format(x=msg.param(1), x2=msg.param(-1)), kind="error")
                self._rejoin.pop(self.state.fold(msg.param(1)), None)
            else:
                self._info(self._error_target(msg.param(1) if len(p) > 2 else ""), " ".join(p[1:]), kind="error")
        else:
            target = SERVER
            if len(p) > 1 and self.is_channel(p[1]) and self.state.channel(p[1]):
                target = self.state.fold(p[1])
            if text:
                self._info(target if target else (self._reply_key or SERVER), text)

    def _reply(self) -> str:
        return self._reply_key if self._reply_key is not None else ACTIVE

    def _error_target(self, subject: str) -> str:
        """Where an error about *subject* goes: the window of that channel or private conversation when it is
        open (e.g. 482 "You're not channel operator" in #chan), otherwise where the command was typed."""
        if self._reply_key is None and subject:
            key = self.state.fold(subject)
            if (self.is_channel(subject) and self.state.channel(subject)) or key in self.queries:
                return key
        return self._reply()

    def _whois_line(self, nick: str, text: str, away_reply: bool = False) -> None:
        key = self.state.fold(nick)
        if away_reply and key not in self._whois:
            # 301 outside WHOIS: reply to a message sent to an away user
            target = key if key in self.queries else self._reply()
            self._info(target, f"{nick} {text}", kind="info")
            return
        self._whois.setdefault(key, []).append(text)
        self._info(self._reply(), f"[{nick}] {text}", kind="whois")

    def request_whois(self, nick: str, origin: str | None = None) -> None:
        self._whois[self.state.fold(nick)] = []
        self.send("WHOIS", nick, nick, origin=origin)

    def request_who(self, mask: str, origin: str | None = None) -> None:
        self._who_requested.add(self.state.fold(mask))
        self.send("WHO", mask, origin=origin)

    # ----------------------------------------------------------- channels
    def _names(self, channel: str, names: str) -> None:
        ch = self.state.channel(channel)
        if ch is None:
            self._info(self._reply(), f"{channel}: {names}")
            return
        if not ch.names_in_progress:
            ch.names_in_progress = True
            ch.members.clear()
        isup = self.state.isupport
        for item in names.split():
            prefixes, rest = isup.split_prefixes(item)
            if not rest:
                continue
            nick, _, uh = rest.partition("!")
            user, _, host = uh.partition("@")
            self.state.update_user(nick, user or None, host or None)
            self.state.add_member(ch, nick, prefixes)

    def _on_join(self, msg: Message) -> None:
        nick = msg.nick or ""
        channel = msg.param(0)
        pfx = msg.prefix
        if self._ignored(msg, "joinpart") and not self.state.is_me(nick):
            ch = self.state.channel(channel)
            if ch:
                self.state.add_member(ch, nick)
                self._mark_dirty(self.state.fold(channel))
            return
        u = self.state.update_user(nick, pfx.user if pfx else None, pfx.host if pfx else None)
        if "extended-join" in self.caps_enabled and len(msg.params) >= 3:
            acct = msg.param(1)
            u.account = None if acct == "*" else acct
            u.realname = msg.param(2)
        key = self.state.fold(channel)
        if self.state.is_me(nick):
            ch = self.state.add_channel(channel)
            ch.members.clear()
            ch.key = self._join_keys.pop(key, None) or self._rejoin.get(key) or ch.key
            focus = key in self._pending_focus
            self._pending_focus.discard(key)
            self._rejoin[key] = ch.key
            self._rejoin_names[key] = channel
            self.emit(ev.BufferOpened(self.id, channel, key, BufferKind.CHANNEL, focus, since=msg.time))
            self._line(key, "join", _('Has entrado en {channel}').format(channel=channel), nick=nick, msg=msg)
            self.send("MODE", channel)
            if self.config.request_history:
                self.request_history(channel)
        ch = self.state.channel(channel)
        if ch is None:
            return
        self.state.add_member(ch, nick)
        self._mark_dirty(key)
        if not self.state.is_me(nick):
            host = f"{pfx.user}@{pfx.host}" if pfx and pfx.user else ""
            self._line(key, "join", _('{nick} ({host}) ha entrado en {channel}').format(nick=nick, host=host, channel=channel) if host else _('{nick} ha entrado en {channel}').format(nick=nick, channel=channel),
                       nick=nick, msg=msg)

    def _on_part(self, msg: Message) -> None:
        nick = msg.nick or ""
        channel = msg.param(0)
        reason = msg.param(1)
        key = self.state.fold(channel)
        ch = self.state.channel(channel)
        if self.state.is_me(nick):
            self._line(key, "part", _('Has salido de {channel}').format(channel=channel) + (f" ({reason})" if reason else ""), nick=nick, msg=msg)
            if ch:
                self.state.remove_channel(channel)
            self._rejoin.pop(key, None)
            self.emit(ev.UserListChanged(self.id, key, ()))
            return
        if ch:
            ch.members.pop(self.state.fold(nick), None)
            self._mark_dirty(key)
            self.state.gc_user(nick)
        if not self._ignored(msg, "joinpart"):
            self._line(key, "part", _('{nick} ha salido de {channel}').format(nick=nick, channel=channel) + (f" ({reason})" if reason else ""), nick=nick, msg=msg)

    def _on_kick(self, msg: Message) -> None:
        channel, victim, reason = msg.param(0), msg.param(1), msg.param(2)
        key = self.state.fold(channel)
        by = msg.nick or "?"
        if self.state.is_me(victim):
            self._line(key, "kick", _('{by} te ha expulsado de {channel} ({reason})').format(by=by, channel=channel, reason=reason), nick=by, msg=msg, highlight=True)
            self.state.remove_channel(channel)
            self._rejoin.pop(key, None)
            self.emit(ev.UserListChanged(self.id, key, ()))
            return
        ch = self.state.channel(channel)
        if ch:
            ch.members.pop(self.state.fold(victim), None)
            self._mark_dirty(key)
            self.state.gc_user(victim)
        self._line(key, "kick", _('{by} ha expulsado a {victim} ({reason})').format(by=by, victim=victim, reason=reason), nick=by, msg=msg)

    def _on_quit(self, msg: Message) -> None:
        nick = msg.nick or ""
        reason = msg.param(0)
        chans = self.state.remove_user_everywhere(nick)
        ignored = self._ignored(msg, "joinpart")
        for key in chans:
            self._mark_dirty(key)
            if not ignored:
                self._line(key, "quit", _('{nick} se ha desconectado ({reason})').format(nick=nick, reason=reason), nick=nick, msg=msg)
        qk = self.state.fold(nick)
        if qk in self.queries:
            self._line(qk, "quit", _('{nick} se ha desconectado ({reason})').format(nick=nick, reason=reason), nick=nick, msg=msg)

    def _on_nick(self, msg: Message) -> None:
        old = msg.nick or ""
        new = msg.param(0)
        was_me = self.state.is_me(old)
        chans = self.state.rename_user(old, new)
        for key in chans:
            self._mark_dirty(key)
            self._line(key, "nick", (_("Ahora eres {nick}").format(nick=new) if was_me else _("{old} ahora es {new}").format(old=old, new=new)), nick=old, msg=msg)
        ok, nk = self.state.fold(old), self.state.fold(new)
        avatars = getattr(self, "avatars", {})
        if ok in avatars and ok != nk:               # the picture follows the person
            url = avatars.pop(ok)
            avatars[nk] = url
            self.emit(ev.AvatarChanged(self.id, old, ""))
            self.emit(ev.AvatarChanged(self.id, new, url))
        if ok in self.queries:
            del self.queries[ok]
            self.queries[nk] = new
            self.emit(ev.BufferRenamed(self.id, ok, nk, new))
            self._line(nk, "nick", _('{old} ahora es {new}').format(old=old, new=new), nick=old, msg=msg)
        if was_me:
            if not chans:
                self._info(SERVER, _("Ahora eres {nick}").format(nick=new), kind="nick")
            self._network_info()

    def _on_mode(self, msg: Message) -> None:
        target = msg.param(0)
        by = msg.nick or msg.source or "servidor"
        if self.is_channel(target):
            ch = self.state.channel(target)
            changes = parse_modes(msg.param(1), msg.params[2:], self.state.isupport)
            if ch:
                for adding, mode, arg in changes:
                    sym = self.state.isupport.symbol_for_mode(mode)
                    if sym and arg:
                        self.state.set_prefix(ch, arg, sym, adding)
                    elif mode in self.state.isupport.chanmodes[0]:
                        pass  # list modes (bans, ...) are not stored
                    elif adding:
                        ch.modes[mode] = arg
                    else:
                        ch.modes.pop(mode, None)
                    if mode == "k":
                        ch.key = arg if adding and arg and arg != "*" else None
                key = self.state.fold(target)
                self._mark_dirty(key)
                self.emit(ev.ChannelModesChanged(self.id, key, ch.mode_string()))
            self._line(self.state.fold(target), "mode", _("{by} establece modo {modes}").format(
                by=by, modes=" ".join(msg.params[1:])), nick=by, msg=msg)
        else:
            for adding, mode, _u in parse_modes(msg.param(1), [], self.state.isupport):
                (self.state.user_modes.add if adding else self.state.user_modes.discard)(mode)
            self._info(SERVER, _('Modo de usuario: {x}').format(x=' '.join(msg.params[1:])), kind="mode")
            self._network_info()

    def _on_topic(self, msg: Message) -> None:
        self._topic(msg.param(0), msg.param(1), msg.nick, msg.time, announce=True, msg=msg)

    def _topic(self, channel: str, topic: str, setter: str | None, when, announce: bool,
               msg: Message | None = None) -> None:
        ch = self.state.channel(channel)
        key = self.state.fold(channel)
        topic, _enc = self._fish_text(channel, topic)
        if ch:
            ch.topic = topic
            if setter:
                ch.topic_setter = setter
                ch.topic_time = when
        self.emit(ev.TopicChanged(self.id, key, topic, setter or "", when))
        if announce:
            self._line(key, "topic", _('{setter} ha cambiado el tema a: {topic}').format(setter=setter, topic=topic), nick=setter or "", msg=msg)
        elif topic:
            self._info(key, _("Tema: {topic}").format(topic=topic), kind="topic")

    def _on_invite(self, msg: Message) -> None:
        target, channel = msg.param(0), msg.param(1)
        by = msg.nick or "?"
        if self.state.is_me(target):
            if self._ignored(msg, "invite"):
                return
            self.emit(ev.InviteReceived(self.id, channel, by))
            self._line(ACTIVE, "invite", _('{by} te invita a {channel} (usa /join {channel})').format(by=by, channel=channel), nick=by, msg=msg, highlight=True)
        else:  # invite-notify
            key = self.state.fold(channel)
            self._line(key, "invite", _('{by} ha invitado a {target} a {channel}').format(by=by, target=target, channel=channel), nick=by, msg=msg)

    def _on_away(self, msg: Message) -> None:
        nick = msg.nick or ""
        u = self.state.get_user(nick, create=False)
        if u:
            u.away = bool(msg.params)
            for ck in self.state.common_channels(nick):
                self._mark_dirty(ck)

    def _on_account(self, msg: Message) -> None:
        u = self.state.get_user(msg.nick or "", create=False)
        if u:
            acct = msg.param(0)
            u.account = None if acct == "*" else acct
            for ck in self.state.common_channels(u.nick):
                self._mark_dirty(ck)

    def _on_chghost(self, msg: Message) -> None:
        nick = msg.nick or ""
        u = self.state.get_user(nick, create=False)
        if u:
            u.user, u.host = msg.param(0), msg.param(1)
            for ck in self.state.common_channels(nick):
                self._mark_dirty(ck)

    def _on_setname(self, msg: Message) -> None:
        u = self.state.get_user(msg.nick or "", create=False)
        if u:
            u.realname = msg.param(0)

    def _on_batch(self, msg: Message) -> None:
        ref = msg.param(0)
        if ref.startswith("+"):
            rid = ref[1:]
            btype = msg.param(1)
            self._batches[rid] = {"type": btype, "params": msg.params[2:], "messages": [],
                                  "reply": self._labels.get(msg.tags.get("label", ""))}
        elif ref.startswith("-"):
            b = self._batches.pop(ref[1:], None)
            if b and b["type"] in ("chathistory", "draft/chathistory"):
                self._replay_history(b)
            elif b and b["type"] in ("draft/chathistory-targets", "chathistory-targets"):
                for m in b["messages"]:
                    self._on_chathistory_target(m)
            elif b and b["type"] == "soju.im/bouncer-networks":
                for m in b["messages"]:
                    self._on_bouncer(m)

    def _replay_history(self, batch: dict) -> None:
        count = 0
        target = batch["params"][0] if batch["params"] else ""
        tkey = self.buffer_key(target) if target else SERVER
        for m in batch["messages"]:
            if m.command in ("PRIVMSG", "NOTICE"):
                self._on_message(m, history=True)
                count += 1
            elif m.command in ("JOIN", "PART", "QUIT", "KICK", "NICK", "TOPIC", "MODE") and tkey:
                n = m.nick or ""
                text = {"JOIN": _('{n} ha entrado').format(n=n), "PART": _('{n} ha salido').format(n=n) + (f" ({m.param(1)})" if m.param(1) else ""),
                        "QUIT": _('{n} se ha desconectado ({x})').format(n=n, x=m.param(0)), "KICK": _('{n} ha expulsado a {x} ({x2})').format(n=n, x=m.param(1), x2=m.param(2)),
                        "NICK": _('{n} ahora es {x}').format(n=n, x=m.param(0)), "TOPIC": _('{n} ha cambiado el tema a: {x}').format(n=n, x=m.param(1)),
                        "MODE": _("{by} establece modo {modes}").format(by=n, modes=" ".join(m.params[1:]))}[m.command]
                kind = {"JOIN": "join", "PART": "part", "QUIT": "quit", "KICK": "kick", "NICK": "nick",
                        "TOPIC": "topic", "MODE": "mode"}[m.command]
                msgid = m.tags.get("msgid", "")
                if msgid:
                    seen = self._seen_msgids.setdefault(tkey, deque(maxlen=500))
                    if msgid in seen:
                        continue
                    seen.append(msgid)
                self.emit(ev.ChatLine(self.id, tkey, kind, text, m.time, nick=n, history=True, msgid=msgid))
        target = batch["params"][0] if batch["params"] else ""
        if count and target:
            self._info(self.buffer_key(target), _('— {count} mensajes del historial del servidor —').format(count=count), kind="info")

    def _on_ack(self, msg: Message) -> None:
        pass

    def _on_chathistory(self, msg: Message) -> None:
        if msg.param(0).upper() == "TARGETS":
            self._on_chathistory_target(msg)

    def _on_chathistory_target(self, msg: Message) -> None:
        target = msg.param(1)
        if not target or self.is_channel(target):
            return  # channels get their history on JOIN
        key = self.state.fold(target)
        if key not in self.queries:
            self.queries[key] = target
            self.emit(ev.BufferOpened(self.id, target, key, BufferKind.QUERY, False))
        self.request_history(target)

    def _on_markread(self, msg: Message) -> None:
        target = msg.param(0)
        ts = msg.param(1)
        when = None
        if ts.startswith("timestamp="):
            try:
                when = datetime.fromisoformat(ts[10:].replace("Z", "+00:00"))
            except ValueError:
                when = None
        self.emit(ev.ReadMarker(self.id, self.buffer_key(target), when))

    def _on_bouncer(self, msg: Message) -> None:
        sub = msg.param(0).upper()
        if sub == "NETWORK":
            netid, attrs = msg.param(1), msg.param(2)
            self.emit(ev.BouncerNetwork(self.id, netid, None if attrs == "*" else parse_attrs(attrs)))
        elif sub in ("ADDNETWORK", "CHANGENETWORK", "DELNETWORK"):
            self._info(self._reply(), _('xBNC: {x} {x2} correcto').format(x=sub.lower(), x2=msg.param(1)))

    def _on_tagmsg(self, msg: Message) -> None:
        nick = msg.nick or ""
        if self.state.is_me(nick):
            return
        target = msg.param(0)
        key = self.state.fold(target) if self.is_channel(target) else self.state.fold(nick)
        if "+typing" in msg.tags:
            self.emit(ev.Typing(self.id, key, nick, msg.tags["+typing"] or "active"))
        react = msg.tags.get("+draft/react")
        if react and msg.tags.get("+draft/reply") and not self._ignored(msg, "msg"):
            self.emit(ev.Reaction(self.id, key, nick, react[:32], msg.tags["+draft/reply"]))

    def _on_fail(self, msg: Message) -> None:
        self._info(self._reply(), f"{msg.param(0)} {msg.param(1)}: {msg.param(-1)}", kind="error")

    def _on_warn(self, msg: Message) -> None:
        self._info(self._reply(), _("Aviso {command}: {text}").format(command=msg.param(0), text=msg.param(-1)), kind="info")

    def _on_note(self, msg: Message) -> None:
        self._info(self._reply(), _("Nota {command}: {text}").format(command=msg.param(0), text=msg.param(-1)), kind="info")


    # ------------------------------------------------------------ messages
    def _on_privmsg(self, msg: Message) -> None:
        self._on_message(msg)

    def _on_notice(self, msg: Message) -> None:
        if getattr(self, "_wait_login", False) and (msg.nick or "").lower() == getattr(self, "_login_target", None):
            # the services bot answered: the login was processed (its reply says whether it worked)
            self._login_progress(logged_in=True)
        self._on_message(msg)

    def _on_message(self, msg: Message, history: bool = False) -> None:
        target = msg.param(0)
        text = msg.param(1)
        notice = msg.command == "NOTICE"
        source_nick = msg.nick or ""
        pfx = msg.prefix
        from_me = self.state.is_me(source_nick)
        if (notice and not from_me and not history and text.startswith("DH1080_")
                and not self.is_channel(target) and self._on_dh1080(source_nick, text)):
            return
        if self.is_channel(target):
            conv = target.lstrip(self.state.isupport.statusmsg)
        else:
            conv = target if from_me else source_nick
        text, encrypted = self._fish_text(conv, text)
        if pfx and pfx.user and not history:
            self.state.update_user(source_nick, pfx.user, pfx.host)
        if "account" in msg.tags:
            u = self.state.get_user(source_nick, create=False)
            if u:
                u.account = msg.tags["account"]
        # server notices / pre-registration
        if notice and (not self.registered or (pfx and pfx.user is None and "." in (pfx.nick or ""))
                       or msg.source is None or target == "*"):
            intro = getattr(self, "_intro", None) and not history
            self._line(SERVER, "motd" if intro else "notice", text, nick=source_nick, msg=msg, history=history)
            return
        is_chan = self.is_channel(target)
        stripped_target = target.lstrip(self.state.isupport.statusmsg) if is_chan else target
        hostmask = str(pfx) if pfx else source_nick
        parsed = ctcp.parse(text)
        if parsed and parsed[0] != "ACTION":
            if from_me:
                return
            if self._ignored_mask(hostmask, "ctcp"):
                return
            self._handle_ctcp(source_nick, parsed[0], parsed[1], notice, msg)
            return
        kind = "action" if parsed else ("notice" if notice else "privmsg")
        body = parsed[1] if parsed else text
        if not from_me and self._ignored_mask(hostmask, "notice" if notice else "msg"):
            return
        if is_chan:
            key = self.state.fold(stripped_target)
            if key not in self.state.channels and not history:
                if not from_me:
                    self._line(ACTIVE, kind, f"[{target}] {body}", nick=source_nick, msg=msg)
                return
        else:
            other = target if from_me else source_nick
            if notice and not from_me and self.state.fold(other) not in self.queries:
                key = ACTIVE
            else:
                if from_me and self.state.fold(other) == self.state.fold(self.state.nick):
                    other = target
                key = self.state.fold(other)
                if key not in self.queries:
                    if not self.prefs.open_query_on_message and not from_me:
                        self._line(SERVER, kind, _('[privado] {body}').format(body=body), nick=source_nick, msg=msg, history=history)
                        return
                    self.queries[key] = other
                    self.emit(ev.BufferOpened(self.id, other, key, BufferKind.QUERY,
                                              focus=from_me or self.prefs.focus_new_query, since=msg.time))
        msgid = msg.tags.get("msgid", "")
        if msgid and key != ACTIVE:
            seen = self._seen_msgids.setdefault(key, deque(maxlen=500))
            if msgid in seen:
                return
            seen.append(msgid)
        highlight = False
        if not from_me and kind != "notice":
            self._highlighter.words = self.prefs.highlight_words
            self._highlighter.use_nick = self.prefs.highlight_nick
            highlight = self._highlighter.matches(body, self.state.nick)
        prefix = self.state.prefix_of(stripped_target, source_nick) if is_chan else ""
        if from_me:
            body = mask_secrets(stripped_target, body)   # your password to NickServ is never shown or stored
        if not from_me and not history and key != ACTIVE:
            self.emit(ev.Typing(self.id, key, source_nick, "done"))
        self.emit(ev.ChatLine(self.id, key, kind, body, msg.time, nick=source_nick, prefix=prefix,
                              self_msg=from_me, highlight=highlight, history=history, msgid=msgid,
                              notify=(not is_chan and not from_me) or highlight,
                              reply_to=msg.tags.get("+draft/reply", ""), encrypted=encrypted))

    def _handle_ctcp(self, nick: str, command: str, arg: str, is_reply: bool, msg: Message) -> None:
        if command == "DCC" and not is_reply:
            if self.dcc_handler is not None:
                self.dcc_handler(self, nick, str(msg.prefix) if msg.prefix else nick, arg)
            else:
                self._line(ACTIVE, "ctcp", _('Petición DCC de {nick} ignorada').format(nick=nick), nick=nick, msg=msg)
            return
        if is_reply:
            shown = arg
            if command == "PING":
                try:
                    shown = f"{(time.time() * 1000 - int(arg)) / 1000:.3f} s"
                except ValueError:
                    pass
            self._line(ACTIVE, "ctcp", _('Respuesta CTCP {command} de {nick}: {shown}').format(command=command, nick=nick, shown=shown), nick=nick, msg=msg)
            return
        self._line(ACTIVE, "ctcp", _('CTCP {command} recibido de {nick}').format(command=command, nick=nick) + (f": {arg}" if arg else ""), nick=nick, msg=msg)
        now = time.monotonic()
        if len(self._ctcp_times) == self._ctcp_times.maxlen and now - self._ctcp_times[0] < 10:
            return  # flood protection: max 4 replies every 10 s
        reply = None
        if command == "VERSION" and self.prefs.ctcp_version_reply:
            # alone: with xIRC's web site. Through xBNC: "via xBNC <version> - <its site>", with the version
            # and site xBNC announced itself (xBNC versions that add it themselves leave the reply as it is)
            behind = getattr(self, "behind_xbnc", False)
            reply = sysinfo.version_reply(__version__, self.prefs.ctcp_version_system,
                                          site="" if behind else WEBSITE)
            brand = getattr(self, "xbnc_brand", None) if behind else None
            if brand:
                reply += f" via xBNC {brand[0]} - {brand[1]}"
        elif command == "PING":
            reply = arg[:64]
        elif command == "TIME":
            reply = datetime.now().astimezone().strftime("%a %b %d %H:%M:%S %Y %z")
        elif command == "CLIENTINFO":
            reply = "ACTION CLIENTINFO DCC PING SOURCE TIME VERSION"
        elif command == "SOURCE":
            reply = "https://github.com/x-bnc/xIRC"     # the CTCP spec: where the client's source code is
        if reply is not None:
            self._ctcp_times.append(now)
            try:
                self.send("NOTICE", nick, ctcp.encode(command, reply))
            except (ProtocolError, ValueError):
                pass

    def _local_echo(self, target: str, text: str, *, notice: bool, action: bool, encrypted: bool = False) -> None:
        key = self.state.fold(target)
        is_chan = self.is_channel(target)
        if not is_chan and key not in self.queries and not notice:
            self.queries[key] = target
            self.emit(ev.BufferOpened(self.id, target, key, BufferKind.QUERY, True, since=datetime.now(timezone.utc)))
        if notice and not is_chan and key not in self.queries:
            key = ACTIVE
            text = f"-> -{target}- {text}"
        if is_chan and key not in self.state.channels:
            key = ACTIVE
        kind = "action" if action else ("notice" if notice else "privmsg")
        prefix = self.state.prefix_of(target, self.state.nick) if is_chan else ""
        text = mask_secrets(target, text)
        self.emit(ev.ChatLine(self.id, key, kind, text, datetime.now(timezone.utc), nick=self.state.nick,
                              prefix=prefix, self_msg=True, encrypted=encrypted))

    # ------------------------------------------------------------- FiSH
    def _fish_text(self, conv: str, text: str) -> tuple[str, bool]:
        """Decrypt a FiSH message (also inside /me) when there is a key for *conv*."""
        if self.fish is None:
            return text, False
        inner, wrap = text, None
        if text.startswith("\x01ACTION ") and fish.is_encrypted(text[8:].rstrip("\x01")):
            inner, wrap = text[8:].rstrip("\x01"), "action"
        if not fish.is_encrypted(inner):
            return text, False
        fk = self.fish.get(self.id, conv)
        if not fk:
            return text, False
        try:
            plain = fish.decrypt(fk[0], inner)
        except fish.FishError as exc:
            return _('[no se pudo descifrar: {exc}] {inner}').format(exc=exc, inner=inner), False
        return (ctcp.action(plain) if wrap else plain), True

    def keyx(self, nick: str, cbc: bool = True) -> None:
        """Start a DH1080 key exchange with *nick* (private messages only)."""
        if self.is_channel(nick):
            raise TransportError(_("El intercambio de claves solo funciona en privado (con un nick)"))
        dh = fish.DH1080()
        self._dh[self.state.fold(nick)] = (dh, cbc)
        self.send("NOTICE", nick, f"DH1080_INIT {dh.public_b64()}" + (" CBC" if cbc else ""))
        self._info(self.open_query(nick, focus=False), _('Intercambio de claves enviado a {nick}; esperando respuesta…').format(nick=nick))

    def _on_dh1080(self, nick: str, text: str) -> bool:
        parsed = fish.parse_dh1080(text)
        if parsed is None or self.fish is None:
            return False
        step, pub, cbc = parsed
        fold = self.state.fold(nick)
        try:
            if step == "INIT":
                if not self.prefs.fish_auto_keyx:
                    self._info(ACTIVE, _('{nick} quiere activar el cifrado FiSH contigo. Usa /keyx {nick} para aceptarlo.').format(nick=nick))
                    return True
                dh = fish.DH1080()
                key = dh.shared_key(pub)
                self.send("NOTICE", nick, f"DH1080_FINISH {dh.public_b64()}" + (" CBC" if cbc else ""))
            else:
                pending = self._dh.pop(fold, None)
                if pending is None:
                    self._info(ACTIVE, _('Respuesta de intercambio de claves inesperada de {nick}: ignorada').format(nick=nick))
                    return True
                key = pending[0].shared_key(pub)
                cbc = cbc or pending[1]
        except fish.FishError as exc:
            self._info(ACTIVE, _('Intercambio de claves con {nick} fallido: {exc}').format(nick=nick, exc=exc), kind="error")
            return True
        value = ("cbc:" if cbc else "ecb:") + key
        try:
            self.fish.set(self.id, nick, value)
        except fish.FishError as exc:
            self._info(ACTIVE, _('No se pudo guardar la clave de {nick}: {exc}').format(nick=nick, exc=exc), kind="error")
            return True
        qkey = self.open_query(nick, focus=False)
        self._info(qkey, _('🔒 Cifrado FiSH activado con {nick} ({x}). Huella de la clave: {x2} — compruébala con {nick} por otro medio.').format(nick=nick, x='CBC' if cbc else 'ECB', x2=fish.fingerprint(key.encode())))
        return True

    # ------------------------------------------------------------- helpers
    def _ignored(self, msg: Message, kind: str) -> bool:
        p = msg.prefix
        return bool(p) and not self.state.is_me(p.nick) and self._ignored_mask(str(p), kind)

    def _ignored_mask(self, hostmask: str, kind: str) -> bool:
        return self.ignores.is_ignored(self.id, hostmask, kind)

    def _line(self, key: str, kind: str, text: str, *, nick: str = "", msg: Message | None = None,
              highlight: bool = False, history: bool = False) -> None:
        when = msg.time if msg else datetime.now(timezone.utc)
        self.emit(ev.ChatLine(self.id, key, kind, text, when, nick=nick, highlight=highlight, history=history,
                              block=self._block_of(kind)))

    def _info(self, key: str, text: str, kind: str = "info") -> None:
        self.emit(ev.ChatLine(self.id, key, kind, text, datetime.now(timezone.utc), block=self._block_of(kind)))

    def _block_of(self, kind: str) -> str:
        """The server introduction a line belongs to (the window folds it into one line)."""
        if kind in ("motd", "motd_end"):
            return (getattr(self, "_intro", None) or getattr(self, "_late_block", None)
                    or f"{self.id}:{datetime.now(timezone.utc).timestamp()}")
        return ""

    def _error(self, text: str) -> None:
        log.warning("[%s] %s", self.config.name, text)
        self._info(SERVER, text, kind="error")
        self.emit(ev.CoreError(self.id, text))

    def _set_state(self, state: ConnState, detail: str, server: str = "", secure: bool = False) -> None:
        self.conn_state = state
        fp = getattr(self, "cert_fingerprint", "") if secure else ""
        self.emit(ev.ConnectionStateChanged(self.id, state, detail, server, secure, fp))
        if state in (ConnState.CONNECTING, ConnState.RECONNECTING, ConnState.DISCONNECTED):
            self._info(SERVER, detail)

    def _network_info(self) -> None:
        self.emit(ev.NetworkInfoChanged(self.id, self.state.isupport.network, self.state.nick, self.lag_ms,
                                        "".join(sorted(self.state.user_modes)), self.state.away))

    def _mark_dirty(self, key: str) -> None:
        self._dirty_lists.add(key)
        if self._flush_handle is None:
            self._flush_handle = asyncio.get_running_loop().call_later(0.05, self._flush_lists)

    def _flush_lists(self) -> None:
        self._flush_handle = None
        pending = set()
        for key in self._dirty_lists:
            ch = self.state.channels.get(key)
            if ch is None:
                continue
            if ch.names_in_progress:
                pending.add(key)
                continue
            self.emit(ev.UserListChanged(self.id, key, self.state.user_entries(ch)))
        self._dirty_lists = pending
        if pending:
            self._flush_handle = asyncio.get_running_loop().call_later(0.2, self._flush_lists)
