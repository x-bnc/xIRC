"""Help → Report a problem: what goes to GitHub, and nothing that identifies you."""
from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from xirc.ui.dialogs.report_problem import scrub, system_facts


def test_scrub_removes_what_identifies_you():
    line = ("2026-12-30 INFO xirc.core.session: connected to irc.example.org (192.0.2.7) as alice@mail.example.com "
            "password=hunter2 token: xbnc_abc 2001:db8::1")
    out = scrub(line)
    for secret in ("irc.example.org", "192.0.2.7", "alice@mail.example.com", "hunter2", "xbnc_abc", "2001:db8::1"):
        assert secret not in out, secret
    assert "xirc.core.session" in out                     # module names stay: they say where it happened


def test_report_opens_a_prefilled_issue(qtbot_like=None):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from xirc.ui.dialogs.report_problem import ReportProblemDialog
    from pathlib import Path
    win = SimpleNamespace(prefs=SimpleNamespace(update_repo="x-bnc/xIRC"),
                          paths=SimpleNamespace(app_log=Path("/nonexistent/xirc.log")))
    from PySide6.QtWidgets import QWidget
    parent = QWidget()
    parent.prefs, parent.paths = win.prefs, win.paths
    d = ReportProblemDialog(parent)
    assert not d.bb.button(d.bb.StandardButton.Ok).isEnabled()           # a title is needed
    d.title.setText("El canal no se abre")
    d.what.setPlainText("Pulso en #xirc y no pasa nada")
    url = urlparse(d.url())
    q = parse_qs(url.query)
    assert url.netloc == "github.com" and url.path == "/x-bnc/xIRC/issues/new"
    assert q["title"] == ["El canal no se abre"] and system_facts() in q["body"][0]
    assert "Log" not in q["body"][0]                                      # the log only if you add it
