"""IRCv3 Strict Transport Security policy store (https://ircv3.net/specs/extensions/sts)."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from ..config.settings import write_json_atomic

log = logging.getLogger(__name__)


def parse_sts_value(value: str) -> dict[str, str]:
    out = {}
    for item in value.split(","):
        k, _, v = item.partition("=")
        if k:
            out[k.strip().lower()] = v.strip()
    return out


class STSStore:
    def __init__(self, path: Path | None):
        self.path = path
        self.policies: dict[str, dict] = {}
        if path and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self.policies = {k.lower(): v for k, v in data.items() if isinstance(v, dict)}
            except (OSError, json.JSONDecodeError) as exc:
                log.warning("No se pudo leer la caché STS: %s", exc)

    def get(self, host: str) -> dict | None:
        pol = self.policies.get(host.lower())
        if not pol:
            return None
        if pol.get("expires", 0) < time.time():
            self.policies.pop(host.lower(), None)
            self._save()
            return None
        return pol

    def update(self, host: str, port: int, duration: int) -> None:
        host = host.lower()
        if duration <= 0:
            if self.policies.pop(host, None) is not None:
                self._save()
            return
        self.policies[host] = {"port": port, "expires": time.time() + duration, "duration": duration}
        self._save()

    def _save(self) -> None:
        if not self.path:
            return
        try:
            write_json_atomic(self.path, self.policies)
        except OSError as exc:
            log.warning("No se pudo guardar la caché STS: %s", exc)
