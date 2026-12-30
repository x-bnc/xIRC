"""Developer tool: make user-visible Spanish texts translatable, including f-strings.

    python scripts/i18n_fstrings.py [--dry-run] FILE...

A plain literal becomes ``_("…")``; an f-string becomes ``_("… {name} …").format(name=expr)`` so translators
see whole sentences. Docstrings, logging calls, dictionary keys, comparisons and texts already inside _()/N_()
are left alone. Review the diff afterwards: the tool cannot know whether a text is data or interface.
"""
import ast
import re
import sys
from pathlib import Path

SPANISH = re.compile(r"\b(el|la|los|las|de|del|con|para|una|un|no|se|en|que|por|está|hay|sin|tu|su|y|ha|al|"
                     r"es|son|ya|lo|le|te|me|mi|todos|ningún|ninguna)\b|[áéíóúñ¿¡]", re.I)
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical"}


def offsets(src: str):
    lines = src.splitlines(keepends=True)
    starts = [0]
    for l in lines:
        starts.append(starts[-1] + len(l))
    return lambda ln, col: starts[ln - 1] + len(lines[ln - 1].encode("utf-8")[:col].decode("utf-8"))


def text_of(node) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value for v in node.values if isinstance(v, ast.Constant))
    return None


def wanted(node, parent, grand) -> bool:
    t = text_of(node)
    if t is None or len(t.strip()) < 3 or not re.search(r"[A-Za-zÁ-ú]{2}", t) or not SPANISH.search(t):
        return False
    if isinstance(parent, ast.Expr):                       # docstring / bare string
        return False
    if isinstance(node, ast.Constant) and isinstance(parent, (ast.JoinedStr, ast.FormattedValue)):
        return False
    if isinstance(parent, ast.Call):
        f = parent.func
        if isinstance(f, ast.Name) and f.id in ("_", "N_"):
            return False
        if isinstance(f, ast.Attribute) and f.attr in LOG_METHODS and isinstance(f.value, ast.Name) \
                and f.value.id in ("log", "logging", "logger"):
            return False
        if isinstance(f, ast.Attribute) and f.attr in ("startswith", "endswith", "split", "replace", "get", "pop"):
            return False
    if isinstance(parent, ast.Call) and isinstance(parent.func, ast.Attribute) and parent.func.attr == "format" \
            and parent.func.value is node:
        return False
    if isinstance(parent, (ast.Compare, ast.Subscript)):
        return False
    if isinstance(parent, ast.Dict) and node in parent.keys:
        return False
    if isinstance(parent, ast.keyword) and parent.arg in ("kind", "key", "name_key"):
        return False
    return True


def key_for(expr: ast.AST, used: dict[str, str], src_expr: str) -> str:
    if isinstance(expr, ast.Name):
        base = expr.id
    elif isinstance(expr, ast.Attribute):
        base = expr.attr
    elif isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id == "len" and expr.args:
        inner = expr.args[0]
        base = "n_" + (inner.id if isinstance(inner, ast.Name) else getattr(inner, "attr", "items"))
    else:
        base = "x"
    base = base.strip("_") or "x"
    key, i = base, 2
    while key in used and used[key] != src_expr:
        key = f"{base}{i}"
        i += 1
    used[key] = src_expr
    return key


def convert(node: ast.JoinedStr, src: str) -> str:
    tpl, used = [], {}
    for v in node.values:
        if isinstance(v, ast.Constant):
            tpl.append(v.value.replace("{", "{{").replace("}", "}}"))
        else:
            e = ast.get_source_segment(src, v.value)
            k = key_for(v.value, used, e)
            conv = {-1: "", 115: "!s", 114: "!r", 97: "!a"}[v.conversion]
            spec = ""
            if v.format_spec is not None:
                spec = ":" + "".join(x.value for x in v.format_spec.values if isinstance(x, ast.Constant))
            tpl.append("{" + k + conv + spec + "}")
    args = ", ".join(f"{k}={e}" for k, e in used.items())
    return f"_({''.join(tpl)!r}).format({args})"


def process(path: Path, dry: bool) -> int:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    parents = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parents[c] = n
    off = offsets(src)
    edits = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Constant, ast.JoinedStr)):
            continue
        parent = parents.get(node)
        if not wanted(node, parent, parents.get(parent)):
            continue
        q, in_function = node, False
        while q in parents:
            q = parents[q]
            if isinstance(q, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                in_function = True
                break
        if not in_function:     # module-level texts are evaluated at import: mark them with N_() by hand
            continue
        s, e = off(node.lineno, node.col_offset), off(node.end_lineno, node.end_col_offset)
        if isinstance(node, ast.JoinedStr):
            if not any(isinstance(v, ast.FormattedValue) for v in node.values):
                rep = f"_({text_of(node)!r})"
            else:
                rep = convert(node, src)
        else:
            rep = f"_({src[s:e]})"
        edits.append((s, e, rep, node.lineno))
    # outermost only (an f-string inside a converted f-string is handled by its parent)
    edits.sort()
    kept = []
    for ed in edits:
        if kept and ed[0] < kept[-1][1]:
            continue
        kept.append(ed)
    out = src
    for s, e, rep, ln in sorted(kept, key=lambda x: -x[0]):
        if dry:
            print(f"{path}:{ln}: {rep[:140]}")
        out = out[:s] + rep + out[e:]
    if kept and not dry:
        if not re.search(r"^from \.+i18n import .*\b_\b", out, re.M):
            parts = path.resolve().parts
            pkg = len(parts) - 1 - parts[::-1].index("xirc")
            rel = "." * (len(parts) - pkg - 1)
            m = list(re.finditer(r"^(from|import) [^\n]+\n(    [^\n]+\n)*", out, re.M))
            top = [mm for mm in m if not out[:mm.start()].count("\ndef ") and not out[:mm.start()].count("\nclass ")]
            pos = top[-1].end() if top else 0
            out = out[:pos] + f"from {rel}i18n import _\n" + out[pos:]
        ast.parse(out)
        path.write_text(out, encoding="utf-8")
    return len(kept)


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    total = 0
    for f in [a for a in sys.argv[1:] if a != "--dry-run"]:
        total += process(Path(f), dry)
    print("total", total)
