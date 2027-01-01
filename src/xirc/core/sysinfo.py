"""A short description of the operating system for the CTCP VERSION reply, e.g. "Ubuntu 24.04 (Linux 6.8, x86_64)",
"Windows 11 (build 26100, x86_64)" or "macOS 15.2 (arm64)". It never includes the host or the user name."""
from __future__ import annotations

import functools
import platform
import re
import sys


def _machine() -> str:
    m = platform.machine().lower()
    return {"amd64": "x86_64", "aarch64": "arm64", "x64": "x86_64"}.get(m, m)


def _linux() -> tuple[str, list[str]]:
    distro = ""
    for path in ("/etc/os-release", "/usr/lib/os-release"):
        try:
            with open(path, encoding="utf-8") as fh:
                fields = dict(line.rstrip("\n").split("=", 1) for line in fh if "=" in line)
        except OSError:
            continue
        distro = " ".join(v for v in (fields.get("NAME", "").strip('"'), fields.get("VERSION_ID", "").strip('"')) if v)
        break
    kernel = re.match(r"\d+\.\d+", platform.release())
    linux = f"Linux {kernel.group(0)}" if kernel else "Linux"
    if not distro or distro.lower().startswith("linux"):
        return linux, []
    return distro, [linux]


def _windows() -> tuple[str, list[str]]:
    release, last = platform.release(), platform.version().split(".")[-1]
    build = int(last) if last.isdigit() else 0
    if release == "10" and build >= 22000:
        release = "11"                      # Windows 11 still reports itself as 10 to older APIs
    return f"Windows {release}", [f"build {build}"] if build else []


def _macos() -> tuple[str, list[str]]:
    version = platform.mac_ver()[0]
    return (f"macOS {version}" if version else "macOS"), []


@functools.lru_cache(maxsize=1)
def system_description() -> str:
    if sys.platform.startswith("linux"):
        name, details = _linux()
    elif sys.platform == "win32":
        name, details = _windows()
    elif sys.platform == "darwin":
        name, details = _macos()
    else:
        name, details = (f"{platform.system()} {platform.release()}".strip() or sys.platform), []
    if _machine():
        details.append(_machine())
    return f"{name} ({', '.join(details)})" if details else name


def version_reply(app_version: str, with_system: bool = True, site: str = "") -> str:
    """The CTCP VERSION reply: "xIRC v1.1.0 · Ubuntu 24.04 (Linux 6.8, x86_64) - https://irc.xbnc.org".
    Everything is read from the running system; *site* is left out when xBNC adds its own."""
    return (f"xIRC v{app_version.removeprefix('v')}" + (f" · {system_description()}" if with_system else "")
            + (f" - {site}" if site else ""))
