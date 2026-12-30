"""Performance benchmarks (run: QT_QPA_PLATFORM=offscreen python scripts/benchmark.py)."""
import os
import resource
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def timed(label, fn, n):
    t = time.perf_counter()
    fn()
    dt = time.perf_counter() - t
    print(f"{label:<58} {n / dt:>12,.0f} /s   ({dt:.2f} s)")
    return n / dt


def main():
    from xirc.protocol.message import Message
    from xirc.core.transport import LineReader
    from xirc.storage.history import HistoryStore
    line = "@time=2026-01-01T00:00:00.000Z;msgid=abc :nick!user@host.example PRIVMSG #xirc :hola qué tal 🚀 esto es una prueba"
    N = 200_000
    timed("Análisis de líneas IRC (Message.parse)", lambda: [Message.parse(line) for _ in range(N)], N)
    data = ((line + "\r\n").encode()) * 1000
    r = LineReader()
    timed("Troceado de flujo de red (LineReader, líneas)", lambda: [r.feed(data[i:i + 4096]) for _ in range(20)
                                                                for i in range(0, len(data), 4096)], 20_000)
    tmp = Path(tempfile.mkdtemp())
    h = HistoryStore(tmp / "h.sqlite3")
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    M = 50_000
    timed("Inserción en el historial SQLite (mensajes)",
          lambda: [h.add("n", "Net", "#c", "#c", t0 + timedelta(seconds=i), "privmsg", f"u{i % 50}",
                         f"mensaje {i} sobre canción y xbnc", msgid=f"m{i}") for i in range(M)], M)
    t = time.perf_counter()
    for _ in range(100):
        h.search("cancion xbnc")
    print(f"{'Búsqueda de texto completo en 50.000 mensajes (media)':<58} {(time.perf_counter() - t) * 10:>10.1f} ms")

    from PySide6.QtWidgets import QApplication
    from xirc.config.settings import Preferences
    from xirc.core import events as ev
    from xirc.ui.buffers import Buffer, new_document
    from xirc.ui.render import render_line
    from xirc.ui.theme import colors_for
    app = QApplication([])  # noqa: F841
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QFont, QImage, QTextDocument
    from urllib.parse import quote
    colors = colors_for("dark")
    avatar = QImage(80, 56, QImage.Format_ARGB32_Premultiplied)
    avatar.fill(0)
    for style, key, pics, L in (("compacto (por defecto)", "compact", False, 20_000),
                                ("clásico", "classic", False, 20_000),
                                ("moderno", "modern", False, 20_000),
                                ("moderno con fotos de perfil", "modern", True, 8_000)):
        prefs = Preferences()
        prefs.message_style = key
        prefs.show_avatars = pics
        buf = Buffer("n", "#c", "#c", ev.BufferKind.CHANNEL, new_document(None, QFont("monospace"), 5000))
        for i in range(30):
            buf.document.addResource(QTextDocument.ImageResource, QUrl("avatar:" + quote(f"u{i}")), avatar)

        def render():
            for i in range(L):
                buf.append_html(render_line(kind="privmsg", text=f"\x02hola\x02 {i} https://xbnc.org",
                                            nick=f"u{i % 30}", prefix="@", time=t0, self_msg=False, highlight=False,
                                            history=False, prefs=prefs, colors=colors, grouped=i % 3 != 0))
        timed(f"Render y añadido al chat, estilo {style} (líneas)", render, L)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(f"{'Memoria máxima del proceso de prueba':<58} {rss / 1024:>10.0f} MB")


if __name__ == "__main__":
    main()
