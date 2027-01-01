"""Link and image previews.

Fetched in a small thread pool with strict limits (HTTPS/HTTP only, size cap,
timeout, no cookies). By default previews are only loaded when the user clicks
"vista previa" so posting a link cannot reveal your IP address to its owner.
"""
from __future__ import annotations

import html
import ipaddress
import re
import socket
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QImage

from .. import __version__
from ..i18n import _

IMAGE_EXT = re.compile(r"\.(png|jpe?g|gif|webp|bmp)(\?.*)?$", re.I)
VIDEO_EXT = re.compile(r"\.(mp4|webm|mkv|mov|m4v|ogv|avi)(\?.*)?$", re.I)
HTML_LIMIT = 512 * 1024
TIMEOUT = 8


@dataclass
class Preview:
    url: str
    title: str = ""
    description: str = ""
    site: str = ""
    image: QImage | None = None
    error: str = ""
    video: str = ""        # page or file to open in the browser / system player


def check_public_url(url: str) -> None:
    """A preview only reads pages on the public internet: never this computer, the local network or other
    private addresses, so a link cannot make xIRC open your router's page or a local service."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(_("Solo se admiten enlaces http(s)"))
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80),
                                   type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise ValueError(_("No se encuentra el servidor del enlace")) from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%", 1)[0])
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise ValueError(_("El enlace apunta a una dirección privada o local: no se carga su vista previa"))


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    """Every redirect is checked like the first address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_CheckedRedirect)     # no cookie processor: previews send no cookies


def _open(url: str, limit: int) -> tuple[bytes, str, str]:
    check_public_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": f"Mozilla/5.0 (compatible; xIRC/{__version__}; link preview)",
                                               "Accept": "text/html,image/*;q=0.9,*/*;q=0.5"})
    # Scheme and address checked above; redirects by _CheckedRedirect.
    with _OPENER.open(req, timeout=TIMEOUT) as r:  # nosec B310
        final = r.geturl()
        if urllib.parse.urlsplit(final).scheme not in ("http", "https"):
            raise ValueError(_("Redirección no permitida"))
        ctype = r.headers.get("Content-Type", "")
        return r.read(limit + 1)[:limit + 1], ctype, final


def _meta(doc: str, *names: str) -> str:
    for n in names:
        m = re.search(r'<meta[^>]+(?:property|name)=["\']' + re.escape(n) + r'["\'][^>]*content=["\']([^"\']*)', doc, re.I) \
            or re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']' + re.escape(n), doc, re.I)
        if m:
            return html.unescape(m.group(1)).strip()
    return ""


def _image(data: bytes, max_w: int = 360, max_h: int = 220) -> QImage | None:
    img = QImage()
    if not img.loadFromData(data):
        return None
    if img.width() > max_w or img.height() > max_h:
        img = img.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img


def fetch_preview(url: str, max_bytes: int, with_images: bool = True) -> Preview:
    p = Preview(url, site=urllib.parse.urlsplit(url).hostname or "")
    try:
        if VIDEO_EXT.search(urllib.parse.urlsplit(url).path):
            # direct video file: nothing is downloaded; it opens in the system player
            p.title = urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]) or _("Vídeo")
            p.description = _("Vídeo")
            p.video = url
            return p
        if IMAGE_EXT.search(urllib.parse.urlsplit(url).path):
            if not with_images:
                p.title = _("Imagen")
                return p
            data, ctype, _u = _open(url, max_bytes)
            if len(data) > max_bytes:
                p.error = _("imagen demasiado grande")
                return p
            p.image = _image(data)
            p.title = _("Imagen")
            return p
        data, ctype, final = _open(url, HTML_LIMIT)
        if ctype.startswith("image/"):
            if with_images and len(data) <= max_bytes:
                p.image = _image(data)
            p.title = _("Imagen")
            return p
        if ctype.startswith("video/"):
            p.title, p.description, p.video = (urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1] or _("Vídeo"),
                                               _("Vídeo"), url)
            return p
        if "html" not in ctype:
            p.title = ctype.split(";")[0] or _("Archivo")
            return p
        charset = re.search(r"charset=([\w-]+)", ctype)
        doc = data.decode(charset.group(1) if charset else "utf-8", errors="replace")
        p.title = _meta(doc, "og:title", "twitter:title")
        if not p.title:
            m = re.search(r"<title[^>]*>(.*?)</title>", doc, re.I | re.S)
            p.title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
        p.description = _meta(doc, "og:description", "description", "twitter:description")[:300]
        site = _meta(doc, "og:site_name")
        if site:
            p.site = site
        if (_meta(doc, "og:type").startswith("video") or _meta(doc, "og:video", "og:video:url", "og:video:secure_url")
                or _meta(doc, "twitter:player")):
            p.video = url           # the page itself (YouTube, Vimeo, PeerTube...): its player opens in the browser
        img = _meta(doc, "og:image", "twitter:image")
        if img and with_images:
            img = urllib.parse.urljoin(final, img)
            try:
                idata, _ct, _u = _open(img, max_bytes)
                if len(idata) <= max_bytes:
                    p.image = _image(idata, 320, 180) if p.video else _image(idata, 160, 120)
                    if p.image is not None and p.video:
                        p.image = play_overlay(p.image)
            except (OSError, ValueError):
                pass
    except (OSError, ValueError) as exc:
        p.error = str(exc)
    return p


def play_overlay(img: QImage) -> QImage:
    """Thumbnail with a round "play" button in the middle."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QPainter, QPolygonF
    out = img.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    d = max(28, min(out.width(), out.height()) // 3)
    cx, cy = out.width() / 2, out.height() / 2
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 150))
    p.drawEllipse(QPointF(cx, cy), d / 2, d / 2)
    p.setBrush(QColor("#ffffff"))
    s = d * 0.22
    p.drawPolygon(QPolygonF([QPointF(cx - s * 0.8, cy - s), QPointF(cx - s * 0.8, cy + s), QPointF(cx + s * 1.1, cy)]))
    p.end()
    return out


class PreviewFetcher(QObject):
    ready = Signal(object, object)   # context, Preview

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="xirc-preview")
        self.cache: dict[str, Preview] = {}

    def request(self, url: str, context, max_kb: int, with_images: bool) -> None:
        if url in self.cache:
            self.ready.emit(context, self.cache[url])
            return

        def work():
            p = fetch_preview(url, max_kb * 1024, with_images)
            self.cache[url] = p
            self.ready.emit(context, p)
        self.pool.submit(work)

    def shutdown(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)
