"""Terminal interface smoke test in a pseudo-terminal (POSIX only)."""
import os
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="usa pty")


def test_tui_starts_and_quits(tmp_path):
    import pty
    import select
    root = os.path.join(os.path.dirname(__file__), "..", "src")
    pid, fd = pty.fork()
    if pid == 0:  # child
        os.environ["PYTHONPATH"] = root
        os.environ["TERM"] = "xterm-256color"
        os.execv(sys.executable, [sys.executable, "-m", "xirc", "--tui", "--portable", str(tmp_path), "--no-keyring"])
    out = b""
    deadline = time.time() + 15
    sent = False
    while time.time() < deadline:
        r, _, _ = select.select([fd], [], [], 0.2)
        if r:
            try:
                out += os.read(fd, 65536)
            except OSError:
                break
        if not sent and b"/networks" in out:
            os.write(fd, b"/networks\r")
            time.sleep(0.5)
            os.write(fd, b"/quit\r")
            sent = True
        try:
            wpid, status = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            break
        if wpid:
            break
    else:
        os.kill(pid, 9)
        pytest.fail("la TUI no terminó")
    text = out.decode("utf-8", "replace")
    assert "AfterNET" in text  # /networks listed the default networks (in alphabetical order)
