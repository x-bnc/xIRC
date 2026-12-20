from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from xirc.config.settings import NetworkConfig, Preferences, ServerEntry  # noqa: E402
from xirc.core import events as ev  # noqa: E402
from xirc.core.filters import IgnoreList  # noqa: E402
from xirc.core.session import Session  # noqa: E402
from xirc.core.sts import STSStore  # noqa: E402


class Recorder:
    def __init__(self) -> None:
        self.events: list[ev.Event] = []
        self._changed = asyncio.Event()

    def __call__(self, event: ev.Event) -> None:
        self.events.append(event)
        self._changed.set()

    def of(self, cls):
        return [e for e in self.events if isinstance(e, cls)]

    def lines(self, kind: str | None = None, key: str | None = None):
        return [e for e in self.of(ev.ChatLine)
                if (kind is None or e.kind == kind) and (key is None or e.key == key)]

    async def wait(self, predicate, timeout: float = 5.0):
        async def _w():
            while True:
                for e in self.events:
                    if predicate(e):
                        return e
                self._changed.clear()
                await self._changed.wait()
        return await asyncio.wait_for(_w(), timeout)


def make_session(port: int, *, host: str = "127.0.0.1", tls: bool = False, secrets: dict | None = None,
                 sts: STSStore | None = None, prefs: Preferences | None = None, **cfg_kw):
    rec = Recorder()
    cfg = NetworkConfig(name="Test", servers=[ServerEntry(host, port, tls)], nick="tester",
                        reconnect_delay=1, reconnect_max_delay=2, connect_timeout=5, **cfg_kw)
    store = secrets or {}
    p = prefs or Preferences()
    p.flood_burst = 100
    p.flood_rate = 100.0
    session = Session(cfg, emit=rec, prefs=p, ignores=IgnoreList([]), sts=sts or STSStore(None),
                      secret_lookup=lambda nid, kind: store.get(kind))
    return session, rec


@pytest.fixture
def anyio_backend():
    return "asyncio"
