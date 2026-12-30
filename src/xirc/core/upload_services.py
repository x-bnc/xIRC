"""Upload to a file-hosting service configured by the user (HTTP multipart POST).

Many simple hosting services and self-hosted tools (pastebins, 0x0-style hosts,
Nextcloud/Pingvin-style APIs, custom scripts) accept a multipart POST and answer
with the URL of the file, either as plain text, in a JSON field or in the Location
header. Each service is described by:

    name      shown in the upload menu
    url       https endpoint
    field     multipart field name for the file (default "file")
    response  "text" (first URL in the body), "location" (Location header) or
              "json:<key.path>" (e.g. "json:data.url")
    header    optional authentication header name (e.g. "Authorization"); its value
              (the token) is stored in the system keyring, never in the config file.
"""
from __future__ import annotations

import json
import mimetypes
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .filehost import MAX_UPLOAD, UploadError
from ..i18n import _

URL_IN_TEXT = re.compile(r"https?://\S+")
RESPONSE_MODES = ("text", "location", "json")


@dataclass
class UploadService:
    name: str
    url: str
    field: str = "file"
    response: str = "text"
    header: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "UploadService":
        return cls(name=str(d.get("name", "")).strip(), url=str(d.get("url", "")).strip(),
                   field=str(d.get("field", "file")).strip() or "file",
                   response=str(d.get("response", "text")).strip() or "text",
                   header=str(d.get("header", "")).strip())

    def to_dict(self) -> dict:
        return {"name": self.name, "url": self.url, "field": self.field, "response": self.response,
                "header": self.header}

    def validate(self) -> str:
        if not self.name:
            return _("Falta el nombre del servicio")
        parts = urllib.parse.urlsplit(self.url)
        if parts.scheme != "https" or not parts.hostname:
            return _("La dirección debe empezar por https://")
        if not re.fullmatch(r"[A-Za-z0-9_.\-\[\]]+", self.field):
            return _("El nombre del campo no es válido")
        mode = self.response.split(":", 1)[0]
        if mode not in RESPONSE_MODES or (mode == "json" and ":" not in self.response):
            return _("Respuesta: usa text, location o json:clave")
        if self.header and not re.fullmatch(r"[A-Za-z0-9\-]+", self.header):
            return _("El nombre de la cabecera no es válido")
        return ""


def _multipart(field: str, path: Path) -> tuple[bytes, str]:
    boundary = "xirc" + secrets.token_hex(12)
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    fname = path.name.replace('"', "_").replace("\r", "").replace("\n", "")
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{fname}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n").encode()
    return head + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode(), boundary


def _json_get(data, path: str):
    for part in path.split("."):
        if isinstance(data, list) and part.isdigit():
            data = data[int(part)]
        elif isinstance(data, dict):
            data = data[part]
        else:
            raise KeyError(part)
    return data


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def upload(service: UploadService, path: Path, token: str = "", timeout: float = 120, *,
           allow_http_for_tests: bool = False) -> str:
    err = service.validate()
    if err and not (allow_http_for_tests and service.url.startswith("http://127.0.0.1")):
        raise UploadError(err)
    p = Path(path)
    if p.stat().st_size > MAX_UPLOAD:
        raise UploadError(_("El archivo supera el máximo de 100 MB"))
    body, boundary = _multipart(service.field, p)
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}", "User-Agent": "xIRC",
               "Content-Length": str(len(body))}
    if service.header and token:
        headers[service.header] = token
    req = urllib.request.Request(service.url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            status, loc, text = r.status, r.headers.get("Location"), r.read(1024 * 1024).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (301, 302, 303) and exc.headers.get("Location"):
            status, loc, text = exc.code, exc.headers.get("Location"), ""
        else:
            raise UploadError(_('El servicio rechazó la subida ({code} {reason})').format(code=exc.code, reason=exc.reason)) from exc
    except OSError as exc:
        raise UploadError(_('No se pudo subir el archivo: {exc}').format(exc=exc)) from exc
    mode, _sep, key = service.response.partition(":")
    if mode == "location":
        if not loc:
            raise UploadError(_('El servicio no devolvió la dirección del archivo (HTTP {status})').format(status=status))
        return urllib.parse.urljoin(service.url, loc)
    if mode == "json":
        try:
            url = str(_json_get(json.loads(text), key))
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise UploadError(_('La respuesta del servicio no contiene «{key}»').format(key=key)) from exc
    else:
        m = URL_IN_TEXT.search(text)
        if not m:
            raise UploadError(_("La respuesta del servicio no contiene ninguna dirección"))
        url = m.group(0)
    if not url.startswith(("https://", "http://")):
        raise UploadError(_("La respuesta del servicio no es una dirección web"))
    return url
