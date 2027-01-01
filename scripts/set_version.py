"""Put one version everywhere it is needed, from the release tag.

The version lives in one place, ``src/xirc/__init__.py``; everything the app shows (``xIRC v1.2.0``) is built
from it. This script writes it there and into the packaging files that cannot read Python. GitHub runs it with
the tag of the release (``v1.2.0``) before building, and xirc-admin before uploading the code, so the tag, the
code and every package always say the same:

    python scripts/set_version.py v1.2.0        # or 1.2.0
    python scripts/set_version.py --check       # fails if a file does not match src/xirc/__init__.py
"""
from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?$")

# file -> (pattern with one group around the version, replacement template)
FILES: dict[str, list[tuple[str, str]]] = {
    "src/xirc/__init__.py": [(r'^__version__ = "([^"]*)"', '__version__ = "{v}"')],
    "packaging/windows/xirc.iss": [(r'#define AppVersion "([^"]*)"', '#define AppVersion "{v}"')],
    "packaging/snap/snapcraft.yaml": [(r'^version: "([^"]*)"', 'version: "{v}"')],
    "packaging/arch/PKGBUILD": [(r"^pkgver=(\S+)", "pkgver={v}")],
    "packaging/fedora/xirc.spec": [(r"^Version:(\s+)\S+", "Version:\\g<1>{v}")],
    "packaging/homebrew/xirc.rb": [(r'^  version "([^"]*)"', '  version "{v}"')],
    "packaging/winget/xBNC.xIRC.yaml": [
        (r"^PackageVersion: (\S+)", "PackageVersion: {v}"),
        (r"releases/download/v[^/]+/xIRC-[^-]+-setup\.exe", "releases/download/v{v}/xIRC-{v}-setup.exe"),
    ],
}
METAINFO = "packaging/linux/org.xbnc.xIRC.metainfo.xml"


def current() -> str:
    m = re.search(r'^__version__ = "([^"]*)"', (ROOT / "src/xirc/__init__.py").read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit("src/xirc/__init__.py has no __version__")
    return m.group(1)


def apply(version: str, check: bool = False) -> list[str]:
    """Write *version* everywhere (or, with check, list the files that say something else)."""
    wrong = []
    for rel, rules in FILES.items():
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        new = text
        for pattern, template in rules:
            new, n = re.subn(pattern, template.replace("{v}", version), new, count=1, flags=re.M)
            if n != 1:
                raise SystemExit(f"{rel}: the version line was not found ({pattern})")
        if new != text:
            wrong.append(rel)
            if not check:
                path.write_text(new, encoding="utf-8")
    # AppStream lists every release: add this one at the top if it is not there
    meta = ROOT / METAINFO
    text = meta.read_text(encoding="utf-8")
    if f'<release version="{version}"' not in text:
        wrong.append(METAINFO)
        if not check:
            meta.write_text(text.replace("<releases>", f'<releases><release version="{version}" '
                                                     f'date="{date.today().isoformat()}"/>', 1), encoding="utf-8")
    return wrong


def main(argv: list[str]) -> int:
    if argv[:1] == ["--check"]:
        wrong = apply(current(), check=True)
        if wrong:
            print("Version", current(), "is not in:", ", ".join(wrong), file=sys.stderr)
            return 1
        print("Version", current(), "everywhere")
        return 0
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    version = argv[0].removeprefix("v")
    if not VERSION_RE.match(version):
        print(f"Not a version: {argv[0]} (expected vX.Y.Z)", file=sys.stderr)
        return 2
    changed = apply(version)
    print(f"Version {version}:", ", ".join(changed) if changed else "every file already had it")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
