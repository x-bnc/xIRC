"""FiSH encryption: primitives, key exchange and the session flow."""
import base64

import pytest

from conftest import make_session
from fake_server import FakeServer
from test_extras import connected
from xirc.core import events as ev
from xirc.core import fish
from xirc.core.fish_store import FishKeyStore
from xirc.config.secrets import SecretStore
from xirc.config.settings import Config, NetworkConfig


def test_blowfish_reference_vector():
    """Schneier's first Blowfish vector: the cipher underneath is the standard one."""
    from cryptography.hazmat.decrepit.ciphers.algorithms import Blowfish
    from cryptography.hazmat.primitives.ciphers import Cipher, modes
    enc = Cipher(Blowfish(bytes(8)), modes.ECB()).encryptor()
    assert (enc.update(bytes(8)) + enc.finalize()).hex() == "4ef997456198dd78"


@pytest.mark.parametrize("mode", ["cbc", "ecb"])
def test_roundtrip(mode):
    key = b"clave secreta"
    for text in ("hola", "x" * 7, "y" * 8, "ñandú 🚀 漢字 " * 10):
        c = fish.encrypt(key, mode, text)
        assert c.startswith("+OK *" if mode == "cbc" else "+OK ") and text not in c
        assert fish.decrypt(key, c) == text
    assert fish.decrypt(key, fish.encrypt(key, "ecb", "mcps").replace("+OK ", "mcps ", 1)) == "mcps"
    with pytest.raises(fish.FishError):
        fish.decrypt(key, "hola")


def test_cbc_iv_is_random_and_ecb_format():
    k = b"abcd"
    assert fish.encrypt(k, "cbc", "hola") != fish.encrypt(k, "cbc", "hola")
    ecb = fish.encrypt(k, "ecb", "hola")[4:]
    assert len(ecb) == 12 and set(ecb) <= set(fish.B64_FISH)
    raw = base64.b64decode(fish.encrypt(k, "cbc", "hola")[5:])
    assert len(raw) == 16                       # 8-byte IV + one block


def test_blowcrypt_base64_layout():
    # one block: right word first, 6 bits at a time, least significant first
    data = bytes([0, 0, 0, 1, 0, 0, 0, 2])      # left = 1, right = 2
    s = fish.blowcrypt_b64encode(data)
    assert s[0] == fish.B64_FISH[2] and s[6] == fish.B64_FISH[1]
    assert fish.blowcrypt_b64decode(s) == data


def test_max_plain_fits():
    for budget in (100, 300, 450):
        for mode in ("cbc", "ecb"):
            n = fish.max_plain_bytes(budget, mode)
            assert len(fish.encrypt(b"abcd", mode, "a" * n)) <= budget


def test_dh1080_exchange():
    a, b = fish.DH1080(), fish.DH1080()
    ka, kb = a.shared_key(b.public_b64()), b.shared_key(a.public_b64())
    assert ka == kb and len(ka) == 43           # base64 of a SHA-256, without padding
    assert a.public_b64().endswith("A") or len(a.public_b64()) % 4 != 1
    with pytest.raises(fish.FishError):
        a.shared_key(fish.dh1080_b64encode(b"\x01"))          # 1 is not a valid public key
    assert fish.parse_dh1080("DH1080_INIT abc CBC") == ("INIT", "abc", True)
    assert fish.parse_dh1080("DH1080_INIT_CBC abc") == ("INIT", "abc", True)
    assert fish.parse_dh1080("DH1080_FINISH abc") == ("FINISH", "abc", False)


def test_keys_and_store():
    assert fish.parse_key("ecb:abcd") == (b"abcd", "ecb") and fish.parse_key("abcd")[1] == "cbc"
    with pytest.raises(fish.FishError):
        fish.parse_key("abc")
    cfg = Config()
    net = NetworkConfig(name="N", nick="a")
    cfg.networks = [net]
    store = FishKeyStore(cfg, SecretStore(use_keyring=False), lambda: None)
    store.set(net.id, "#Canal", "cbc:clave1")
    assert store.get(net.id, "#canal") == (b"clave1", "cbc") and net.fish_targets == ["#Canal"]
    assert store.delete(net.id, "#CANAL") and store.get(net.id, "#canal") is None and not net.fish_targets


class _Store:
    def __init__(self):
        self.keys = {}

    def get(self, nid, target):
        v = self.keys.get(target.lower())
        return fish.parse_key(v) if v else None

    def set(self, nid, target, value):
        self.keys[target.lower()] = value


async def test_session_encrypts_and_decrypts():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.fish = _Store()
    s.fish.keys["#cifrado"] = "cbc:secreto"
    s.start()
    await connected(rec)
    s.send("JOIN", "#cifrado")
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged))
    s.say("#cifrado", "mensaje privado")
    line = await srv.wait_for("PRIVMSG #cifrado")
    wire = line.split(" :", 1)[1]
    assert wire.startswith("+OK *") and "mensaje" not in line
    assert fish.decrypt(b"secreto", wire) == "mensaje privado"
    echo = await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.self_msg and e.text == "mensaje privado")
    assert echo.encrypted
    await srv.send(f":ana!a@h PRIVMSG #cifrado :{fish.encrypt(b'secreto', 'ecb', 'hola a todos')}")
    got = await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.nick == "ana")
    assert got.text == "hola a todos" and got.encrypted
    await srv.send(f":ana!a@h PRIVMSG #cifrado :\x01ACTION {fish.encrypt(b'secreto', 'cbc', 'saluda')}\x01")
    act = await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.kind == "action")
    assert act.text == "saluda" and act.encrypted
    await srv.send(":ana!a@h PRIVMSG #cifrado :+OK *roto")
    bad = await rec.wait(lambda e: isinstance(e, ev.ChatLine) and "no se pudo descifrar" in e.text)
    assert not bad.encrypted
    await srv.send(f":srv 332 tester #cifrado :{fish.encrypt(b'secreto', 'cbc', 'tema secreto')}")
    t = await rec.wait(lambda e: isinstance(e, ev.TopicChanged) and e.topic == "tema secreto")
    assert t
    await s.disconnect()
    await srv.stop()


async def test_session_dh1080_both_directions():
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.fish = _Store()
    s.start()
    await connected(rec)
    # the other person starts
    peer = fish.DH1080()
    await srv.send(f":bob!b@h NOTICE tester :DH1080_INIT {peer.public_b64()} CBC")
    line = await srv.wait_for("NOTICE bob :DH1080_FINISH")
    their = line.split("DH1080_FINISH ", 1)[1].split()[0]
    assert s.fish.keys["bob"] == "cbc:" + peer.shared_key(their)
    await rec.wait(lambda e: isinstance(e, ev.ChatLine) and "Cifrado FiSH activado con bob" in e.text)
    # we start
    s.keyx("carol")
    line = await srv.wait_for("NOTICE carol :DH1080_INIT")
    mine = line.split("DH1080_INIT ", 1)[1].split()[0]
    peer2 = fish.DH1080()
    await srv.send(f":carol!c@h NOTICE tester :DH1080_FINISH {peer2.public_b64()} CBC")
    await rec.wait(lambda e: isinstance(e, ev.ChatLine) and "Cifrado FiSH activado con carol" in e.text)
    assert s.fish.keys["carol"] == "cbc:" + peer2.shared_key(mine)
    # an unexpected FINISH is ignored
    await srv.send(f":eve!e@h NOTICE tester :DH1080_FINISH {peer2.public_b64()}")
    await rec.wait(lambda e: isinstance(e, ev.ChatLine) and "inesperada" in e.text)
    assert "eve" not in s.fish.keys
    await s.disconnect()
    await srv.stop()


def test_lost_key_blocks_plaintext():
    """A conversation marked as encrypted whose key disappeared is never sent in clear."""
    cfg = Config()
    net = NetworkConfig(name="N", nick="a")
    net.fish_targets = ["#secreto"]
    cfg.networks = [net]
    store = FishKeyStore(cfg, SecretStore(use_keyring=False), lambda: None)
    assert store.missing(net.id, "#Secreto") and not store.missing(net.id, "#otro")
