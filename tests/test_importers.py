"""Moving to xIRC from HexChat or mIRC keeps the servers, nicks, channels, commands, passwords and aliases."""
from __future__ import annotations

from xirc.config.secrets import SecretStore
from xirc.config.settings import Config
from xirc.core import importers

SERVLIST = """v=2.16.2

N=ExampleNet
I=alice
i=alice_
U=alice
R=Alice Example
P=s3cret-pass
L=6
F=12
D=0
S=irc.example.org/+6697
S=irc2.example.org/6667
C=MODE alice +x
J=#xirc
J=#private,thekey

N=SecondNet
F=2
S=irc.other.example
"""


def test_hexchat(tmp_path):
    (tmp_path / "servlist.conf").write_text(SERVLIST, encoding="utf-8")
    (tmp_path / "hexchat.conf").write_text("irc_nick1 = globalnick\nirc_nick2 = globalnick_\nirc_user_name = gu\n"
                                           "irc_real_name = Global Name\n", encoding="utf-8")
    r = importers.import_hexchat(tmp_path)
    a, b = (i.network for i in r.networks)
    assert [(s.host, s.port, s.tls) for s in a.servers] == [("irc.example.org", 6697, True),
                                                            ("irc2.example.org", 6667, True)]   # F=4: TLS for all
    assert (a.nick, a.alt_nicks, a.username, a.realname) == ("alice", ["alice_"], "alice", "Alice Example")
    assert a.autojoin == ["#xirc", "#private thekey"] and a.perform == ["MODE alice +x"] and a.autoconnect
    assert a.auth_method == "sasl_plain" and r.networks[0].password_kind == "auth_password"
    assert "s3cret-pass" not in repr(a)                   # the password is apart, never in the configuration
    assert (b.nick, b.realname, b.servers[0].tls, b.servers[0].port) == ("globalnick", "Global Name", False, 6667)


def test_mirc(tmp_path):
    (tmp_path / "mirc.ini").write_text("[mirc]\nnick=mnick\nanick=mnick2\nuser=M Real\n", encoding="utf-8")
    (tmp_path / "servers.ini").write_text(
        "[servers]\nn0=ExampleNet: RandomSERVER:irc.example.org:+6697GROUP:ExampleNet\n"
        "n1=ExampleNet: TwoSERVER:irc2.example.org:6660-6669,7000GROUP:ExampleNet\n"
        "n2=SoloSERVER:irc.solo.example:6667GROUP:SoloNet\n", encoding="utf-8")
    (tmp_path / "aliases.ini").write_text("[aliases]\nn0=/j /join #$1\nn1=op /mode # +o $1\n"
                                          "n2=hi /msg # hola | /me saluda\nn3=big { echo uno }\n", encoding="utf-8")
    r = importers.import_mirc(tmp_path)
    nets = {i.network.name: i.network for i in r.networks}
    assert [(s.host, s.port, s.tls) for s in nets["ExampleNet"].servers] == [("irc.example.org", 6697, True),
                                                                             ("irc2.example.org", 6660, False)]
    assert nets["SoloNet"].nick == "mnick" and nets["SoloNet"].alt_nicks == ["mnick2"]
    assert r.aliases == {"j": "/join #$1", "op": "/mode $chan +o $1", "hi": "/msg $chan hola\n/me saluda"}
    assert any("big" in s for s in r.skipped)


def test_apply_keeps_what_you_have(tmp_path):
    (tmp_path / "servlist.conf").write_text(SERVLIST, encoding="utf-8")
    cfg = Config()
    secrets = SecretStore(use_keyring=False)
    r = importers.import_hexchat(tmp_path)
    added, skipped = importers.apply_import(r, cfg, secrets)
    assert [n.name for n in added] == ["ExampleNet", "SecondNet"] and not skipped
    assert secrets.get(added[0].id, "auth_password") == "s3cret-pass"
    again, skipped = importers.apply_import(importers.import_hexchat(tmp_path), cfg, secrets)
    assert not again and skipped == ["ExampleNet", "SecondNet"]          # importing twice adds nothing
    cfg.aliases["j"] = "/join $*"
    r.aliases = {"j": "/join #$1", "new": "/echo hi"}
    importers.apply_import(r, cfg, secrets)
    assert cfg.aliases["j"] == "/join $*" and cfg.aliases["new"] == "/echo hi"


def test_missing_folder(tmp_path):
    r = importers.import_hexchat(tmp_path / "nothing")
    assert not r.networks and r.skipped
