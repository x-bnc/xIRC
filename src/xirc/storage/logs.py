"""Plain-text conversation logs, one file per network/buffer.

Format (one line per event, UTF-8):  ``2026-12-18T20:36:00+00:00\\tkind\\tnick\\ttext``
Tabs, CR and LF inside fields are escaped so a malicious message cannot forge
additional log lines.
"""
from __future__ import annotations

import logging
import os
import re
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from ..i18n import _

log = logging.getLogger(__name__)

_UNSAFE = re.compile(r'[^\w#&+!.,@=~^{}\[\]-]', re.UNICODE)


def safe_filename(name: str) -> str:
    name = name or "server"
    cleaned = _UNSAFE.sub("_", name)
    cleaned = cleaned.lstrip(".") or "_"
    if cleaned.upper() in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"(?i)(COM|LPT)\d", cleaned):
        cleaned = "_" + cleaned
    return cleaned[:120]


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def _unesc(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            out.append({"t": "\t", "n": "\n", "r": "\r", "\\": "\\"}.get(s[i + 1], s[i + 1]))
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


@dataclass(frozen=True)
class LogEntry:
    time: datetime
    kind: str
    nick: str
    text: str


class ChatLogger:
    def __init__(self, root: Path, enabled: bool = True):
        self.root = Path(root)
        self.enabled = enabled
        self._handles: dict[Path, object] = {}

    def path_for(self, network_name: str, buffer: str) -> Path:
        return self.root / safe_filename(network_name) / (safe_filename(buffer or "server") + ".log")

    def write(self, network_name: str, buffer: str, entry: LogEntry) -> None:
        if not self.enabled:
            return
        path = self.path_for(network_name, buffer)
        try:
            fh = self._handles.get(path)
            if fh is None:
                path.parent.mkdir(parents=True, exist_ok=True)
                fh = open(path, "a", encoding="utf-8")
                if os.name == "posix":
                    os.chmod(path, 0o600)
                self._handles[path] = fh
            fh.write(f"{entry.time.isoformat()}\t{_esc(entry.kind)}\t{_esc(entry.nick)}\t{_esc(entry.text)}\n")
            fh.flush()
        except OSError as exc:
            log.error("No se pudo escribir el log %s: %s", path, exc)
            self.enabled = False

    def tail(self, network_name: str, buffer: str, lines: int) -> list[LogEntry]:
        path = self.path_for(network_name, buffer)
        if lines <= 0 or not path.exists():
            return []
        out: deque[LogEntry] = deque(maxlen=lines)
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for raw in fh:
                    parts = raw.rstrip("\n").split("\t")
                    if len(parts) != 4:
                        continue
                    try:
                        t = datetime.fromisoformat(parts[0])
                    except ValueError:
                        continue
                    out.append(LogEntry(t, _unesc(parts[1]), _unesc(parts[2]), _unesc(parts[3])))
        except OSError as exc:
            log.error("No se pudo leer el log %s: %s", path, exc)
        return list(out)

    def close(self) -> None:
        for fh in self._handles.values():
            try:
                fh.close()  # type: ignore[attr-defined]
            except OSError:
                pass
        self._handles.clear()
