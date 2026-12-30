"""Profile pictures (IRCv3 metadata, the registered "avatar" key).

Pictures are downloaded only when you turn them on (*Preferences → Chat*), only over https with the
certificate verified, at most MAX_BYTES and MAX_SIDE pixels on each side, and drawn as a small circle.
Downloading a picture tells its server your IP address, as opening any image does."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QImage, QImageReader, QPainter, QPainterPath

from .previews import _open

MAX_BYTES = 512 * 1024          # a profile picture needs far less
MAX_SIDE = 2048                 # pixels; larger pictures are not decoded
FETCH_SIZE = 64                 # the {size} the URL is asked for (2x the circle, for sharp screens)


def picture_url(url: str, size: int = FETCH_SIZE) -> str:
    """The URL to download: {size} replaced, as the IRCv3 registry describes."""
    return url.replace("{size}", str(size))


def decode(data: bytes) -> QImage | None:
    """The picture in *data*, or None when it is not an image or is too large to decode safely."""
    buf = QBuffer()
    buf.setData(QByteArray(data))
    buf.open(QIODevice.ReadOnly)
    reader = QImageReader(buf)
    size = reader.size()
    if not size.isValid() or size.width() > MAX_SIDE or size.height() > MAX_SIDE:
        return None
    img = reader.read()
    return None if img.isNull() else img


def circle(img: QImage, diameter: int, width: int, scale: int = 2) -> QImage:
    """The picture cropped to a circle of *diameter* px, on a transparent strip *width* px wide
    (the gap to the right of the circle is the space before the nick, as for the initials)."""
    d = diameter * scale
    side = min(img.width(), img.height())
    square = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
    square = square.scaled(QSize(d, d), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    out = QImage(width * scale, d, QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    path = QPainterPath()
    path.addEllipse(QRectF(0, 0, d, d))
    p.setClipPath(path)
    p.drawImage(0, 0, square)
    p.end()
    return out


def fetch(url: str) -> QImage | None:
    """Download and decode one picture; None if it is not an https image within the limits."""
    if not url.lower().startswith("https://"):
        return None
    try:
        data, ctype, final = _open(picture_url(url), MAX_BYTES)
    except (OSError, ValueError):
        return None
    if len(data) > MAX_BYTES or not final.lower().startswith("https://"):
        return None
    if ctype and not ctype.lower().startswith("image/"):
        return None
    return decode(data)


class AvatarFetcher(QObject):
    """Downloads pictures in the background; each URL once per session."""
    ready = Signal(str, object)          # url, QImage | None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="xirc-avatar")
        self.done: dict[str, QImage | None] = {}
        self.pending: set[str] = set()

    def request(self, url: str) -> None:
        if url in self.done or url in self.pending:
            return
        self.pending.add(url)

        def work():
            img = fetch(url)
            self.ready.emit(url, img)
        self.pool.submit(work)

    def finished(self, url: str, img) -> None:
        self.pending.discard(url)
        self.done[url] = img

    def shutdown(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)
