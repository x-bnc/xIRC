"""FiSH keys per network and target. The keys live in the system keyring (SecretStore); the
configuration only remembers which targets have one, so the list can be shown and loaded."""
from __future__ import annotations

import threading

from . import fish
from ..i18n import _

_TABLE = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ[]\\~", "abcdefghijklmnopqrstuvwxyz{}|^")


def irc_lower(text: str) -> str:
    """rfc1459 case folding (as most networks use), so #Canal and #canal share a key."""
    return text.translate(_TABLE).lower()


def _owner(network_id: str, target: str) -> str:
    return f"fish:{network_id}:{irc_lower(target)}"


class FishKeyStore:
    def __init__(self, config, secrets, save_config):
        self.config = config
        self.secrets = secrets
        self.save_config = save_config
        self._cache: dict[tuple[str, str], tuple[bytes, str] | None] = {}
        self._lock = threading.Lock()

    def _net(self, network_id: str):
        return self.config.network(network_id)

    def get(self, network_id: str, target: str) -> tuple[bytes, str] | None:
        k = (network_id, irc_lower(target))
        with self._lock:
            if k in self._cache:
                return self._cache[k]
        net = self._net(network_id)
        value = None
        if net is not None and irc_lower(target) in {irc_lower(t) for t in net.fish_targets}:
            raw = self.secrets.get(_owner(network_id, target), "fish_key")
            if raw:
                try:
                    value = fish.parse_key(raw)
                except fish.FishError:
                    value = None
        with self._lock:
            self._cache[k] = value
        return value

    def set(self, network_id: str, target: str, value: str) -> bool:
        """Store a key; returns False when it could only be kept for this session (no system keyring)."""
        fish.parse_key(value)                              # validate first
        net = self._net(network_id)
        if net is None:
            raise fish.FishError(_("Red desconocida"))
        persisted = self.secrets.set(_owner(network_id, target), "fish_key", value)
        if irc_lower(target) not in {irc_lower(t) for t in net.fish_targets}:
            net.fish_targets.append(target)
            self.save_config()
        with self._lock:
            self._cache[(network_id, irc_lower(target))] = fish.parse_key(value)
        return persisted

    def missing(self, network_id: str, target: str) -> bool:
        """The target is marked as encrypted but its key is not available (e.g. lost keyring):
        sending must be refused rather than falling back to plain text."""
        net = self._net(network_id)
        return (net is not None and irc_lower(target) in {irc_lower(t) for t in net.fish_targets}
                and self.get(network_id, target) is None)

    def delete(self, network_id: str, target: str) -> bool:
        net = self._net(network_id)
        self.secrets.delete(_owner(network_id, target), "fish_key")
        with self._lock:
            self._cache.pop((network_id, irc_lower(target)), None)
        if net is None:
            return False
        before = len(net.fish_targets)
        net.fish_targets = [t for t in net.fish_targets if irc_lower(t) != irc_lower(target)]
        if len(net.fish_targets) != before:
            self.save_config()
            return True
        return False

    def targets(self, network_id: str) -> list[str]:
        net = self._net(network_id)
        return list(net.fish_targets) if net else []
