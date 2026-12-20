"""Developer tool: wrap user-visible string literals of the Qt interface in _() for translation.

Usage: python scripts/i18n_wrap.py src/xirc/ui/*.py src/xirc/ui/dialogs/*.py
It is idempotent (already wrapped strings are left alone) and renames throw-away
variables called "_" so they don't shadow the translation function.
"""
import ast
import re
import sys
from pathlib import Path

ARG0 = {"addAction", "addMenu", "setText", "setToolTip", "setPlaceholderText", "setWindowTitle", "setAccessibleName",
        "addItem", "addButton", "setSpecialValueText", "QLabel", "QPushButton", "QCheckBox", "QRadioButton",
        "QGroupBox", "_check", "QAction", "addRow", "setStatusTip", "insertItem"}
ARG1 = {"addTab", "getOpenFileName", "getSaveFileName", "getExistingDirectory", "getColor", "getItem"}
ARGS12 = {"question", "information", "warning", "critical", "about", "getText", "getInt", "QMessageBox",
          "showMessage"}


def name_of(func) -> str:
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def is_text(node) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and re.search(r"[A-Za-zÁ-ú]{2}", node.value) \
        and not node.value.startswith(("/", "#", "xmsg:", "http"))


def offsets(src: str):
    lines = src.splitlines(keepends=True)
    starts = [0]
    for l in lines:
        starts.append(starts[-1] + len(l))
    return lambda ln, col: starts[ln - 1] + len(lines[ln - 1].encode("utf-8")[:col].decode("utf-8"))


def process(path: Path) -> int:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    off = offsets(src)
    edits = []  # (start, end, replacement)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            n = name_of(node.func)
            if n == "_":
                continue
            idxs = []
            if n in ARG0:
                idxs = [0]
            elif n in ARG1:
                idxs = [1]
            elif n in ARGS12:
                idxs = [1, 2]
            if n == "ActionDef":
                idxs = [1]
            for i in idxs:
                if i < len(node.args) and is_text(node.args[i]):
                    a = node.args[i]
                    edits.append((off(a.lineno, a.col_offset), off(a.end_lineno, a.end_col_offset), None))
            if n == "setHorizontalHeaderLabels" and node.args and isinstance(node.args[0], ast.List):
                for a in node.args[0].elts:
                    if is_text(a):
                        edits.append((off(a.lineno, a.col_offset), off(a.end_lineno, a.end_col_offset), None))
        # throw-away "_" targets would shadow the translation function
        if isinstance(node, ast.arg) and node.arg == "_":
            s = off(node.lineno, node.col_offset)
            edits.append((s, s + 1, "_u"))
        if isinstance(node, ast.Name) and node.id == "_" and isinstance(node.ctx, (ast.Store, ast.Del)):
            s = off(node.lineno, node.col_offset)
            edits.append((s, s + 1, "_u"))
    if not edits:
        return 0
    out = src
    for start, end, rep in sorted(set(edits), key=lambda e: -e[0]):
        if rep is None:
            out = out[:start] + "_(" + out[start:end] + ")" + out[end:]
        else:
            out = out[:start] + rep + out[end:]
    parts = path.resolve().parts
    pkg = len(parts) - 1 - parts[::-1].index("xirc")      # index of the xirc package directory
    rel = "." * (len(parts) - pkg - 1)
    imp = f"from {rel}i18n import _\n"
    if imp not in out:
        m = list(re.finditer(r"^(from|import) [^\n]+\n", out, re.M))
        last_import = None
        for mm in m:
            if mm.start() < out.find("\nclass ") if "\nclass " in out else True:
                last_import = mm
        pos = last_import.end() if last_import else 0
        # place after a possible multi-line import
        while out[pos:pos + 4] == "    ":
            pos = out.index("\n", pos) + 1
        out = out[:pos] + imp + out[pos:]
    path.write_text(out, encoding="utf-8")
    return len(edits)


if __name__ == "__main__":
    total = 0
    for f in sys.argv[1:]:
        n = process(Path(f))
        total += n
        print(f"{f}: {n}")
    print("total", total)
