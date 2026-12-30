"""Check that every relative link in the Markdown documentation points to an existing file.

    python scripts/check_links.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\(([^)\s]+)\)")


def broken() -> list[str]:
    out = []
    files = list(ROOT.glob("*.md")) + list((ROOT / "docs").rglob("*.md")) + list((ROOT / "plugins-catalog").glob("*.md"))
    for md in files:
        text = re.sub(r"```.*?```", "", md.read_text(encoding="utf-8"), flags=re.S)
        for target in LINK.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path = target.split("#", 1)[0]
            if path and not (md.parent / path).exists():
                out.append(f"{md.relative_to(ROOT)}: {target}")
    return out


if __name__ == "__main__":
    bad = broken()
    print("\n".join(bad) if bad else "All documentation links are valid")
    sys.exit(1 if bad else 0)
