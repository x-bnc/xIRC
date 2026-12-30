"""Optional channel flood protection (per channel, only acts when you are an operator)."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import TYPE_CHECKING

from . import events as ev
from ..i18n import _

if TYPE_CHECKING:  # pragma: no cover
    from .manager import Manager

COOLDOWN = 30.0


class FloodProtection:
    def __init__(self, manager: "Manager"):
        self.manager = manager
        self._seen: dict[tuple[str, str, str], deque] = defaultdict(lambda: deque(maxlen=50))
        self._acted: dict[tuple[str, str, str], float] = {}

    def on_line(self, e: ev.ChatLine) -> None:
        if e.self_msg or e.history or not e.nick or e.kind not in ("privmsg", "action", "notice"):
            return
        net = self.manager.config.network(e.network_id)
        cp = net.channel_prefs.get(e.key) if net else None
        if cp is None or not cp.flood_protect:
            return
        s = self.manager.sessions.get(e.network_id)
        if s is None or not s.connected or e.key not in s.state.channels:
            return
        ch = s.state.channels[e.key]
        my = ch.members.get(s.state.fold(s.state.nick), "")
        their = ch.members.get(s.state.fold(e.nick), "")
        if not any(c in my for c in "~&@%") or any(c in their for c in "~&@%"):
            return  # we can't act, or the sender is staff
        now = time.monotonic()
        k = (e.network_id, e.key, s.state.fold(e.nick))
        q = self._seen[k]
        q.append(now)
        recent = [t for t in q if now - t <= max(1, cp.flood_seconds)]
        if len(recent) < max(2, cp.flood_lines):
            return
        if now - self._acted.get(k, 0) < COOLDOWN:
            return
        self._acted[k] = now
        q.clear()
        reason = _('Flood: {n_recent} mensajes en {flood_seconds} s (protección automática de xIRC)').format(n_recent=len(recent), flood_seconds=cp.flood_seconds)
        u = s.state.users.get(s.state.fold(e.nick))
        mask = f"*!*@{u.host}" if u and u.host else f"{e.nick}!*@*"
        if cp.flood_action in ("ban", "kickban"):
            s.send("MODE", ch.name, "+b", mask)
        if cp.flood_action in ("kick", "kickban"):
            s.send("KICK", ch.name, e.nick, reason)
        s._info(e.key, _('Protección anti-flood: acción «{flood_action}» contra {nick} ({reason})').format(flood_action=cp.flood_action, nick=e.nick, reason=reason), kind="mode")
