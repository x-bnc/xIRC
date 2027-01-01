"""The operating system in the CTCP VERSION reply: short, with its version, and nothing personal."""
from __future__ import annotations

import platform

from xirc.core import sysinfo


def _describe(monkeypatch, plat, **fake):
    sysinfo.system_description.cache_clear()
    monkeypatch.setattr(sysinfo.sys, "platform", plat)
    for name, value in fake.items():
        monkeypatch.setattr(platform, name, lambda v=value: v)
    try:
        return sysinfo.system_description()
    finally:
        sysinfo.system_description.cache_clear()


def test_linux_distribution_kernel_and_architecture(monkeypatch, tmp_path):
    osr = tmp_path / "os-release"
    osr.write_text('NAME="Ubuntu"\nVERSION_ID="24.04"\nPRETTY_NAME="Ubuntu 24.04.1 LTS"\n', encoding="utf-8")
    real_open = open
    monkeypatch.setattr("builtins.open", lambda path, *a, **k: real_open(osr if "os-release" in str(path) else path, *a, **k))
    got = _describe(monkeypatch, "linux", release="6.8.0-51-generic", machine="x86_64")
    assert got == "Ubuntu 24.04 (Linux 6.8, x86_64)"


def test_windows_11_is_not_called_10(monkeypatch):
    got = _describe(monkeypatch, "win32", release="10", version="10.0.26100", machine="AMD64")
    assert got == "Windows 11 (build 26100, x86_64)"
    assert _describe(monkeypatch, "win32", release="10", version="10.0.19045", machine="AMD64") == \
        "Windows 10 (build 19045, x86_64)"


def test_macos(monkeypatch):
    got = _describe(monkeypatch, "darwin", mac_ver=("15.2", ("", "", ""), "arm64"), machine="arm64")
    assert got == "macOS 15.2 (arm64)"


def test_reply_has_no_host_or_user_name():
    reply = sysinfo.version_reply("1.0.0")
    assert reply.startswith("xIRC v1.0.0 · ") and "http" not in reply      # through xBNC: xBNC adds its site
    assert platform.node() not in reply or not platform.node()
    assert sysinfo.version_reply("1.0.0", with_system=False) == "xIRC v1.0.0"
    assert sysinfo.version_reply("1.0.0", with_system=False, site="https://irc.example") == \
        "xIRC v1.0.0 - https://irc.example"


def test_web_site_is_written_once():
    """xIRC's address comes from one constant, the same one pyproject.toml publishes."""
    import re
    from pathlib import Path
    from xirc import WEBSITE
    text = (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")      # (no tomllib on Python 3.10)
    assert re.search(r'^Homepage = "([^"]+)"', text, re.M).group(1) == WEBSITE
