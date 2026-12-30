"""xIRC scripting: a mIRC-style scripting language (aliases, events, variables).

Supported (subset of mIRC scripting, see docs/SCRIPTING.md):

    ; comment
    alias saluda {
      if ($1 == $null) { echo -a Uso: /saluda nick | return }
      var %n = $1
      msg $chan ¡Hola %n $+ !
    }
    /j join #$$1                      (aliases-file style one-liners)
    on *:TEXT:!hora*:#:{ msg $chan Son las $time }
    on *:JOIN:#xirc:{ notice $nick Bienvenido a $chan }
    on *:CONNECT:{ join #xirc }

Statements: if/elseif/else, while, var, set, unset, inc, dec, return, halt,
echo, timer, plus every xIRC command (msg, join, mode, ...). Identifiers:
$1 $2- $$1 $0 $nick $chan $me $network ... and $calc() $iif() $len() $gettok() ...
Aliases can be used as identifiers: $suma(2,3) calls "alias suma" and uses its return value.
"""
from __future__ import annotations

import ast
import json
import logging
import math
import operator
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from ..protocol import formatting
from ..i18n import _

if TYPE_CHECKING:  # pragma: no cover
    from .manager import Manager
    from .session import Session

log = logging.getLogger(__name__)

MAX_STEPS = 200_000
MAX_DEPTH = 40
EVENTS = ("TEXT", "ACTION", "NOTICE", "JOIN", "PART", "QUIT", "KICK", "NICK", "INVITE", "TOPIC", "CONNECT",
          "DISCONNECT", "OPEN", "START")


class ScriptError(Exception):
    pass


class Halt(Exception):
    pass


class Return(Exception):
    def __init__(self, value: str):
        self.value = value


# ------------------------------------------------------------------ parsing
@dataclass
class Alias:
    name: str
    body: str
    source: str
    line: int
    local: bool = False


@dataclass
class EventHandler:
    event: str
    level: str
    match: str
    target: str
    body: str
    source: str
    line: int


@dataclass
class Script:
    aliases: dict[str, Alias] = field(default_factory=dict)
    events: list[EventHandler] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _strip_comment(line: str) -> str:
    s = line.strip()
    if s.startswith(";") or s.startswith("//") and not s.startswith("///") and s[2:3] == " ":
        return ""
    return line


def _collect_definitions(text: str) -> list[tuple[int, str]]:
    """Group the source into top-level definitions (a header plus its {} block)."""
    defs: list[tuple[int, str]] = []
    cur: list[str] = []
    depth = 0
    start = 0
    in_comment = False
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        stripped = line.strip()
        if in_comment:
            if stripped.endswith("*/"):
                in_comment = False
            continue
        if stripped.startswith("/*"):
            in_comment = not stripped.endswith("*/") or stripped == "/*"
            continue
        if depth == 0 and (not stripped or stripped.startswith(";")):
            continue
        if depth == 0:
            start = no
            cur = []
        cur.append(line)
        depth += _brace_delta(line)
        if depth < 0:
            raise ScriptError(_('línea {no}: llave «}}» sin abrir').format(no=no))
        if depth == 0:
            defs.append((start, "\n".join(cur)))
    if depth != 0:
        raise ScriptError(_('línea {start}: falta cerrar una llave «}}»').format(start=start))
    return defs


def _brace_delta(line: str) -> int:
    """Braces only count as separate words (mIRC rule): "{", "}", or a header ending in ":{"."""
    d = 0
    for tok in line.split():
        if tok == "{" or tok.endswith(":{"):
            d += 1
        elif tok == "}":
            d -= 1
        elif tok == "}{":
            pass
    return d


def _block_body(text: str) -> str:
    """'{ a | b }' -> 'a | b' (multi-line kept)."""
    t = text.strip()
    if t.startswith("{") and t.endswith("}"):
        return t[1:-1].strip()
    return t


def parse_script(text: str, source: str = "") -> Script:
    sc = Script()
    try:
        defs = _collect_definitions(text)
    except ScriptError as exc:
        sc.errors.append(f"{source}: {exc}")
        return sc
    for line_no, d in defs:
        header = d.strip()
        try:
            if re.match(r"(?i)^on\s+", header):
                sc.events.append(_parse_event(header, source, line_no))
            else:
                a = _parse_alias(header, source, line_no)
                sc.aliases[a.name] = a
        except ScriptError as exc:
            sc.errors.append(f"{source}:{line_no}: {exc}")
    return sc


def _parse_alias(header: str, source: str, line: int) -> Alias:
    m = re.match(r"(?is)^(?:alias\s+(-l\s+)?)?/?([A-Za-z0-9_\-.]+)\s*(.*)$", header)
    if not m:
        raise ScriptError(_("definición no reconocida (se esperaba «alias nombre …» u «on …»)"))
    name = m.group(2).lower()
    body = _block_body(m.group(3))
    if not body:
        raise ScriptError(_('el alias {name} está vacío').format(name=name))
    return Alias(name, body, source, line, bool(m.group(1)))


def _parse_event(header: str, source: str, line: int) -> EventHandler:
    rest = re.sub(r"(?i)^on\s+", "", header, count=1)
    level, _u, rest = rest.partition(":")
    event, _u, rest = rest.partition(":")
    event = event.upper().strip()
    if event not in EVENTS:
        raise ScriptError(_('evento desconocido «{event}» (admitidos: {x})').format(event=event, x=', '.join(EVENTS)))
    match, target = "*", "*"
    if event in ("TEXT", "ACTION", "NOTICE"):
        match, _u, rest = rest.partition(":")
        target, _u, rest = rest.partition(":")
    elif event in ("JOIN", "PART", "KICK", "INVITE", "TOPIC"):
        target, _u, rest = rest.partition(":")
    body = _block_body(rest)
    if not body:
        raise ScriptError(_('el evento {event} no tiene comandos').format(event=event))
    return EventHandler(event, level.strip(), match or "*", target or "*", body, source, line)


def split_statements(body: str) -> list[str]:
    """Split a block into statements at newlines and top-level '|' (outside {} blocks)."""
    out, cur, depth = [], [], 0
    lines = body.split("\n")
    for li, line in enumerate(lines):
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "{" and (i == 0 or line[i - 1] in " \t)"):
                depth += 1
            elif ch == "}" and (i == 0 or line[i - 1] in " \t") and depth > 0:
                depth -= 1
            if ch == "|" and depth == 0 and (i == 0 or line[i - 1] == " ") and (i + 1 == len(line) or line[i + 1] == " "):
                out.append("".join(cur).strip())
                cur = []
                i += 1
                continue
            cur.append(ch)
            i += 1
        if depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append("\n")
    if cur and "".join(cur).strip():
        out.append("".join(cur).strip())
    return [s for s in out if s and not s.startswith(";")]


def wildmatch(pattern: str, text: str) -> bool:
    rx = "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in pattern)
    return re.fullmatch(rx, text, re.IGNORECASE | re.DOTALL) is not None


# ------------------------------------------------------------- arithmetic
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Mod: operator.mod, ast.Pow: operator.pow, ast.FloorDiv: operator.floordiv,
        ast.USub: operator.neg, ast.UAdd: operator.pos}


def safe_calc(expr: str) -> str:
    expr = expr.replace("^", "**")
    if len(expr) > 200:
        raise ScriptError(_("expresión demasiado larga"))

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            a, b = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(b) > 100:
                raise ScriptError(_("exponente demasiado grande"))
            return _OPS[type(node.op)](a, b)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise ScriptError(_("expresión no válida en $calc"))
    try:
        v = ev(ast.parse(expr.strip() or "0", mode="eval"))
    except ZeroDivisionError:
        return "0"
    except (SyntaxError, TypeError, ValueError) as exc:
        raise ScriptError(_('$calc no válido: {expr}').format(expr=expr)) from exc
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return f"{v:.6f}".rstrip("0").rstrip(".")
    return str(v)


def _num(v: str) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ engine
@dataclass
class Frame:
    session: "Session | None"
    key: str
    params: list[str]
    vars: dict[str, str] = field(default_factory=dict)
    event: dict[str, str] = field(default_factory=dict)
    alias: str = ""
    isid: bool = False


class ScriptEngine:
    def __init__(self, manager: "Manager", directory: Path | None):
        self.manager = manager
        self.directory = directory
        self.aliases: dict[str, Alias] = {}
        self.events: list[EventHandler] = []
        self.errors: list[str] = []
        self.globals: dict[str, str] = {}
        self.timers: dict[str, object] = {}
        self._steps = 0
        self._depth = 0
        self._vars_dirty = False
        self.output: Callable[[str, str, str], None] | None = None  # (network_id, key, text) for tests
        self._load_vars()

    # ------------------------------------------------------------- files
    @property
    def vars_path(self) -> Path | None:
        return self.directory / "variables.json" if self.directory else None

    def _load_vars(self) -> None:
        p = self.vars_path
        if p and p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    self.globals = {str(k): str(v) for k, v in d.items()}
            except (OSError, json.JSONDecodeError):
                pass

    def _save_vars(self) -> None:
        p = self.vars_path
        if p:
            from ..config.settings import write_json_atomic
            try:
                write_json_atomic(p, self.globals)
            except OSError as exc:
                log.error("No se pudieron guardar las variables de script: %s", exc)

    def script_files(self) -> list[Path]:
        if not self.directory or not self.directory.is_dir():
            return []
        return sorted(list(self.directory.glob("*.xrc")) + list(self.directory.glob("*.mrc")))

    def ensure_default(self) -> None:
        if not self.directory:
            return
        self.directory.mkdir(parents=True, exist_ok=True)
        default = self.directory / "aliases.xrc"
        if not default.exists():
            default.write_text(DEFAULT_SCRIPT, encoding="utf-8")

    def reload(self, extra_aliases: dict[str, str] | None = None) -> list[str]:
        """(Re)load every script file. Returns the list of errors."""
        self.aliases, self.events, self.errors = {}, [], []
        for name, body in (extra_aliases or {}).items():
            self.aliases[name.lower()] = Alias(name.lower(), body, "preferencias", 0)
        for p in self.script_files():
            try:
                text = p.read_text(encoding="utf-8")
            except OSError as exc:
                self.errors.append(f"{p.name}: {exc}")
                continue
            sc = parse_script(text, p.name)
            self.aliases.update(sc.aliases)
            self.events.extend(sc.events)
            self.errors.extend(sc.errors)
        return self.errors

    def load_text(self, text: str, source: str = "test") -> list[str]:
        sc = parse_script(text, source)
        self.aliases.update(sc.aliases)
        self.events.extend(sc.events)
        self.errors.extend(sc.errors)
        return sc.errors

    # ------------------------------------------------------------ entry
    def has_alias(self, name: str) -> bool:
        return name.lower() in self.aliases

    def run_alias(self, session: "Session", key: str, name: str, args: str, isid: bool = False,
                  caller: Frame | None = None) -> str:
        alias = self.aliases.get(name.lower())
        if alias is None:
            raise ScriptError(_('alias desconocido: {name}').format(name=name))
        params = args.split() if args else []
        frame = Frame(session, key, params, alias=alias.name, isid=isid)
        if caller:
            frame.event = caller.event
        if self._depth == 0:
            self._steps = 0
        self._depth += 1
        try:
            if self._depth > MAX_DEPTH:
                raise ScriptError(_("demasiadas llamadas anidadas"))
            self.exec_block(alias.body, frame)
            return ""
        except Return as r:
            return r.value
        except Halt:
            if self._depth > 1:
                raise
            return ""
        finally:
            self._depth -= 1
            if self._depth == 0 and self._vars_dirty:
                self._vars_dirty = False
                self._save_vars()

    def fire(self, event: str, session: "Session", key: str, info: dict[str, str], text: str = "") -> None:
        """Run every matching 'on' handler for an IRC event."""
        for h in list(self.events):
            if h.event != event:
                continue
            if event in ("TEXT", "ACTION", "NOTICE") and not wildmatch(h.match, formatting.strip(text)):
                continue
            if not self._target_matches(h.target, info.get("chan", ""), session):
                continue
            frame = Frame(session, key, text.split() if text else [], event=info)
            self._steps = 0
            self._depth = 1
            try:
                self.exec_block(h.body, frame)
            except (Halt, Return):
                pass
            except ScriptError as exc:
                self._report(session, key, _('Error en script ({source}:{line}, on {event}): {exc}').format(source=h.source, line=h.line, event=event, exc=exc))
            finally:
                self._depth = 0
                if self._vars_dirty:
                    self._vars_dirty = False
                    self._save_vars()

    @staticmethod
    def _target_matches(target: str, chan: str, session) -> bool:
        if target in ("*", ""):
            return True
        if target == "#":
            return bool(chan)
        if target == "?":
            return not chan
        fold = session.state.fold if session else str.lower
        return any(fold(t) == fold(chan) or (("*" in t or "?" in t) and wildmatch(t, chan)) for t in target.split(","))

    # --------------------------------------------------------- execution
    def _tick(self) -> None:
        self._steps += 1
        if self._steps > MAX_STEPS:
            raise ScriptError(_("el script se detuvo: demasiadas operaciones (¿bucle infinito?)"))

    def exec_block(self, body: str, frame: Frame) -> None:
        stmts = split_statements(body)
        i = 0
        while i < len(stmts):
            self._tick()
            st = stmts[i]
            low = st.lower()
            if low.startswith(("if ", "if(")):
                # gather the if/elseif/else chain
                chain = [st]
                while i + 1 < len(stmts):
                    nxt = stmts[i + 1].lower()
                    if nxt.startswith(("elseif ", "elseif(", "else ", "else{")) or nxt == "else":
                        i += 1
                        chain.append(stmts[i])
                    else:
                        break
                self._exec_if(chain, frame)
            elif low.startswith(("while ", "while(")):
                cond, block = self._cond_and_block(st[5:].strip())
                n = 0
                while self.eval_condition(cond, frame):
                    n += 1
                    if n > 100_000:
                        raise ScriptError(_("while: demasiadas vueltas"))
                    self.exec_block(block, frame)
            else:
                self.exec_statement(st, frame)
            i += 1

    def _cond_and_block(self, text: str) -> tuple[str, str]:
        text = text.strip()
        if not text.startswith("("):
            raise ScriptError(_('falta la condición entre paréntesis: {x}').format(x=text[:40]))
        depth = 0
        for j, ch in enumerate(text):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return text[1:j], _block_body(text[j + 1:].strip())
        raise ScriptError(_("paréntesis sin cerrar en la condición"))

    @staticmethod
    def _match_brace(text: str, start: int) -> int:
        depth = 0
        for k in range(start, len(text)):
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
                if depth == 0:
                    return k
        raise ScriptError(_("llave «{» sin cerrar"))

    def _parse_if_chain(self, text: str) -> list[tuple[str | None, str]]:
        """'if (c) { a } elseif (d) { b } else { c }' -> [(c, a), (d, b), (None, c)]."""
        out: list[tuple[str | None, str]] = []
        t = text.strip()
        while t:
            low = t.lower()
            if low.startswith("elseif"):
                kw = 6
            elif low.startswith("if"):
                kw = 2
            elif low.startswith("else"):
                rest = t[4:].strip()
                if rest.startswith("{"):
                    end = self._match_brace(rest, 0)
                    out.append((None, rest[1:end].strip()))
                else:
                    out.append((None, rest))
                return out
            else:
                raise ScriptError(_('se esperaba elseif/else: {x}').format(x=t[:30]))
            rest = t[kw:].strip()
            if not rest.startswith("("):
                raise ScriptError(_("falta la condición entre paréntesis"))
            depth = 0
            for j, ch in enumerate(rest):
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        break
            else:
                raise ScriptError(_("paréntesis sin cerrar en la condición"))
            cond = rest[1:j]
            after = rest[j + 1:].strip()
            if after.startswith("{"):
                end = self._match_brace(after, 0)
                out.append((cond, after[1:end].strip()))
                t = after[end + 1:].strip()
            else:
                out.append((cond, after))
                t = ""
        return out

    def _exec_if(self, chain: list[str], frame: Frame) -> None:
        for cond, block in self._parse_if_chain(" ".join(chain)):
            if cond is None or self.eval_condition(cond, frame):
                self.exec_block(block, frame)
                return

    def exec_statement(self, st: str, frame: Frame) -> None:
        st = st.strip()
        if not st:
            return
        silent = False
        if st.startswith("/"):
            st = st.lstrip("/")
        if st.startswith(".") and len(st) > 1 and st[1].isalpha():
            silent, st = True, st[1:]
        word, _u, rest = st.partition(" ")
        cmd = word.lower()
        if cmd == "var":
            for assignment in self._split_commas(rest):
                name, value = self._assignment(assignment, frame)
                frame.vars[name] = value
            return
        if cmd == "set":
            name, value = self._assignment(rest, frame, allow_space=True)
            self.globals[name] = value
            self._vars_dirty = True
            return
        if cmd == "unset":
            for n in rest.split():
                if "*" in n:
                    for k in [k for k in self.globals if wildmatch(n, k)]:
                        del self.globals[k]
                else:
                    self.globals.pop(n, None)
            self._vars_dirty = True
            return
        if cmd in ("inc", "dec"):
            parts = rest.split(None, 1)
            if not parts or not parts[0].startswith("%"):
                raise ScriptError(_('uso: {cmd} %variable [cantidad]').format(cmd=cmd))
            name = parts[0]
            amount = _num(self.evaluate(parts[1], frame)) if len(parts) > 1 else 1.0
            target = frame.vars if name in frame.vars else self.globals
            cur = _num(target.get(name, "0")) or 0.0
            new = cur + (amount or 0) if cmd == "inc" else cur - (amount or 0)
            target[name] = safe_calc(str(new))
            if target is self.globals:
                self._vars_dirty = True
            return
        if cmd == "return":
            raise Return(self.evaluate(rest, frame))
        if cmd in ("halt", "haltdef"):
            raise Halt()
        if cmd == "echo":
            self._echo(rest, frame)
            return
        if cmd == "noop":
            self.evaluate(rest, frame)
            return
        if cmd.startswith("timer"):
            self._timer(cmd[5:], rest, frame)
            return
        if cmd == "timers" and rest.strip().lower() == "off":
            for name in list(self.timers):
                self._stop_timer(name)
            return
        line = self.evaluate(st, frame)
        if frame.session is None:
            raise ScriptError(_("no hay ninguna red asociada a este comando"))
        force_builtin = line.startswith("!")
        line = line.lstrip("!")
        name = line.split(" ", 1)[0].lower()
        if not force_builtin and name in self.aliases and name != frame.alias:
            self.run_alias(frame.session, frame.key, name, line[len(name):].strip(), caller=frame)
            return
        from .commands import CommandError
        proc = self.manager.commands
        try:
            proc.execute(frame.session, frame.key, "/" + line, _depth=1, _from_script=True)
        except CommandError as exc:
            raise ScriptError(str(exc)) from exc

    # ----------------------------------------------------------- helpers
    def _report(self, session, key: str, text: str) -> None:
        if self.output:
            self.output(session.id if session else "", key, text)
        elif session is not None:
            session._info(key or "", text, kind="error")

    def _echo(self, rest: str, frame: Frame) -> None:
        from .session import ACTIVE
        key = frame.key
        parts = rest.split(" ", 1)
        if parts and parts[0].startswith("-"):
            if "a" in parts[0]:
                key = ACTIVE
            elif "s" in parts[0]:
                key = ""
            rest = parts[1] if len(parts) > 1 else ""
        elif parts and frame.session and frame.session.is_channel(parts[0]) and len(parts) > 1:
            key = frame.session.buffer_key(parts[0])
            rest = parts[1]
        text = self.evaluate(rest, frame)
        if self.output:
            self.output(frame.session.id if frame.session else "", key, text)
        elif frame.session is not None:
            frame.session._info(key, text, kind="info")

    def _split_commas(self, text: str) -> list[str]:
        out, cur, depth = [], [], 0
        for ch in text:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            if ch == "," and depth == 0:
                out.append("".join(cur))
                cur = []
            else:
                cur.append(ch)
        out.append("".join(cur))
        return [o.strip() for o in out if o.strip()]

    def _assignment(self, text: str, frame: Frame, allow_space: bool = False) -> tuple[str, str]:
        text = text.strip()
        m = re.match(r"^(%[^\s=]+)\s*(=\s*)?(.*)$", text, re.S)
        if not m:
            raise ScriptError(_('asignación no válida: {x}').format(x=text[:40]))
        return m.group(1), self.evaluate(m.group(3), frame)

    def _timer(self, name: str, rest: str, frame: Frame) -> None:
        import asyncio
        parts = rest.split(None, 2)
        if parts and parts[0].lower() == "off":
            self._stop_timer(name or "")
            return
        if len(parts) < 3:
            raise ScriptError(_("uso: timer[nombre] repeticiones segundos comando"))
        reps, secs, command = self.evaluate(parts[0], frame), self.evaluate(parts[1], frame), parts[2]
        try:
            reps_i, secs_f = int(reps), float(secs)
        except ValueError as exc:
            raise ScriptError(_("timer: repeticiones y segundos deben ser números")) from exc
        if secs_f < 0.1:
            raise ScriptError(_("timer: el intervalo mínimo es 0,1 s"))
        if not name:
            i = 1
            while str(i) in self.timers:
                i += 1
            name = str(i)
        self._stop_timer(name)
        loop = asyncio.get_running_loop()
        state = {"left": reps_i}
        session, key = frame.session, frame.key

        def fire():
            if name not in self.timers:
                return
            f = Frame(session, key, [], event=frame.event)
            self._steps, self._depth = 0, 1
            try:
                self.exec_block(command, f)
            except (Halt, Return):
                pass
            except ScriptError as exc:
                self._report(session, key, _('Error en timer {name}: {exc}').format(name=name, exc=exc))
            finally:
                self._depth = 0
            if state["left"] == 1:
                self.timers.pop(name, None)
                return
            if state["left"] > 1:
                state["left"] -= 1
            self.timers[name] = loop.call_later(secs_f, fire)
        self.timers[name] = loop.call_later(secs_f, fire)

    def _stop_timer(self, name: str) -> None:
        h = self.timers.pop(name, None)
        if h is not None:
            h.cancel()  # type: ignore[attr-defined]

    # --------------------------------------------------------- evaluation
    def evaluate(self, text: str, frame: Frame) -> str:
        """Substitute identifiers and variables in *text*; handles $+ concatenation."""
        self._tick()
        tokens = self._tokens(text)
        values = [self._eval_token(t, frame) if t != "$+" else "$+" for t in tokens]
        out: list[str] = []
        join_next = False
        for v in values:
            if v == "$+":
                join_next = True
                continue
            if join_next and out:
                out[-1] += v
            else:
                out.append(v)
            join_next = False
        return " ".join(o for o in out if o != "")

    @staticmethod
    def _tokens(text: str) -> list[str]:
        toks, cur, depth = [], [], 0
        for ch in text:
            if ch == "(":
                depth += 1
            elif ch == ")" and depth:
                depth -= 1
            if ch == " " and depth == 0:
                if cur:
                    toks.append("".join(cur))
                    cur = []
                continue
            cur.append(ch)
        if cur:
            toks.append("".join(cur))
        return toks

    _IDENT = re.compile(r"\$\$?([0-9]+-?[0-9]*|[A-Za-z_][A-Za-z0-9_.]*)")
    _VAR = re.compile(r"%[A-Za-z0-9_.\-\[\]]+")

    def _eval_token(self, tok: str, frame: Frame) -> str:
        out = []
        i = 0
        while i < len(tok):
            ch = tok[i]
            if ch == "%" :
                m = self._VAR.match(tok, i)
                if m:
                    name = m.group(0)
                    out.append(frame.vars.get(name, self.globals.get(name, "")))
                    i = m.end()
                    continue
            if tok.startswith("$*", i):
                out.append(" ".join(frame.params))
                i += 2
                continue
            if ch == "$":
                m = self._IDENT.match(tok, i)
                if m:
                    required = tok.startswith("$$", i)
                    name = m.group(1)
                    j = m.end()
                    args: list[str] | None = None
                    raw_args: list[str] = []
                    if j < len(tok) and tok[j] == "(":
                        depth, k = 0, j
                        while k < len(tok):
                            if tok[k] == "(":
                                depth += 1
                            elif tok[k] == ")":
                                depth -= 1
                                if depth == 0:
                                    break
                            k += 1
                        inner = tok[j + 1:k]
                        raw_args = self._split_commas_keep(inner)
                        if name.lower() == "iif" and raw_args:
                            args = ["$true" if self.eval_condition(raw_args[0], frame) else "$false"] + \
                                   [self.evaluate(a, frame) for a in raw_args[1:]]
                        else:
                            args = [self.evaluate(a, frame) for a in raw_args]
                        j = k + 1
                    prop = ""
                    if j < len(tok) and tok[j] == "." and args is not None:
                        pm = re.match(r"\.([A-Za-z]+)", tok[j:])
                        if pm:
                            prop = pm.group(1).lower()
                            j += pm.end()
                    value = self.identifier(name, args, frame, prop)
                    if required and value == "":
                        raise Halt()
                    out.append(value)
                    i = j
                    continue
            out.append(ch)
            i += 1
        return "".join(out)

    @staticmethod
    def _split_commas_keep(text: str) -> list[str]:
        out, cur, depth = [], [], 0
        for ch in text:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            if ch == "," and depth == 0:
                out.append("".join(cur))
                cur = []
            else:
                cur.append(ch)
        out.append("".join(cur))
        return [o.strip() for o in out]

    def identifier(self, name: str, args: list[str] | None, frame: Frame, prop: str = "") -> str:
        p = frame.params
        if name[0].isdigit():
            if "-" in name:
                a, _u, b = name.partition("-")
                start = int(a)
                end = int(b) if b else len(p)
                return " ".join(p[start - 1:end]) if start >= 1 else " ".join(p)
            n = int(name)
            if n == 0:
                return str(len(p))
            return p[n - 1] if 0 < n <= len(p) else ""
        lname = name.lower()
        s = frame.session
        ev = frame.event
        a = args or []

        def arg(i: int, default: str = "") -> str:
            return a[i] if len(a) > i else default

        def num(i: int, default: float = 0.0) -> float:
            v = _num(arg(i))
            return default if v is None else v
        simple: dict[str, Callable[[], str]] = {
            "null": lambda: "",
            "true": lambda: "$true",
            "false": lambda: "$false",
            "me": lambda: s.state.nick if s else "",
            "nick": lambda: ev.get("nick", "") if args is None else self._nick_list(a, s),
            "chan": lambda: ev.get("chan") or self._current_channel(frame),
            "target": lambda: ev.get("target") or self._current_target(frame),
            "active": lambda: self._current_target(frame),
            "network": lambda: (s.state.isupport.network or s.config.name) if s else "",
            "server": lambda: s.server_name if s else "",
            "address": lambda: ev.get("address", ""),
            "fulladdress": lambda: ev.get("fulladdress", ""),
            "host": lambda: ev.get("address", "").split("@")[-1] if ev.get("address") else "",
            "knick": lambda: ev.get("knick", ""),
            "newnick": lambda: ev.get("newnick", ""),
            "version": lambda: __import__("xirc").__version__,
            "time": lambda: datetime.now().strftime(arg(0, "%H:%M:%S").replace("HH", "%H").replace("nn", "%M").replace("ss", "%S")) if a else datetime.now().strftime("%H:%M:%S"),
            "date": lambda: datetime.now().strftime("%d/%m/%Y"),
            "ctime": lambda: str(int(time.time())),
            "ticks": lambda: str(int(time.monotonic() * 1000)),
            "timestamp": lambda: datetime.now().strftime("[%H:%M]"),
            "len": lambda: str(len(arg(0))),
            "upper": lambda: arg(0).upper(),
            "lower": lambda: arg(0).lower(),
            "left": lambda: arg(0)[:int(num(1))] if num(1) >= 0 else arg(0)[:int(num(1))],
            "right": lambda: (arg(0)[-int(num(1)):] if num(1) > 0 else arg(0)[-int(num(1)):]) if int(num(1)) else "",
            "mid": lambda: arg(0)[max(0, int(num(1)) - 1): (max(0, int(num(1)) - 1) + int(num(2))) if len(a) > 2 else None],
            "replace": lambda: self._replace(a),
            "remove": lambda: self._remove(a),
            "strip": lambda: formatting.strip(arg(0)),
            "calc": lambda: safe_calc(arg(0)),
            "int": lambda: str(int(num(0))),
            "abs": lambda: safe_calc(str(abs(num(0)))),
            "round": lambda: safe_calc(str(round(num(0), int(num(1))))),
            "sqrt": lambda: safe_calc(str(math.sqrt(max(0.0, num(0))))),
            "rand": lambda: self._rand(a),
            "iif": lambda: arg(1) if arg(0) == "$true" else arg(2),
            "chr": lambda: chr(int(num(0))) if 0 < num(0) < 0x110000 else "",
            "asc": lambda: str(ord(arg(0)[0])) if arg(0) else "",
            "gettok": lambda: self._gettok(a),
            "numtok": lambda: str(len([t for t in arg(0).split(self._tokch(arg(1))) if t])),
            "addtok": lambda: self._addtok(a),
            "deltok": lambda: self._deltok(a),
            "istok": lambda: "$true" if arg(1) in arg(0).split(self._tokch(arg(2))) else "$false",
            "findtok": lambda: self._findtok(a),
            "pos": lambda: self._pos(a),
            "str": lambda: arg(0) * max(0, min(1000, int(num(1)))),
            "isnum": lambda: "$true" if _num(arg(0)) is not None else "$false",
            "ison": lambda: "$true" if self._ison(arg(0), arg(1), s) else "$false",
            "isop": lambda: "$true" if self._prefix_in(arg(0), arg(1), s, "~&@") else "$false",
            "isvoice": lambda: "$true" if self._prefix_in(arg(0), arg(1), s, "+") else "$false",
            "ishop": lambda: "$true" if self._prefix_in(arg(0), arg(1), s, "%") else "$false",
            "duration": lambda: self._duration(int(num(0))),
            "chan_count": lambda: str(len(s.state.channels)) if s else "0",
            "var": lambda: frame.vars.get(arg(0), self.globals.get(arg(0), "")),
            "chantypes": lambda: s.state.isupport.chantypes if s else "#",
            "status": lambda: (s.conn_state.value if s else "disconnected"),
            "lag": lambda: str(s.lag_ms or 0) if s else "0",
        }
        if lname == "chan" and args is not None:
            # $chan(N) / $chan(0)
            chans = [c.name for c in s.state.channels.values()] if s else []
            n = int(num(0))
            if prop == "topic" and 0 < n <= len(chans):
                return s.state.channels[s.state.fold(chans[n - 1])].topic
            return str(len(chans)) if n == 0 else (chans[n - 1] if 0 < n <= len(chans) else "")
        fn = simple.get(lname)
        if fn is not None:
            try:
                return fn()
            except (ValueError, IndexError, OverflowError) as exc:
                raise ScriptError(_('${name}: argumentos no válidos').format(name=name)) from exc
        if lname in self.aliases:
            return self.run_alias(s, frame.key, lname, " ".join(a), isid=True, caller=frame)
        raise ScriptError(_('identificador desconocido: ${name}').format(name=name))

    # identifier helpers
    @staticmethod
    def _tokch(c: str) -> str:
        n = _num(c)
        return chr(int(n)) if n is not None and n > 0 else (c or " ")

    def _gettok(self, a: list[str]) -> str:
        text, n, ch = (a + ["", "1", "32"])[:3]
        toks = [t for t in text.split(self._tokch(ch)) if t]
        if "-" in n:
            s, _, e = n.partition("-")
            si = int(s or 1)
            ei = int(e) if e else len(toks)
            return self._tokch(ch).join(toks[si - 1:ei])
        i = int(n or 1)
        if i == 0:
            return self._tokch(ch).join(toks)
        if i < 0:
            i = len(toks) + i + 1
        return toks[i - 1] if 0 < i <= len(toks) else ""

    def _addtok(self, a: list[str]) -> str:
        text, tok, ch = (a + ["", "", "32"])[:3]
        c = self._tokch(ch)
        toks = [t for t in text.split(c) if t]
        if tok not in toks:
            toks.append(tok)
        return c.join(toks)

    def _deltok(self, a: list[str]) -> str:
        text, n, ch = (a + ["", "1", "32"])[:3]
        c = self._tokch(ch)
        toks = [t for t in text.split(c) if t]
        i = int(n)
        if 0 < i <= len(toks):
            del toks[i - 1]
        return c.join(toks)

    def _findtok(self, a: list[str]) -> str:
        text, tok, n, ch = (a + ["", "", "1", "32"])[:4]
        toks = [t for t in text.split(self._tokch(ch)) if t]
        hits = [i + 1 for i, t in enumerate(toks) if t.lower() == tok.lower()]
        k = int(n or 1)
        return str(hits[k - 1]) if 0 < k <= len(hits) else ""

    @staticmethod
    def _pos(a: list[str]) -> str:
        text, sub = (a + ["", ""])[:2]
        idx = text.lower().find(sub.lower())
        return str(idx + 1) if idx >= 0 and sub else ""

    @staticmethod
    def _replace(a: list[str]) -> str:
        text = a[0] if a else ""
        pairs = a[1:]
        for i in range(0, len(pairs) - 1, 2):
            if pairs[i]:
                text = re.sub(re.escape(pairs[i]), lambda _m, r=pairs[i + 1]: r, text, flags=re.IGNORECASE)
        return text

    @staticmethod
    def _remove(a: list[str]) -> str:
        text = a[0] if a else ""
        for sub in a[1:]:
            if sub:
                text = re.sub(re.escape(sub), "", text, flags=re.IGNORECASE)
        return text

    @staticmethod
    def _rand(a: list[str]) -> str:
        x, y = (a + ["0", "0"])[:2]
        if x.isdigit() and y.isdigit():
            lo, hi = sorted((int(x), int(y)))
            return str(random.randint(lo, hi))
        if len(x) == 1 and len(y) == 1:
            lo, hi = sorted((ord(x), ord(y)))
            return chr(random.randint(lo, hi))
        raise ScriptError(_("$rand(a,b) necesita dos números o dos letras"))

    @staticmethod
    def _duration(sec: int) -> str:
        parts = []
        for unit, n in (("sem", 604800), ("d", 86400), ("h", 3600), ("min", 60), ("s", 1)):
            if sec >= n:
                parts.append(f"{sec // n}{unit}")
                sec %= n
        return " ".join(parts) or "0s"

    def _nick_list(self, a: list[str], s) -> str:
        if s is None:
            return ""
        ch = s.state.channel(a[0]) if a else None
        if ch is None:
            return ""
        users = s.state.user_entries(ch)
        n = int(_num(a[1]) or 0) if len(a) > 1 else 0
        if n == 0:
            return str(len(users))
        return users[n - 1].nick if 0 < n <= len(users) else ""

    @staticmethod
    def _ison(nick: str, chan: str, s) -> bool:
        if s is None:
            return False
        ch = s.state.channel(chan)
        return bool(ch and s.state.fold(nick) in ch.members)

    @staticmethod
    def _prefix_in(nick: str, chan: str, s, symbols: str) -> bool:
        if s is None:
            return False
        ch = s.state.channel(chan)
        pref = ch.members.get(s.state.fold(nick), "") if ch else ""
        return any(c in symbols for c in pref)

    def _current_target(self, frame: Frame) -> str:
        s = frame.session
        if s is None:
            return ""
        if frame.key in s.state.channels:
            return s.state.channels[frame.key].name
        return s.queries.get(frame.key, "")

    def _current_channel(self, frame: Frame) -> str:
        t = self._current_target(frame)
        return t if frame.session and t and frame.session.is_channel(t) else ""

    # ---------------------------------------------------------- conditions
    def eval_condition(self, cond: str, frame: Frame, evaluated: bool = False) -> bool:
        self._tick()
        cond = cond.strip()
        # split on top-level || then &&
        for op in ("||", "&&"):
            parts = self._split_top(cond, op)
            if len(parts) > 1:
                results = (self.eval_condition(p, frame, evaluated) for p in parts)
                return any(results) if op == "||" else all(results)
        if cond.startswith("!") and not cond.startswith("!="):
            inner = cond[1:].strip()
            if inner.startswith("(") and self._wrapped(inner):
                return not self.eval_condition(inner[1:-1], frame, evaluated)
            if inner.startswith(("$", "%")):
                return not self._truthy(inner if evaluated else self.evaluate(inner, frame))
        if cond.startswith("(") and self._wrapped(cond):
            return self.eval_condition(cond[1:-1], frame, evaluated)
        m = re.match(r"^(.*?)\s*(===|==|!=|<=|>=|<|>)\s*(.*)$", cond, re.S) or \
            re.match(r"^(.*?)\s+(!?isin|!?iswm|!?ison|!?isop|!?isvoice|!?isnum|!?isletter|!?iscs|!?isincs)\b\s*(.*)$",
                     cond, re.S | re.I)
        if not m:
            return self._truthy(cond if evaluated else self.evaluate(cond, frame))
        left_raw, op, right_raw = m.group(1), m.group(2).lower(), m.group(3)
        left = left_raw.strip() if evaluated else self.evaluate(left_raw.strip(), frame)
        right = right_raw.strip() if evaluated else self.evaluate(right_raw.strip(), frame)
        neg = op.startswith("!") and op not in ("!=",)
        op = op.lstrip("!") if neg else op
        res: bool
        if op == "==":
            res = left.lower() == right.lower()
        elif op == "===":
            res = left == right
        elif op == "!=":
            res = left.lower() != right.lower()
        elif op in ("<", ">", "<=", ">="):
            ln, rn = _num(left), _num(right)
            if ln is None or rn is None:
                ln, rn = left.lower(), right.lower()  # type: ignore[assignment]
            res = {"<": ln < rn, ">": ln > rn, "<=": ln <= rn, ">=": ln >= rn}[op]  # type: ignore[operator]
        elif op == "isin":
            res = left.lower() in right.lower()
        elif op == "isincs":
            res = left in right
        elif op == "iswm":
            res = wildmatch(left, right)
        elif op == "ison":
            res = self._ison(left, right, frame.session)
        elif op == "isop":
            res = self._prefix_in(left, right, frame.session, "~&@")
        elif op == "isvoice":
            res = self._prefix_in(left, right, frame.session, "+")
        elif op == "isnum":
            n = _num(left)
            if n is None:
                res = False
            elif right and "-" in right:
                lo, _, hi = right.partition("-")
                res = (not lo or n >= float(lo)) and (not hi or n <= float(hi))
            else:
                res = True
        elif op == "isletter":
            res = bool(left) and left.isalpha() and (not right or left.lower() in right.lower())
        else:
            res = left.isupper() if op == "iscs" else False
        return not res if neg else res

    @staticmethod
    def _truthy(v: str) -> bool:
        v = v.strip()
        return v not in ("", "0", "$false", "$null")

    @staticmethod
    def _wrapped(text: str) -> bool:
        depth = 0
        for i, ch in enumerate(text):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and i != len(text) - 1:
                    return False
        return depth == 0

    @staticmethod
    def _split_top(text: str, op: str) -> list[str]:
        parts, depth, last, i = [], 0, 0, 0
        while i < len(text):
            ch = text[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif depth == 0 and text.startswith(op, i):
                parts.append(text[last:i])
                i += len(op)
                last = i
                continue
            i += 1
        parts.append(text[last:])
        return [p.strip() for p in parts]

    # ------------------------------------------------------- IRC events
    def on_raw(self, session: "Session", msg) -> None:
        """Translate a server line into mIRC-style events (called before the session handles it)."""
        if not self.events:
            return
        from ..protocol import ctcp
        cmd = msg.command
        pfx = msg.prefix
        nick = pfx.nick if pfx else ""
        if cmd in ("PRIVMSG", "NOTICE", "JOIN", "PART", "KICK", "NICK", "QUIT", "TOPIC") and session.state.is_me(nick) \
                and cmd not in ("JOIN", "NICK"):
            return
        info = {"nick": nick, "address": f"{pfx.user}@{pfx.host}" if pfx and pfx.user else "",
                "fulladdress": str(pfx) if pfx else ""}
        target = msg.param(0)
        is_chan = session.is_channel(target)
        chan = target if is_chan else ""
        key = session.buffer_key(target) if is_chan else session.buffer_key(nick)
        if cmd in ("PRIVMSG", "NOTICE"):
            if pfx is None or pfx.user is None and "." in nick:
                return  # server notices
            text = msg.param(1)
            parsed = ctcp.parse(text)
            info.update(chan=chan, target=target)
            if parsed and parsed[0] == "ACTION":
                self.fire("ACTION", session, key, info, parsed[1])
            elif parsed:
                return
            else:
                self.fire("TEXT" if cmd == "PRIVMSG" else "NOTICE", session, key, info, text)
        elif cmd == "JOIN":
            info.update(chan=target)
            self.fire("JOIN", session, session.buffer_key(target), info)
        elif cmd == "PART":
            info.update(chan=target)
            self.fire("PART", session, session.buffer_key(target), info, msg.param(1))
        elif cmd == "KICK":
            info.update(chan=target, knick=msg.param(1))
            self.fire("KICK", session, session.buffer_key(target), info, msg.param(2))
        elif cmd == "QUIT":
            self.fire("QUIT", session, "", info, msg.param(0))
        elif cmd == "NICK":
            info.update(newnick=msg.param(0))
            self.fire("NICK", session, "", info)
        elif cmd == "INVITE":
            info.update(chan=msg.param(1))
            self.fire("INVITE", session, "", info)
        elif cmd == "TOPIC":
            info.update(chan=target)
            self.fire("TOPIC", session, session.buffer_key(target), info, msg.param(1))

    def shutdown(self) -> None:
        for name in list(self.timers):
            self._stop_timer(name)
        if self._vars_dirty:
            self._save_vars()


DEFAULT_SCRIPT = """; =====================================================================
;  Scripts de xIRC (estilo mIRC). Este archivo se carga al iniciar.
;  Edítalo en Herramientas → Editor de scripts (Alt+R) y pulsa «Guardar y aplicar».
;  Guía completa: docs/SCRIPTING.md
; =====================================================================

; --- Alias de una línea (como en la sección Aliases de mIRC) ---
/j join #$$1
/q query $$1
/op mode $chan +o $$1
/w whois $$1

; --- Alias con bloque ---
alias saluda {
  if ($1 == $null) { echo -a Uso: /saluda nick | return }
  msg $chan ¡Hola $1 $+ ! Bienvenido a $chan
}

; Un alias usado como identificador: $suma(2,3) -> 5
alias suma { return $calc($1 + $2) }

; --- Eventos (descomenta para activarlos) ---
; on *:TEXT:!hora*:#:{ msg $chan Son las $time }
; on *:JOIN:#tucanal:{ if ($nick != $me) notice $nick Bienvenido a $chan }
; on *:CONNECT:{ echo -s Conectado a $network como $me }
"""
