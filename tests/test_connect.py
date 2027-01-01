"""Connecting the way real networks expect: services logins, Login on Connect, user modes and waiting
for the login (or hidden host) before joining channels."""
import asyncio

import pytest

from conftest import make_session
from fake_server import FakeServer
from xirc.config.settings import NETWORK_PRESETS, NetworkConfig, ServerEntry, network_from_preset, preset
from xirc.core import events as ev
from xirc.core.events import ConnState
from xirc.core.session import _added_modes, bnc_login


async def connected(rec):
    return await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTED)


async def test_quakenet_style_service_login_then_hidden_host_then_join():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port, auth_method="service", auth_service="Q@CServe.quakenet.org",
                          auth_command="AUTH {account} {password}", auth_username="mycuenta",
                          has_auth_password=True, secrets={"auth_password": "pa ss"}, user_modes="+x",
                          autojoin=["#canal"])
    s.start()
    await connected(rec)
    await srv.wait_for("MODE tester +x")
    await srv.wait_for("PRIVMSG Q@CServe.quakenet.org :AUTH mycuenta pa ss")
    await asyncio.sleep(0.3)
    assert srv.count("JOIN") == 0          # held until the login is confirmed
    await srv.send(":Q!TheQBot@CServe.quakenet.org NOTICE tester :You are now logged in as mycuenta.")
    await asyncio.sleep(0.3)
    assert srv.count("JOIN") == 0          # still waiting for the hidden host (+x)
    await srv.send(":fake.server 396 tester mycuenta.users.quakenet.org :is now your hidden host")
    await srv.wait_for("JOIN #canal")
    assert "pa ss" not in " ".join(l.text for l in rec.lines())
    await s.disconnect()
    await srv.stop()


async def test_login_wait_times_out_and_joins_anyway():
    """With a login (Undernet's LoC here), +x hides the address once logged in: xIRC waits for it, and joins
    anyway when it does not come."""
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port, user_modes="+x", login_wait_timeout=1, autojoin=["#a"],
                          auth_method="undernet_loc", auth_username="alice", has_auth_password=True,
                          secrets={"auth_password": "pw"})
    s.start()
    await connected(rec)
    await srv.wait_for("JOIN #a", timeout=4)
    assert any("se entra en los canales igualmente" in l.text for l in rec.lines())
    await s.disconnect()
    await srv.stop()


async def test_plus_x_without_login_does_not_wait():
    """+x alone hides nothing on Undernet, QuakeNet or GameSurge: no waiting, no warning."""
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port, user_modes="+x", login_wait_timeout=15, autojoin=["#a"])
    s.start()
    await connected(rec)
    await srv.wait_for("JOIN #a", timeout=2)
    assert not any("IP oculta" in l.text for l in rec.lines())
    assert not any(l.kind == "error" and "CAP" in l.text for l in rec.lines())
    await s.disconnect()
    await srv.stop()


async def test_no_wait_when_disabled():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port, user_modes="+x", wait_for_login=False, autojoin=["#a"])
    s.start()
    await connected(rec)
    await srv.wait_for("JOIN #a", timeout=2)
    await s.disconnect()
    await srv.stop()


async def test_nickserv_identify_and_900_releases_joins():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port, auth_method="nickserv", has_auth_password=True,
                          secrets={"auth_password": "pw"}, autojoin=["#b"])
    s.start()
    await connected(rec)
    await srv.wait_for("PRIVMSG NickServ :IDENTIFY pw")
    await asyncio.sleep(0.2)
    assert srv.count("JOIN") == 0
    await srv.send(":fake.server 900 tester tester!u@h tester :You are now logged in as tester")
    await srv.wait_for("JOIN #b")
    await s.disconnect()
    await srv.stop()


async def test_undernet_login_on_connect_goes_in_the_server_password():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port, auth_method="undernet_loc", auth_username="myuser",
                          has_auth_password=True, secrets={"auth_password": "$ecretP@ss"})
    s.start()
    await connected(rec)
    assert srv.client.password == "+x! myuser $ecretP@ss"
    # sent as a trailing parameter so the spaces survive
    assert any(l == "PASS :+x! myuser $ecretP@ss" for l in srv.received)
    await s.disconnect()
    await srv.stop()


async def test_wrong_server_password_stops_reconnecting():
    # the xBNC emulation answers a wrong password with 464 + ERROR before registering
    srv = await FakeServer(caps=None, xbnc_accounts={"someone": ("right", ["n"])}).start()
    s, rec = make_session(srv.port, has_server_password=True, secrets={"server_password": "wrong"})
    s.start()
    await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.DISCONNECTED,
                   timeout=8)
    assert srv.connections == 1
    assert any("Contraseña del servidor incorrecta" in l.text for l in rec.lines())
    await s.disconnect()
    await srv.stop()


async def test_local_address_is_used():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port, local_address="127.0.0.1")
    s.start()
    await connected(rec)
    peer = srv.client.writer.get_extra_info("peername")
    assert peer[0] == "127.0.0.1"
    await s.disconnect()
    await srv.stop()


# ------------------------------------------------------------------ configuration
def test_presets_are_valid_and_tls_only_where_checked():
    assert len({p.name for p in NETWORK_PRESETS}) == len(NETWORK_PRESETS)
    for p in NETWORK_PRESETS:
        n = network_from_preset(p, nick="ana", auth_method=p.auth if p.auth not in ("service", "undernet_loc") else "none")
        n.validate()
        assert p.tls == (p.port != 6667), p.name              # plain IRC only on 6667, TLS on every other port
    names = [p.name for p in NETWORK_PRESETS]
    assert names == sorted(names, key=str.casefold) and len(names) >= 75    # alphabetical, the usual networks
    for name in ("AfterNET", "GIMPNet", "SwiftIRC", "Xertion", "IRC-Hispano"):
        assert preset(name) is not None
    rus = network_from_preset(preset("RusNet"))
    assert rus.fallback_encoding == "koi8-r" and len(rus.servers) == 4  # Cyrillic text, every server of the network
    assert not preset("Undernet").tls and not preset("QuakeNet").tls
    assert preset("Libera.Chat").tls and preset("DALnet").tls


@pytest.mark.parametrize("kw,msg", [
    ({"auth_method": "service", "auth_service": "Q@CServe.quakenet.org", "auth_command": "AUTH {account}",
      "auth_username": "a"}, "{password}"),
    ({"auth_method": "service", "auth_service": "", "auth_command": "AUTH {account} {password}",
      "auth_username": "a"}, "bot@services.example.org"),
    ({"auth_method": "undernet_loc", "auth_username": ""}, "cuenta"),
    ({"auth_method": "undernet_loc", "auth_username": "a", "loc_flags": "+z"}, "Login on Connect"),
    ({"user_modes": "x"}, "Modos de usuario"),
    ({"local_address": "mi-pc"}, "dirección local"),
    ({"kind": "xbnc", "bnc_user": "alice"}, "red de xBNC"),
])
def test_validation_messages(kw, msg):
    n = NetworkConfig(servers=[ServerEntry("irc.example.org")], **kw)
    with pytest.raises(ValueError, match=msg.replace("{", r"\{").replace("}", r"\}")):
        n.validate()


def test_xbnc_all_networks_mode_needs_no_network():
    NetworkConfig(kind="xbnc", bnc_user="alice", bnc_all_networks=True, servers=[ServerEntry("h")]).validate()


def test_bnc_login_and_added_modes():
    n = NetworkConfig(kind="xbnc", bnc_user="alice", bnc_network="ExampleNet", bnc_device="xirc")
    assert bnc_login(n) == "alice/ExampleNet@xirc"
    assert bnc_login(n, bound=True) == "alice@xirc"
    assert _added_modes("+ix-w") == {"i", "x"}
    assert _added_modes("+x-x") == set()


@pytest.mark.parametrize("text,expected", [
    ("/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD",
     ("bnc.example.com", 6697, True, "alice", "ExampleNet", "xirc", "")),
    ("/server -m bnc.example.org 6667 ana/SecondNet@pc:pw:con:dos-puntos",
     ("bnc.example.org", 6667, False, "ana", "SecondNet", "pc", "pw:con:dos-puntos")),
    ("alice/ExampleNet@xirc:your password", ("", 0, None, "alice", "ExampleNet", "xirc", "")),
    ("alice@laptop/example:s3cr3t", ("", 0, None, "alice", "example", "laptop", "s3cr3t")),
    ("bnc.example.org:6697 alice/example:pw", ("bnc.example.org", 6697, None, "alice", "example", "", "pw")),
])
def test_parse_xbnc_panel_lines(text, expected):
    from xirc.core import xbnc
    line = xbnc.parse_connect_line(text)
    assert (line.host, line.port, line.tls, line.user, line.network, line.device, line.password) == expected


def test_parse_xbnc_errors_and_helpers():
    from xirc.core import xbnc
    with pytest.raises(ValueError):
        xbnc.parse_connect_line("solo-un-usuario")
    with pytest.raises(ValueError):
        xbnc.parse_connect_line("/server host")
    assert xbnc.split_networks("ExampleNet, SecondNet  examplenet;ThirdNet") == ["ExampleNet", "SecondNet", "ThirdNet"]
    assert xbnc.mirc_line("bnc.example.com", 6697, True, "alice", "ExampleNet", "xirc") == \
        "/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD"
    # the same parser as xBNC itself (crates/xbncd/src/auth.rs)
    assert xbnc.split_login("alice/ExampleNet@xirc") == xbnc.split_login("alice@xirc/ExampleNet") == ("alice", "ExampleNet", "xirc")


async def test_server_command_like_mirc(tmp_path):
    """``/server host port user/network@device:password`` creates the xBNC entry and connects, as in mIRC."""
    import queue
    import time
    from xirc.config.secrets import SecretStore
    from xirc.config.settings import Config, ConfigStore
    from xirc.core.manager import Manager
    bnc = await FakeServer(caps={"server-time": ""}, xbnc_accounts={"alice": ("pw", ["ExampleNet", "SecondNet"])}).start()
    cfg = Config(networks=[NetworkConfig(name="Local", servers=[ServerEntry("127.0.0.1", 1, False)], nick="ana",
                                         reconnect=False)])
    mgr = Manager(cfg, ConfigStore(tmp_path / "cfg"), SecretStore(use_keyring=False), queue.Queue().put, None, None,
                  data_dir=tmp_path / "data")
    mgr.start()
    try:
        mgr.execute(cfg.networks[0].id, "", f"/server 127.0.0.1 {bnc.port} alice/ExampleNet@xirc:pw")
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and not (bnc.clients and bnc.clients[0].registered):
            await asyncio.sleep(0.05)
        new = next(n for n in cfg.networks if n.kind == "xbnc")
        assert (new.bnc_user, new.bnc_network, new.bnc_device, new.nick) == ("alice", "ExampleNet", "xirc", "ana")
        assert bnc.clients[0].password == "alice/ExampleNet@xirc:pw" and bnc.clients[0].xbnc_network == "ExampleNet"
        assert mgr.secrets.get(new.id, "server_password") == "pw"
        # the same line again reuses the entry instead of adding another one
        mgr.execute(cfg.networks[0].id, "", f"/server 127.0.0.1 {bnc.port} alice/ExampleNet@xirc:pw")
        await asyncio.sleep(0.5)
        assert sum(1 for n in cfg.networks if n.kind == "xbnc") == 1
    finally:
        mgr.shutdown("bye", timeout=5)
        await bnc.stop()


async def test_server_command_never_connects_every_xbnc_network_by_itself(tmp_path):
    """``user:password`` is an ordinary server password, and an xBNC login without a network asks for it: only
    the xBNC form, with its box ticked, connects every network of an account."""
    import queue
    from xirc.config.secrets import SecretStore
    from xirc.config.settings import Config, ConfigStore
    from xirc.core.manager import Manager
    cfg = Config(networks=[NetworkConfig(name="Local", servers=[ServerEntry("127.0.0.1", 1, False)], nick="ana",
                                         reconnect=False)])
    events = queue.Queue()
    mgr = Manager(cfg, ConfigStore(tmp_path / "cfg"), SecretStore(use_keyring=False), events.put, None, None,
                  data_dir=tmp_path / "data")
    mgr.start()
    try:
        mgr.execute(cfg.networks[0].id, "", "/server 127.0.0.1 2 alice:secret")
        await asyncio.sleep(0.5)
        plain = next(n for n in cfg.networks if n.name == "127.0.0.1")
        assert plain.kind == "irc" and mgr.secrets.get(plain.id, "server_password") == "alice:secret"
        mgr.execute(cfg.networks[0].id, "", "/server 127.0.0.2 6697 alice@portatil:secret")
        await asyncio.sleep(0.5)
        assert not any(n.kind == "xbnc" for n in cfg.networks)
        assert all(not n.bnc_all_networks for n in cfg.networks)
    finally:
        mgr.shutdown("bye", timeout=5)


async def test_unencrypted_warning_once_per_network():
    """The warning about an unencrypted connection is shown once; reconnections do not repeat it."""
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.start()
    await connected(rec)
    await srv.drop()                                  # the server closes the connection: xIRC reconnects
    for _ in range(80):
        if len([e for e in rec.events if isinstance(e, ev.ConnectionStateChanged)
                and e.state == ConnState.CONNECTED]) >= 2:
            break
        await asyncio.sleep(0.1)
    assert len([e for e in rec.events if isinstance(e, ev.ConnectionStateChanged)
                and e.state == ConnState.CONNECTED]) >= 2          # it really reconnected
    warnings = [l for l in rec.lines() if "conexión sin cifrar" in l.text]
    assert len(warnings) == 1
    await s.disconnect()
    await srv.stop()


def test_quit_message_says_version_and_site():
    from xirc import __version__
    from xirc.config.settings import config_from_dict, default_quit_message
    assert default_quit_message() == f"xIRC v{__version__} - https://irc.xbnc.org"
    cfg = config_from_dict({"version": 2, "preferences": {"quit_message": "xIRC"}})
    assert cfg.preferences.quit_message == ""                 # the 1.0.0 default becomes the automatic one
    cfg = config_from_dict({"version": 2, "preferences": {"quit_message": "hasta luego"}})
    assert cfg.preferences.quit_message == "hasta luego"      # your own message stays
