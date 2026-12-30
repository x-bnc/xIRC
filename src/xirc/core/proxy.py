"""SOCKS5 (RFC 1928/1929) and HTTP CONNECT proxy handshakes.

The handshake runs on a plain non-blocking socket; the resulting socket is then
handed to asyncio (optionally wrapped in TLS end-to-end with the IRC server).
"""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import socket
import struct
from dataclasses import dataclass
from ..i18n import N_, _

PROXY_TYPES = ("none", "socks5", "http")


class ProxyError(Exception):
    pass


@dataclass
class ProxyConfig:
    type: str = "none"
    host: str = ""
    port: int = 1080
    username: str = ""
    password: str = ""

    @property
    def enabled(self) -> bool:
        return self.type in ("socks5", "http") and bool(self.host)


async def _recv_exact(loop: asyncio.AbstractEventLoop, sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = await loop.sock_recv(sock, n - len(buf))
        if not chunk:
            raise ProxyError(_("El proxy cerró la conexión durante la negociación"))
        buf.extend(chunk)
    return bytes(buf)


SOCKS5_ERRORS = {
    1: N_("fallo general del servidor SOCKS"), 2: N_("conexión no permitida por las reglas del proxy"),
    3: N_("red inalcanzable"), 4: N_("servidor inalcanzable"), 5: N_("conexión rechazada por el destino"),
    6: N_("TTL expirado"), 7: N_("comando no soportado"), 8: N_("tipo de dirección no soportado"),
}


async def socks5_handshake(loop, sock: socket.socket, host: str, port: int, username: str = "",
                           password: str = "") -> None:
    methods = [0x00] + ([0x02] if username else [])
    await loop.sock_sendall(sock, bytes([5, len(methods), *methods]))
    ver, method = await _recv_exact(loop, sock, 2)
    if ver != 5:
        raise ProxyError(_("El servidor no es un proxy SOCKS5"))
    if method == 0xFF:
        raise ProxyError(_("El proxy SOCKS5 no acepta ningún método de autenticación ofrecido"))
    if method == 0x02:
        u, p = username.encode(), password.encode()
        if len(u) > 255 or len(p) > 255:
            raise ProxyError(_("Usuario o contraseña del proxy demasiado largos"))
        await loop.sock_sendall(sock, bytes([1, len(u)]) + u + bytes([len(p)]) + p)
        _u, status = await _recv_exact(loop, sock, 2)
        if status != 0:
            raise ProxyError(_("El proxy SOCKS5 rechazó el usuario o la contraseña"))
    elif method != 0x00:
        raise ProxyError(_("Método de autenticación SOCKS5 desconocido"))
    try:
        ip = ipaddress.ip_address(host)
        addr = (b"\x01" + ip.packed) if ip.version == 4 else (b"\x04" + ip.packed)
    except ValueError:
        h = host.encode("idna")
        if len(h) > 255:
            raise ProxyError(_("Nombre de servidor demasiado largo"))
        addr = b"\x03" + bytes([len(h)]) + h  # DNS resolved by the proxy (no local leak)
    await loop.sock_sendall(sock, b"\x05\x01\x00" + addr + struct.pack(">H", port))
    ver, rep, _rsv, atyp = await _recv_exact(loop, sock, 4)
    if rep != 0:
        raise ProxyError("Proxy SOCKS5: " + (_(SOCKS5_ERRORS[rep]) if rep in SOCKS5_ERRORS else f"error {rep}"))
    if atyp == 1:
        await _recv_exact(loop, sock, 4 + 2)
    elif atyp == 4:
        await _recv_exact(loop, sock, 16 + 2)
    elif atyp == 3:
        (ln,) = await _recv_exact(loop, sock, 1)
        await _recv_exact(loop, sock, ln + 2)
    else:
        raise ProxyError(_("Respuesta SOCKS5 no válida"))


async def http_connect_handshake(loop, sock: socket.socket, host: str, port: int, username: str = "",
                                 password: str = "") -> None:
    if any(c in host for c in "\r\n \0"):
        raise ProxyError(_("Nombre de servidor no válido"))
    target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    req = f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\nUser-Agent: xIRC\r\n"
    if username:
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        req += f"Proxy-Authorization: Basic {token}\r\n"
    req += "\r\n"
    await loop.sock_sendall(sock, req.encode())
    data = bytearray()
    while b"\r\n\r\n" not in data:
        chunk = await loop.sock_recv(sock, 1)  # byte by byte: never read past the headers
        if not chunk:
            raise ProxyError(_("El proxy HTTP cerró la conexión"))
        data.extend(chunk)
        if len(data) > 16384:
            raise ProxyError(_("Respuesta del proxy HTTP demasiado larga"))
    status = data.split(b"\r\n", 1)[0].decode("latin-1")
    parts = status.split(" ", 2)
    if len(parts) < 2 or not parts[1].isdigit():
        raise ProxyError(_("Respuesta del proxy HTTP no válida"))
    code = int(parts[1])
    if code == 407:
        raise ProxyError(_("El proxy HTTP requiere autenticación (407)"))
    if code // 100 != 2:
        raise ProxyError(_('El proxy HTTP rechazó la conexión: {status}').format(status=status))


async def open_via_proxy(proxy: ProxyConfig, host: str, port: int, timeout: float) -> socket.socket:
    """Return a connected socket tunnelled through *proxy* to host:port."""
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(proxy.host, proxy.port, type=socket.SOCK_STREAM)
    if not infos:
        raise ProxyError(_('No se pudo resolver el proxy {host}').format(host=proxy.host))
    last: Exception | None = None
    for family, stype, proto, _canon, addr in infos:
        sock = socket.socket(family, stype, proto)
        sock.setblocking(False)
        try:
            await asyncio.wait_for(loop.sock_connect(sock, addr), timeout)
            if proxy.type == "socks5":
                await asyncio.wait_for(socks5_handshake(loop, sock, host, port, proxy.username, proxy.password), timeout)
            else:
                await asyncio.wait_for(http_connect_handshake(loop, sock, host, port, proxy.username, proxy.password),
                                       timeout)
            return sock
        except asyncio.TimeoutError:
            sock.close()
            last = ProxyError(_("Tiempo de espera agotado con el proxy"))
        except ProxyError:
            sock.close()
            raise
        except OSError as exc:
            sock.close()
            last = exc
    raise ProxyError(_('No se pudo conectar con el proxy {host}:{port}: {last}').format(host=proxy.host, port=proxy.port, last=last))
