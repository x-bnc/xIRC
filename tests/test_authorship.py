"""The author is written once (src/xirc/__init__.py) and everything else says the same."""
from __future__ import annotations

import re
from pathlib import Path

from xirc import AUTHOR, AUTHOR_NICK, COPYRIGHT, COPYRIGHT_YEAR

ROOT = Path(__file__).parents[1]


def test_author_everywhere():
    assert AUTHOR == "Luis P. (y2k)" and AUTHOR_NICK == "y2k" and COPYRIGHT == f"© {COPYRIGHT_YEAR} {AUTHOR}"
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^authors = \[\{ name = "([^"]+)" \}\]', pyproject, re.M).group(1) == AUTHOR
    for path in ("packaging/linux/org.xbnc.xIRC.metainfo.xml", "packaging/windows/xirc.iss",
                 "packaging/winget/xBNC.xIRC.yaml", "packaging/debian/build-deb.sh", "packaging/arch/PKGBUILD",
                 "README.md", "README.es.md", "CONTRIBUTING.md", "CONTRIBUTING.es.md"):
        assert AUTHOR in (ROOT / path).read_text(encoding="utf-8"), path


def test_about_and_version_name_the_author(capsys):
    import os
    import pytest
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from xirc import app
    from xirc.ui.main_window import about_html
    html = about_html()
    # "Author: y2k" once, and the full name only in the copyright line
    assert "Autor:</b> y2k" in html and html.count(AUTHOR) == 1 and COPYRIGHT in html
    assert "GPL&#8209;3.0&#8209;or&#8209;later" in html and "suyos" not in html
    with pytest.raises(SystemExit):
        app.main(["--version"])
    assert COPYRIGHT in capsys.readouterr().out


def test_tray_icon_fills_its_space(capsys):
    """Next to the clock the desktop gives 16–24 px: the mark must use the whole width, not sit inside the app's
    tile at half the size."""
    from PySide6.QtGui import QImage                  # Qt is always installed (Pillow only for the website)
    res = ROOT / "src" / "xirc" / "resources"
    for size in (16, 22, 24, 32, 48):
        img = QImage(str(res / f"tray-{size}.png"))
        assert (img.width(), img.height()) == (size, size)
        opaque = [(x, y) for y in range(size) for x in range(size) if img.pixelColor(x, y).alpha() > 0]
        xs, ys = [x for x, _y in opaque], [y for _x, y in opaque]
        assert max(xs) + 1 - min(xs) >= size - 2, size    # edge to edge (1 px of outline each side)
        assert max(ys) + 1 - min(ys) >= size * 0.4, size
