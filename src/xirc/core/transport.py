"""TCP/TLS transport: connection setup, line framing and flood control."""
from __future__ import annotations

import asyncio
import logging
import socket
import ssl
import time
from dataclasses import dataclass

from ..protocol.message import MAX_INCOMING_LINE_BYTES, ProtocolError
from .certs import fingerprint
from .proxy import ProxyConfig, ProxyError, open_via_proxy
from ..i18n import _

log = logging.getLogger(__name__)


class TransportError(Exception):
    pass


class TLSVerificationError(TransportError):
    pass


class UntrustedCertificate(TLSVerificationError):
    """The certificate failed verification; carries it so the user can decide to trust it."""

    def __init__(self, host: str, port: int, der: bytes, reason: str):
        self.host, self.port, self.der, self.reason = host, port, der, reason
        self.fingerprint = fingerprint(der)
        super().__init__(_('Certificado TLS no válido para {host}: {reason}').format(host=host, reason=reason))


@dataclass
class ConnectParams:
    host: str
    port: int
    tls: bool
    timeout: float = 20.0
    ip_preference: str = "any"     # any | ipv4 | ipv6
    client_cert: str = ""
    client_key: str = ""
    ca_file: str = ""
    proxy: ProxyConfig | None = None
    pinned_fingerprint: str | None = None
    local_address: str = ""        # bind to this local IP (direct connections only)


def make_tls_context(params: ConnectParams) -> ssl.SSLContext:
    """Strict TLS context: certificate and hostname are always verified."""
    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    if params.ca_file:
        ctx.load_verify_locations(cafile=params.ca_file)
    if params.client_cert:
        ctx.load_cert_chain(params.client_cert, params.client_key or None)
    return ctx


class LineReader:
    """Splits an incoming byte stream into lines, tolerant to fragmentation."""

    def __init__(self, max_line: int = MAX_INCOMING_LINE_BYTES):
        self._buf = bytearray()
        self.max_line = max_line

    def feed(self, data: bytes) -> list[bytes]:
        self._buf.extend(data)
        lines = []
        while True:
            # lines end with CRLF; a lone CR or LF also ends a line (as most servers treat it), so a
            # stray CR can never end up inside a message
            n, r = self._buf.find(b"\n"), self._buf.find(b"\r")
            if n == -1 and (r == -1 or r == len(self._buf) - 1):
                break                     # a trailing CR may be the first half of CRLF: wait for more
            idx = min(i for i in (n, r) if i != -1)
            line = bytes(self._buf[:idx])
            end = idx + 2 if self._buf[idx:idx + 2] == b"\r\n" else idx + 1
            del self._buf[:end]
            if len(line) > self.max_line:
                log.warning("Descartada línea demasiado larga (%d bytes)", len(line))
                continue
            if line:
                lines.append(line)
        if len(self._buf) > self.max_line * 4:
            # no newline for a very long time: the peer is misbehaving
            self._buf.clear()
            raise TransportError(_("El servidor envió datos sin fin de línea"))
        return lines


class TokenBucket:
    """Simple outgoing flood protection."""

    def __init__(self, burst: int = 5, rate: float = 1.0, clock=time.monotonic):
        self.capacity = max(1, burst)
        self.rate = max(0.1, rate)
        self.tokens = float(self.capacity)
        self.clock = clock
        self.last = clock()

    def delay(self) -> float:
        now = self.clock()
        self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
        self.last = now
        if self.tokens >= 1:
            self.tokens -= 1
            return 0.0
        wait = (1 - self.tokens) / self.rate
        self.tokens = 0.0
        self.last = now + wait
        return wait


class Connection:
    def __init__(self, params: ConnectParams):
        self.params = params
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.secure = False
        self.peer: str = ""
        self.via_proxy: str = ""
        self.fingerprint: str = ""
        self.pinned = False

    async def _open_stream(self, ctx: ssl.SSLContext | None):
        p = self.params
        family = {"ipv4": socket.AF_INET, "ipv6": socket.AF_INET6}.get(p.ip_preference, socket.AF_UNSPEC)
        local_addr = None
        if p.local_address:
            # the local address decides the IP family: an IPv4 source cannot reach an IPv6 server
            family = socket.AF_INET6 if ":" in p.local_address else socket.AF_INET
            local_addr = (p.local_address, 0)
        if p.proxy is not None and p.proxy.enabled:
            try:
                sock = await open_via_proxy(p.proxy, p.host, p.port, p.timeout)
            except ProxyError as exc:
                raise TransportError(str(exc)) from exc
            self.via_proxy = f"{p.proxy.type.upper()} {p.proxy.host}:{p.proxy.port}"
            return await asyncio.wait_for(
                asyncio.open_connection(sock=sock, ssl=ctx, server_hostname=p.host if ctx else None,
                                        limit=MAX_INCOMING_LINE_BYTES * 4),
                timeout=p.timeout)
        return await asyncio.wait_for(
            asyncio.open_connection(
                p.host, p.port, ssl=ctx, server_hostname=p.host if ctx else None,
                family=family, happy_eyeballs_delay=0.25 if family == socket.AF_UNSPEC else None,
                local_addr=local_addr, limit=MAX_INCOMING_LINE_BYTES * 4),
            timeout=p.timeout)

    def _unverified_ctx(self) -> ssl.SSLContext:
        """Only used together with an explicit fingerprint check (TOFU pin) or to show a certificate."""
        ctx = make_tls_context(self.params)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx

    async def fetch_certificate(self) -> bytes | None:
        try:
            _r, w = await self._open_stream(self._unverified_ctx())
        except (OSError, ssl.SSLError, asyncio.TimeoutError, TransportError):
            return None
        obj = w.get_extra_info("ssl_object")
        der = obj.getpeercert(binary_form=True) if obj else None
        w.close()
        return der

    async def open(self) -> None:
        p = self.params
        ctx = None
        pinned = p.pinned_fingerprint if p.tls else None
        if p.tls:
            try:
                ctx = self._unverified_ctx() if pinned else make_tls_context(p)
            except (OSError, ssl.SSLError) as exc:
                raise TransportError(_('No se pudo cargar el certificado/CA: {exc}').format(exc=exc)) from exc
        try:
            self.reader, self.writer = await self._open_stream(ctx)
        except asyncio.TimeoutError as exc:
            raise TransportError(_('Tiempo de espera agotado al conectar con {host}:{port}').format(host=p.host, port=p.port)) from exc
        except ssl.SSLCertVerificationError as exc:
            reason = exc.verify_message or str(exc.reason)
            der = await self.fetch_certificate()
            if der is not None:
                raise UntrustedCertificate(p.host, p.port, der, reason) from exc
            raise TLSVerificationError(_('Certificado TLS no válido para {host}: {reason}').format(host=p.host, reason=reason)) from exc
        except ssl.SSLError as exc:
            raise TransportError(_('Error TLS con {host}: {x}').format(host=p.host, x=exc.reason or exc)) from exc
        except socket.gaierror as exc:
            raise TransportError(_('No se pudo resolver {host}: {strerror}').format(host=p.host, strerror=exc.strerror)) from exc
        except OSError as exc:
            raise TransportError(_('No se pudo conectar con {host}:{port}: {x}').format(host=p.host, port=p.port, x=exc.strerror or exc)) from exc
        self.secure = ctx is not None
        if self.secure:
            obj = self.writer.get_extra_info("ssl_object")
            der = obj.getpeercert(binary_form=True) if obj else None
            self.fingerprint = fingerprint(der) if der else ""
            if pinned and self.fingerprint != pinned:
                self.writer.close()
                self.writer = None
                raise TLSVerificationError(
                    _('¡La huella del certificado de {host}:{port} ha cambiado! Esperada {pinned}, recibida {fingerprint}. Conexión rechazada: puede ser un ataque o un cambio de certificado. Si el cambio es legítimo, borra la huella guardada en la configuración de la red.').format(host=p.host, port=p.port, pinned=pinned, fingerprint=self.fingerprint))
            self.pinned = bool(pinned)
        peer = self.writer.get_extra_info("peername")
        self.peer = p.host if self.via_proxy else (f"{peer[0]}" if peer else p.host)

    async def read(self, n: int = 65536) -> bytes:
        assert self.reader is not None
        return await self.reader.read(n)

    def write_line(self, line: str) -> None:
        if self.writer is None or self.writer.is_closing():
            raise TransportError(_("Conexión cerrada"))
        if any(c in line for c in "\r\n\0"):
            # one call is one line: a CR or LF inside it would let text become a second command
            raise ProtocolError("line contains CR, LF or NUL")
        self.writer.write(line.encode("utf-8") + b"\r\n")

    async def drain(self) -> None:
        if self.writer is not None:
            await self.writer.drain()

    async def close(self) -> None:
        w = self.writer
        self.writer = None
        if w is None:
            return
        try:
            w.close()
            await asyncio.wait_for(w.wait_closed(), timeout=3)
        except (OSError, asyncio.TimeoutError, ssl.SSLError):
            pass

    def tls_info(self) -> str:
        if not self.secure or self.writer is None:
            return ""
        obj = self.writer.get_extra_info("ssl_object")
        if obj is None:
            return ""
        return f"{obj.version()} {obj.cipher()[0] if obj.cipher() else ''}".strip()
