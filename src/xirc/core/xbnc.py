"""xBNC connection details: the login format and the lines its panel gives you to copy.

The panel ("Connect your IRC client") shows, for each network, a server, a port with SSL/TLS and a server
password ``user/network@device:password``, plus a ready mIRC line such as::

    /server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD

xIRC connects exactly like that: one connection per network, the login in the server password (PASS).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from ..i18n import _

_BAD = set(" :/@\r\n\0")


@dataclass
class XbncLine:
    host: str = ""
    port: int = 0
    tls: bool | None = None       # None = the line did not say
    user: str = ""
    network: str = ""
    device: str = ""
    password: str = ""            # empty when the line had a placeholder

    @property
    def placeholder(self) -> bool:
        return not self.password


def split_login(login: str) -> tuple[str, str, str]:
    """``user/network@device`` (any order after the user, as xBNC accepts) -> (user, network, device)."""
    user = re.split(r"[/@]", login, maxsplit=1)[0]
    network = device = ""
    for sep, value in re.findall(r"([/@])([^/@]*)", login[len(user):]):
        if value:
            if sep == "/":
                network = value
            else:
                device = value
    return user, network, device


def is_placeholder(pw: str) -> bool:
    p = pw.strip().strip("<>\"'").lower().replace(" ", "_")
    return p in {"your_password", "yourpassword", "password", "contraseña", "tu_contraseña", "tu_contrasena",
                 "your-password"}


def parse_server_password(text: str) -> XbncLine:
    """Parse ``user/network@device:password`` (the "Server password" box of the panel)."""
    out = XbncLine()
    login, sep, pw = text.strip().partition(":")
    if not sep:
        raise ValueError(_("Falta «:» entre el usuario y la contraseña (usuario/red@dispositivo:contraseña)"))
    out.user, out.network, out.device = split_login(login.strip())
    if not out.user:
        raise ValueError(_("Falta el usuario de xBNC"))
    out.password = "" if is_placeholder(pw) else pw
    return out


def parse_connect_line(text: str) -> XbncLine:
    """Parse what the panel gives to copy.

    Accepted: the mIRC line (``/server host +port login:password``), a ``host:port`` or ``host/port`` followed by
    the server password, or the server password alone.
    """
    t = text.strip()
    if not t:
        raise ValueError(_("Pega la línea del panel de xBNC"))
    parts = t.split()
    if parts[0].lower() in ("/server", "/connect", "server"):
        parts = parts[1:]
        # mIRC options such as -m (new window) or -e (TLS)
        tls_flag = None
        while parts and parts[0].startswith("-") and not parts[0][1:].isdigit():
            if parts[0].lower() in ("-e", "-ssl", "-tls"):
                tls_flag = True
            parts = parts[1:]
        if len(parts) < 2:
            raise ValueError(_("La línea /server debe tener servidor, puerto y contraseña"))
        host = parts[0]
        port_txt = parts[1]
        rest = " ".join(parts[2:])
        tls = port_txt.startswith("+") or bool(tls_flag)
        if not port_txt.lstrip("+").isdigit():
            # /server host login:password  (port omitted)
            rest = " ".join(parts[1:])
            port, tls = 0, bool(tls_flag) or None
        else:
            port = int(port_txt.lstrip("+"))
        line = parse_server_password(rest) if rest else XbncLine()
        line.host, line.port, line.tls = _check_host(host), port, tls
        return line
    m = re.match(r"^([^\s:/]+)[:/](\+?\d{1,5})\s+(.+)$", t)
    if m:
        line = parse_server_password(m.group(3))
        line.host, line.port = _check_host(m.group(1)), int(m.group(2).lstrip("+"))
        line.tls = True if m.group(2).startswith("+") else None
        return line
    return parse_server_password(t)


def _check_host(host: str) -> str:
    host = host.strip()
    if not host or any(c in host for c in " /\r\n\0"):
        raise ValueError(_("Servidor no válido"))
    if host.count(":") == 1:        # host:port written together with an mIRC port after it
        host = host.split(":")[0]
    return host


def valid_name(value: str) -> bool:
    return bool(value) and not any(c in _BAD for c in value)


def split_networks(text: str) -> list[str]:
    """"ExampleNet, SecondNet  ThirdNet" -> ["ExampleNet", "SecondNet", "ThirdNet"] (order kept, duplicates removed)."""
    seen: set[str] = set()
    out = []
    for n in re.split(r"[\s,;]+", text.strip()):
        if n and n.lower() not in seen:
            seen.add(n.lower())
            out.append(n)
    return out


def server_password_preview(user: str, network: str, device: str, password: str = "") -> str:
    login = user or "user"
    if network:
        login += f"/{network}"
    if device:
        login += f"@{device}"
    return f"{login}:{password or 'YOUR_PASSWORD'}"


def mirc_line(host: str, port: int, tls: bool, user: str, network: str, device: str) -> str:
    return f"/server {host or 'server'} {'+' if tls else ''}{port} " + server_password_preview(user, network, device)


# ------------------------------------------------------------------ web panel

def panel_candidates(host: str, irc_port: int = 0) -> list[str]:
    """Where an xBNC panel usually is: HTTPS on 443, its own port 8443, or the IRC port when both share one."""
    h = f"[{host}]" if ":" in host and not host.startswith("[") else host
    out = [f"https://{h}/", f"https://{h}:8443/"]
    if irc_port and irc_port not in (443, 8443):
        out.append(f"https://{h}:{irc_port}/")
    return out


def is_panel(base_url: str, timeout: float = 4.0, context=None) -> bool:
    """True if *base_url* answers like an xBNC panel: ``GET /api/v1/health`` → ``{"status": "ok", "version": …}``.

    The certificate is always verified (*context* defaults to the system's certificates; tests pass their own
    CA); a panel whose certificate is not valid is not found this way and its address is asked for instead.
    """
    import json
    import ssl
    import urllib.request
    if not base_url.startswith("https://"):
        return False
    req = urllib.request.Request(base_url.rstrip("/") + "/api/v1/health", headers={"User-Agent": "xIRC"})
    try:
        # Scheme checked above: always https, with the system's certificate validation.
        with urllib.request.urlopen(req, timeout=timeout, context=context or ssl.create_default_context()) as r:  # nosec B310
            data = json.loads(r.read(4096).decode("utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("status") == "ok" and "version" in data


def find_panel(host: str, irc_port: int = 0, timeout: float = 4.0, context=None) -> str:
    """The address of the xBNC panel of *host*, or "" if none of the usual ones answers (see :func:`is_panel`)."""
    for url in panel_candidates(host, irc_port):
        if is_panel(url, timeout, context):
            return url
    return ""


@dataclass(frozen=True)
class PanelNetwork:
    name: str
    state: str              # connected, connecting, disconnected, disabled…
    nick: str
    channels: int
    clients: int
    last_error: str


@dataclass(frozen=True)
class PanelStatus:
    version: str
    uptime_seconds: int
    networks: tuple[PanelNetwork, ...]


class PanelError(Exception):
    """The panel could not be read; the message says why, in words for the person."""


def panel_status(base_url: str, token: str, timeout: float = 8.0, context=None,
                 pinned: tuple[str, ...] | list[str] = ()) -> PanelStatus:
    """The state of an xBNC account, read from its panel with an API token (``GET /api/v1/dashboard``).

    A *read* token is enough (the panel's *Your account → API tokens*); it travels only in the
    ``Authorization`` header, over https, and is never logged. The certificate is verified as usual; a
    self-signed one (an xBNC installed with an IP address) is accepted only if its SHA-256 fingerprint is one of
    *pinned* — the certificates the user already trusted for that server — and that is checked right after the
    handshake, before the token is sent.
    """
    import http.client
    import json
    import ssl
    from urllib.parse import urlsplit
    from .certs import fingerprint
    if not base_url.startswith("https://"):
        raise PanelError(_("La dirección del panel tiene que empezar por https://"))
    if not re.fullmatch(r"xbnc_[A-Za-z0-9_-]{20,80}", token.strip()):
        raise PanelError(_("El token no tiene el formato de xBNC (xbnc_ y 43 caracteres)."))
    parts = urlsplit(base_url)
    if not parts.hostname:
        raise PanelError(_("La dirección del panel tiene que empezar por https://"))
    path = (parts.path.rstrip("/") or "") + "/api/v1/dashboard"
    headers = {"User-Agent": "xIRC", "Accept": "application/json", "Authorization": "Bearer " + token.strip()}

    def connect(ctx):
        conn = http.client.HTTPSConnection(parts.hostname, parts.port or 443, timeout=timeout, context=ctx)
        conn.connect()
        return conn

    try:
        try:
            conn = connect(context or ssl.create_default_context())
        except ssl.SSLCertVerificationError as exc:
            if not pinned:
                raise
            # TOFU, as for the IRC connection: the handshake without the CA check, then the exact certificate
            # the user trusted, or nothing is sent. Hostname and CA cannot apply to a self-signed certificate.
            loose = ssl.create_default_context()
            loose.check_hostname = False
            loose.verify_mode = ssl.CERT_NONE  # nosec B501 - the fingerprint is checked before any data is sent
            conn = connect(loose)
            der = conn.sock.getpeercert(binary_form=True) if conn.sock else None
            got = fingerprint(der) if der else ""
            if got not in {p.upper() for p in pinned}:
                conn.close()
                raise PanelError(_("El certificado del panel no es válido: {x}").format(
                    x=getattr(exc, "verify_message", "") or exc)) from None
        try:
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            if resp.status in (401, 403):
                raise PanelError(_("El panel no acepta el token (caducado, borrado o sin permiso de lectura)."))
            if resp.status != 200:
                raise PanelError(_("El panel respondió con el error {code}.").format(code=resp.status))
            data = json.loads(resp.read(2_000_000).decode("utf-8"))
        finally:
            conn.close()
    except PanelError:
        raise
    except ssl.SSLError as exc:
        detail = getattr(exc, "verify_message", "") or getattr(exc, "reason", "") or str(exc)
        raise PanelError(_("El certificado del panel no es válido: {x}").format(x=detail)) from None
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise PanelError(_("No se pudo leer el panel: {x}").format(x=exc)) from None
    if not isinstance(data, dict) or not isinstance(data.get("networks"), list):
        raise PanelError(_("La respuesta no es la de un panel de xBNC."))
    nets = []
    for n in data["networks"]:
        if isinstance(n, dict):
            nets.append(PanelNetwork(str(n.get("name", "")), str(n.get("state", "")), str(n.get("nick", "")),
                                     int(n.get("channels") or 0), int(n.get("clients") or 0),
                                     str(n.get("last_error") or "")))
    return PanelStatus(str(data.get("version", "")), int(data.get("uptime_seconds") or 0), tuple(nets))


# ------------------------------------------------------------------ several connections at once

def parse_connect_lines(text: str) -> list[tuple[int, XbncLine | None, str]]:
    """Several panel lines, one per row (``/server host +port user/network@device:password``).

    Returns ``(row number, line, error)`` for every row that is not blank or a ``#`` comment: *line* is None
    when *error* says why the row cannot be used. Every connection needs a server, a network and its password.
    """
    out: list[tuple[int, XbncLine | None, str]] = []
    for no, raw in enumerate(text.splitlines(), 1):
        row = raw.strip()
        if not row or row.startswith("#"):
            continue
        try:
            line = parse_connect_line(row)
        except ValueError as exc:
            out.append((no, None, str(exc)))
            continue
        if not line.host:
            out.append((no, None, _("Falta el servidor: /server servidor +puerto usuario/red@dispositivo:contraseña")))
        elif not line.network:
            out.append((no, None, _("Falta la red: usuario/red@dispositivo:contraseña")))
        elif line.placeholder:
            out.append((no, None, _("Escribe la contraseña en lugar del texto de ejemplo")))
        elif not all(valid_name(v) for v in (line.user, line.network, line.device) if v):
            out.append((no, None, _("El usuario, la red y el dispositivo no pueden tener espacios, «:», «/» ni «@»")))
        else:
            if not line.port:
                line.port = 6697
                line.tls = True
            elif line.tls is None:
                line.tls = line.port in (6697, 8443)
            out.append((no, line, ""))
    return out


def account_key(host: str, user: str) -> tuple[str, str]:
    """One xBNC account: a user on a server (its networks share the password of that user)."""
    return host.strip().lower(), user.strip().lower()


def panel_token_owner(host: str, user: str) -> str:
    """The name the read-only panel token of an account is kept under in the password store."""
    h, u = account_key(host, user)
    return f"xbnc:{u}@{h}"
