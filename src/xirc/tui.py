"""Terminal interface (xirc --tui): the same core, networks, scripts and history, no windows.

Keys: Enter send · Ctrl+N / Ctrl+P (or Alt+→/←) next/previous window · Alt+1..9 jump ·
PgUp/PgDn scroll · Tab complete nick/command · Ctrl+L redraw · /quit or Ctrl+C exit.
"""
from __future__ import annotations

import curses
import locale
import queue
import textwrap
from collections import deque
from dataclasses import dataclass, field

from .config.secrets import SecretStore
from .core import events as ev
from .core.commands import COMMANDS
from .core.manager import Manager
from .core.session import ACTIVE, SERVER
from .protocol import formatting
from .i18n import _

MAX_LINES = 2000


@dataclass
class TBuffer:
    network_id: str
    key: str
    name: str
    lines: deque = field(default_factory=lambda: deque(maxlen=MAX_LINES))
    unread: int = 0
    highlight: bool = False
    users: tuple = ()


class TuiApp:
    def __init__(self, config, store, paths, use_keyring: bool = True):
        self.events: queue.Queue = queue.Queue()
        self.manager = Manager(config, store, SecretStore(use_keyring), self.events.put, paths.logs,
                               paths.data / "sts.json", paths.config / "plugins", data_dir=paths.data,
                               script_dir=paths.config / "scripts")
        self.buffers: list[TBuffer] = []
        self.current = 0
        self.scroll = 0
        self.input = ""
        self.cursor = 0
        self.history: list[str] = []
        self.hpos = -1
        self.running = True
        self.status = _("xIRC en modo terminal · /help para ver los comandos · Ctrl+C para salir")

    # ------------------------------------------------------------ buffers
    def buf(self, nid: str, key: str, name: str | None = None) -> TBuffer:
        for b in self.buffers:
            if b.network_id == nid and b.key == key:
                return b
        b = TBuffer(nid, key, name or (self.manager.network_name(nid) if key == SERVER else key))
        # keep each network's windows together
        idx = max((i for i, x in enumerate(self.buffers) if x.network_id == nid), default=len(self.buffers) - 1)
        self.buffers.insert(idx + 1, b)
        if len(self.buffers) == 1:
            self.current = 0
        return b

    def cur(self) -> TBuffer | None:
        return self.buffers[self.current] if 0 <= self.current < len(self.buffers) else None

    # ------------------------------------------------------------- events
    def handle(self, e: ev.Event) -> None:
        if isinstance(e, ev.BufferOpened):
            b = self.buf(e.network_id, e.key, e.buffer or None)
            if e.focus:
                self.current = self.buffers.index(b)
        elif isinstance(e, ev.BufferClosed):
            self.buffers = [b for b in self.buffers if not (b.network_id == e.network_id and b.key == e.key)]
            self.current = min(self.current, max(0, len(self.buffers) - 1))
        elif isinstance(e, ev.ChatLine):
            key = e.key
            c = self.cur()
            if key == ACTIVE:
                key = c.key if c and c.network_id == e.network_id else SERVER
            b = self.buf(e.network_id, key)
            t = e.time.astimezone().strftime("%H:%M")
            text = formatting.strip(e.text)
            if e.kind == "privmsg":
                line = f"{t} <{e.prefix}{e.nick}> {text}"
            elif e.kind == "action":
                line = f"{t} * {e.nick} {text}"
            elif e.kind == "notice":
                line = f"{t} -{e.nick}- {text}" if e.nick else f"{t} {text}"
            elif e.kind == "error":
                line = f"{t} ! {text}"
            else:
                line = f"{t} * {text}"
            b.lines.append((line, e.highlight, e.kind))
            if b is not self.cur() and e.kind in ("privmsg", "action", "notice") and not e.self_msg:
                b.unread += 1
                b.highlight = b.highlight or e.highlight
        elif isinstance(e, ev.UserListChanged):
            self.buf(e.network_id, e.key).users = e.users
        elif isinstance(e, ev.ConnectionStateChanged):
            self.status = f"{self.manager.network_name(e.network_id)}: {e.detail}"
        elif isinstance(e, ev.CoreError):
            self.status = e.message
        elif isinstance(e, ev.CertificateUntrusted):
            self.status = (_('Certificado no verificado de {host}:{port} ({x}…). Escribe /trustcert para confiar en él').format(host=e.host, port=e.port, x=e.fingerprint[:23]))
            self._pending_cert = e

    # -------------------------------------------------------------- input
    def submit(self, text: str) -> None:
        b = self.cur()
        if text.strip() == "/trustcert" and getattr(self, "_pending_cert", None):
            e = self._pending_cert
            self.manager.trust_certificate(e.network_id, e.host, e.port, e.fingerprint)
            self._pending_cert = None
            return
        if text.startswith("/connect ") or text.strip() == "/networks":
            if text.strip() == "/networks":
                for n in self.manager.config.networks:
                    self.status = _("Redes: ") + ", ".join(x.name for x in self.manager.config.networks)
                return
            name = text.split(" ", 1)[1].strip().lower()
            net = next((n for n in self.manager.config.networks if n.name.lower() == name), None)
            if net is None:
                self.status = _('No existe la red {name} (usa /networks)').format(name=name)
                return
            self.buf(net.id, SERVER)
            self.current = next(i for i, x in enumerate(self.buffers) if x.network_id == net.id and x.key == SERVER)
            self.manager.connect(net.id)
            return
        if text.strip() in ("/quit", "/exit"):
            self.running = False
            return
        if b is None:
            self.status = _("Conéctate primero: /connect <red> (lista con /networks)")
            return
        self.manager.execute(b.network_id, b.key, text)

    def complete(self) -> None:
        start = self.input.rfind(" ", 0, self.cursor) + 1
        word = self.input[start:self.cursor]
        if not word:
            return
        if start == 0 and word.startswith("/"):
            cands = sorted(c for c in list(COMMANDS) + ["connect", "networks", "trustcert"] if c.startswith(word[1:]))
            cands = ["/" + c for c in cands]
        else:
            b = self.cur()
            cands = sorted(u.nick for u in (b.users if b else ()) if u.nick.lower().startswith(word.lower()))
        if cands:
            rep = cands[0] + (": " if start == 0 and not cands[0].startswith("/") else " ")
            self.input = self.input[:start] + rep + self.input[self.cursor:]
            self.cursor = start + len(rep)

    # --------------------------------------------------------------- draw
    def draw(self, scr) -> None:
        scr.erase()
        h, w = scr.getmaxyx()
        if h < 6 or w < 30:
            scr.addstr(0, 0, _("Ventana demasiado pequeña"))
            scr.refresh()
            return
        side = min(24, w // 4)
        # buffer list
        for i, b in enumerate(self.buffers[:h - 2]):
            name = (b.name if b.key else f"[{b.name}]")[:side - 4]
            mark = f" {b.unread}" if b.unread else ""
            attr = curses.A_REVERSE if i == self.current else 0
            if b.highlight:
                attr |= curses.color_pair(2) | curses.A_BOLD
            elif b.unread:
                attr |= curses.A_BOLD
            scr.addnstr(i, 0, f"{i + 1:>2} {name}{mark}".ljust(side - 1), side - 1, attr)
        for y in range(h - 2):
            scr.addch(y, side - 1, curses.ACS_VLINE)
        # chat
        b = self.cur()
        width = w - side - 1
        rows = h - 2
        if b is not None:
            wrapped: list[tuple[str, bool, str]] = []
            for line, hl, kind in b.lines:
                for part in textwrap.wrap(line, width) or [""]:
                    wrapped.append((part, hl, kind))
            end = len(wrapped) - self.scroll
            view = wrapped[max(0, end - rows):max(0, end)]
            for y, (text, hl, kind) in enumerate(view):
                attr = curses.color_pair(2) if hl else (curses.color_pair(3) if kind in ("join", "part", "quit") else
                                                         curses.color_pair(4) if kind == "error" else 0)
                scr.addnstr(y, side, text, width, attr)
        # status + input
        title = f" {b.name if b else 'xIRC'} " if b else " xIRC "
        scr.addnstr(h - 2, 0, (title + "· " + self.status).ljust(w)[:w - 1], w - 1, curses.color_pair(1))
        prompt = "> "
        visible_start = max(0, self.cursor - (w - len(prompt) - 2))
        scr.addnstr(h - 1, 0, prompt + self.input[visible_start:], w - 1)
        scr.move(h - 1, min(w - 1, len(prompt) + self.cursor - visible_start))
        scr.refresh()

    def key(self, ch) -> None:
        if ch in ("\n", "\r", curses.KEY_ENTER):
            text, self.input, self.cursor = self.input, "", 0
            if text:
                self.history.append(text)
                self.hpos = -1
                self.scroll = 0
                self.submit(text)
        elif ch in (curses.KEY_BACKSPACE, "\x7f", "\b"):
            if self.cursor:
                self.input = self.input[:self.cursor - 1] + self.input[self.cursor:]
                self.cursor -= 1
        elif ch == curses.KEY_DC:
            self.input = self.input[:self.cursor] + self.input[self.cursor + 1:]
        elif ch == curses.KEY_LEFT:
            self.cursor = max(0, self.cursor - 1)
        elif ch == curses.KEY_RIGHT:
            self.cursor = min(len(self.input), self.cursor + 1)
        elif ch in (curses.KEY_HOME, "\x01"):
            self.cursor = 0
        elif ch in (curses.KEY_END, "\x05"):
            self.cursor = len(self.input)
        elif ch == curses.KEY_UP and self.history:
            self.hpos = len(self.history) - 1 if self.hpos < 0 else max(0, self.hpos - 1)
            self.input = self.history[self.hpos]
            self.cursor = len(self.input)
        elif ch == curses.KEY_DOWN and self.hpos >= 0:
            self.hpos += 1
            if self.hpos >= len(self.history):
                self.hpos, self.input = -1, ""
            else:
                self.input = self.history[self.hpos]
            self.cursor = len(self.input)
        elif ch == curses.KEY_PPAGE:
            self.scroll += 10
        elif ch == curses.KEY_NPAGE:
            self.scroll = max(0, self.scroll - 10)
        elif ch in ("\x0e",):  # Ctrl+N
            self.switch(1)
        elif ch in ("\x10",):  # Ctrl+P
            self.switch(-1)
        elif ch == "\t":
            self.complete()
        elif isinstance(ch, str) and ch.isprintable():
            self.input = self.input[:self.cursor] + ch + self.input[self.cursor:]
            self.cursor += 1

    def switch(self, step: int, absolute: int | None = None) -> None:
        if not self.buffers:
            return
        self.current = absolute if absolute is not None else (self.current + step) % len(self.buffers)
        self.current = max(0, min(self.current, len(self.buffers) - 1))
        b = self.cur()
        if b:
            b.unread, b.highlight = 0, False
        self.scroll = 0

    def run(self, scr) -> None:
        curses.curs_set(1)
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_GREEN)
        curses.init_pair(2, curses.COLOR_YELLOW, -1)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
        curses.init_pair(4, curses.COLOR_RED, -1)
        scr.timeout(100)
        scr.keypad(True)
        self.manager.start()
        for n in self.manager.config.networks:
            if n.autoconnect and not n.bnc_parent:
                self.buf(n.id, SERVER)
                self.manager.connect(n.id)
        if not self.buffers:
            self.status = _("Ninguna red se conecta sola: escribe /networks y luego /connect <red>")
        while self.running:
            while True:
                try:
                    self.handle(self.events.get_nowait())
                except queue.Empty:
                    break
            self.draw(scr)
            try:
                ch = scr.get_wch()
            except curses.error:
                continue
            except KeyboardInterrupt:
                break
            if ch == "\x1b":  # Alt+key
                scr.timeout(20)
                try:
                    nxt = scr.get_wch()
                except curses.error:
                    nxt = None
                scr.timeout(100)
                if isinstance(nxt, str) and nxt.isdigit() and nxt != "0":
                    self.switch(0, int(nxt) - 1)
                elif nxt == curses.KEY_RIGHT:
                    self.switch(1)
                elif nxt == curses.KEY_LEFT:
                    self.switch(-1)
                continue
            if ch == curses.KEY_RESIZE:
                continue
            if ch == "\x0c":
                scr.clear()
                continue
            self.key(ch)


def run_tui(config, store, paths, use_keyring: bool = True) -> int:
    locale.setlocale(locale.LC_ALL, "")
    app = TuiApp(config, store, paths, use_keyring)
    try:
        curses.wrapper(app.run)
    except KeyboardInterrupt:
        pass
    finally:
        app.manager.shutdown(config.preferences.quit_message)
    return 0
