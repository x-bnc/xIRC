"""Regenerate every icon size from the 1024 px master (docs/branding/xirc-icon-1024.png) using Qt only."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "docs" / "branding" / "xirc-icon-1024.png"


def main(out: Path) -> None:
    app = QGuiApplication(sys.argv[:1])  # noqa: F841
    img = QImage(str(MASTER))
    if img.isNull():
        raise SystemExit(f"No se puede leer {MASTER}")
    out.mkdir(parents=True, exist_ok=True)
    for s in (16, 24, 32, 48, 64, 128, 256, 512, 1024):
        img.scaled(s, s, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(out / f"xirc-{s}.png"))
    img.scaled(256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(out / "xirc.ico"))
    if not img.save(str(out / "xirc.icns")):
        print("Aviso: este Qt no escribe ICNS; en macOS usa «iconutil» con los PNG generados")
    res = ROOT / "src" / "xirc" / "resources"
    img.scaled(512, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(res / "icon.png"))
    img.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(res / "icon-64.png"))
    print("Iconos generados en", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "packaging" / "icons")
