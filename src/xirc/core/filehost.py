"""File uploads to the server's file host (soju.im/FILEHOST, used by soju-compatible bouncers).

The server advertises an upload URL in ISUPPORT. The client POSTs the file with
HTTP Basic authentication (same account as the IRC login) and receives the
public URL in the Location header.
"""
from __future__ import annotations

import base64
import mimetypes
import urllib.parse
import urllib.request
from pathlib import Path
from ..i18n import _

MAX_UPLOAD = 100 * 1024 * 1024


class UploadError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def upload(endpoint: str, path: Path, username: str = "", password: str = "", timeout: float = 120) -> str:
    if not endpoint.startswith("https://"):
        raise UploadError(_("El servidor de archivos debe usar HTTPS"))
    p = Path(path)
    size = p.stat().st_size
    if size > MAX_UPLOAD:
        raise UploadError(_("El archivo supera el máximo de 100 MB"))
    data = p.read_bytes()
    ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    headers = {"Content-Type": ctype, "Content-Length": str(size),
               "Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(p.name),
               "User-Agent": "xIRC"}
    if username:
        headers["Authorization"] = "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()
    req = urllib.request.Request(endpoint, data=data, headers=headers, method="POST")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            loc = r.headers.get("Location")
            status = r.status
    except urllib.error.HTTPError as exc:
        if exc.code in (201, 303) and exc.headers.get("Location"):
            loc, status = exc.headers.get("Location"), exc.code
        else:
            raise UploadError(_('El servidor rechazó la subida ({code} {reason})').format(code=exc.code, reason=exc.reason)) from exc
    except OSError as exc:
        raise UploadError(_('No se pudo subir el archivo: {exc}').format(exc=exc)) from exc
    if not loc:
        raise UploadError(_('El servidor no devolvió la dirección del archivo (HTTP {status})').format(status=status))
    return urllib.parse.urljoin(endpoint, loc)
