"""Build a plugin catalog index.json from a folder of plugins.

    python scripts/build_catalog.py examples/plugins https://raw.githubusercontent.com/x-bnc/xirc-plugins/main/ > index.json

Reads each plugin's name, version, description and permissions, computes its sha256 and writes
the catalog to stdout. Publish index.json next to the plugin files.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from xirc.core.plugin_catalog import declared_permissions  # noqa: E402

LANG = {".py": "python", ".lua": "lua", ".js": "javascript"}


def meta(text: str, key: str) -> str:
    for pat in (rf"__plugin_{key}__\s*=\s*[\"'](.*?)[\"']", rf"\b{key}\s*[=:]\s*[\"'](.*?)[\"']"):
        m = re.search(pat, text)
        if m:
            return m.group(1)
    return ""


def main() -> None:
    folder, base = Path(sys.argv[1]), sys.argv[2].rstrip("/") + "/"
    plugins = []
    for p in sorted(folder.iterdir()):
        if p.suffix not in LANG or p.name.startswith("_"):
            continue
        text = p.read_text(encoding="utf-8")
        plugins.append({"id": p.stem, "name": meta(text, "name") or p.stem, "version": meta(text, "version"),
                        "description": meta(text, "description"), "language": LANG[p.suffix], "file": p.name,
                        "url": base + p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                        "permissions": declared_permissions(p) or [], "api": 1})
    json.dump({"catalog": 1, "plugins": plugins}, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
