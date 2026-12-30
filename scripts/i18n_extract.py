"""Collect every _("…") string into src/xirc/locales/template.json and update existing catalogs.

New strings are added with an empty translation (shown in Spanish until translated);
strings no longer used are removed.
"""
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "xirc"
LOC = ROOT / "locales"


def collect() -> list[str]:
    found = []
    for p in sorted(ROOT.rglob("*.py")):
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_", "N_") and node.args \
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                found.append(node.args[0].value)
    return sorted(set(found))


if __name__ == "__main__":
    strings = collect()
    LOC.mkdir(exist_ok=True)
    (LOC / "template.json").write_text(json.dumps({s: "" for s in strings}, ensure_ascii=False, indent=1) + "\n",
                                       encoding="utf-8")
    for cat in LOC.glob("*.json"):
        if cat.stem == "template":
            continue
        data = json.loads(cat.read_text(encoding="utf-8"))
        merged = {s: data.get(s, "") for s in strings}
        cat.write_text(json.dumps(merged, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        missing = sum(1 for v in merged.values() if not v)
        print(f"{cat.name}: {len(merged) - missing}/{len(merged)} traducidas")
    print(len(strings), "textos")
