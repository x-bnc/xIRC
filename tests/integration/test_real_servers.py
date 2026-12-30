"""Integration tests against real IRC daemons (Ergo, InspIRCd, ...).

They run only when XIRC_IT_SERVERS lists host:port pairs (see docker-compose.yml);
otherwise they are skipped.
"""
import asyncio
import os
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from conftest import make_session  # noqa: E402
from xirc.core import events as ev  # noqa: E402
from xirc.core.events import ConnState  # noqa: E402

SERVERS = [s for s in os.environ.get("XIRC_IT_SERVERS", "").split(",") if s]
pytestmark = pytest.mark.skipif(not SERVERS, reason="define XIRC_IT_SERVERS para probar con servidores reales")


async def _connect(host, port, nick, **kw):
    s, rec = make_session(int(port), host=host, **kw)
    s.config.nick = nick
    s.start()
    await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTED, 20)
    return s, rec


@pytest.mark.parametrize("server", SERVERS)
async def test_two_clients_talk(server):
    host, port = server.split(":")
    tag = random.randint(1000, 9999)
    chan = f"#xirc{tag}"
    a, ra = await _connect(host, port, f"xa{tag}", autojoin=[chan])
    b, rb = await _connect(host, port, f"xb{tag}", autojoin=[chan])
    await ra.wait(lambda e: isinstance(e, ev.UserListChanged) and len(e.users) == 2, 15)
    a.say(chan, "hola desde xIRC ñ 🚀")
    got = await rb.wait(lambda e: isinstance(e, ev.ChatLine) and e.text == "hola desde xIRC ñ 🚀", 15)
    assert got.nick == f"xa{tag}"
    a.send("NICK", f"xc{tag}")
    await rb.wait(lambda e: isinstance(e, ev.ChatLine) and e.kind == "nick", 15)
    # the first to join is the channel operator, and most servers keep the topic for operators (+t)
    a.send("TOPIC", chan, "tema de prueba")
    await rb.wait(lambda e: isinstance(e, ev.TopicChanged) and e.topic == "tema de prueba", 15)
    # RPL_ISUPPORT (005) is optional: miniircd sends none and xIRC then works with the RFC 1459 defaults; when a
    # server sends it, its tokens are parsed (the unit tests check each token)
    isup = a.state.isupport
    assert isup.prefix_symbols and isup.chantypes
    await a.disconnect()
    await b.disconnect()
