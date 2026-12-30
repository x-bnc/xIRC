"""FiSH end-to-end encryption for channels and private messages.

Compatible with mIRC FiSH, HexChat FiSHLiM, WeeChat fish.py, irssi FiSH and xBNC's ``*crypt``:

* ``+OK *<base64>``  Blowfish-CBC: random 8-byte IV + ciphertext, standard base64 (recommended)
* ``+OK <blowcrypt>`` / ``mcps <blowcrypt>``  Blowfish-ECB with FiSH's own base64 (legacy)
* DH1080 key exchange in private: ``NOTICE nick :DH1080_INIT <pub> CBC`` / ``DH1080_FINISH <pub> CBC``

Security notes, shown to users too: FiSH protects the text from the IRC servers and from anyone
reading the traffic, but not who talks to whom, when, or nicks and channel names. Blowfish is old and
there is no forward secrecy; anyone with the key can read past messages. DH1080 is not authenticated:
compare the key fingerprint with the other person through another channel.
"""
from __future__ import annotations

import base64
import hashlib
import os
import struct

from cryptography.hazmat.decrepit.ciphers.algorithms import Blowfish
from cryptography.hazmat.primitives.ciphers import Cipher, modes
from ..i18n import _

B64_FISH = "./0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_FISH_INDEX = {c: i for i, c in enumerate(B64_FISH)}
PREFIXES = ("+OK ", "mcps ")

# DH1080 group (1080-bit safe prime used by every FiSH implementation), generator 2
DH1080_P = int(
    "FBE1022E23D213E8ACFA9AE8B9DFADA3EA6B7AC7A7B7E95AB5EB2DF858921FEADE95E6AC7BE7DE6ADBAB8A783E7AF7A"
    "7FA6A2B7BEB1E72EAE2B72F9FA2BFB2A2EFBEFAC868BADB3E828FA8BADFADA3E4CC1BE7E8AFE85E9698A783EB68FA07A"
    "77AB6AD7BEB618ACF9CA2897EB28A6189EFA07AB99A8A7FA9AE299EFA7BA66DEAFEFBEFBF0B7D8B", 16)
DH1080_G = 2
DH1080_Q = (DH1080_P - 1) // 2


class FishError(Exception):
    pass


# --------------------------------------------------------------------------- keys
def parse_key(value: str) -> tuple[bytes, str]:
    """"cbc:clave" / "ecb:clave" / "clave" (CBC) -> (key bytes, mode)."""
    mode = "cbc"
    low = value[:4].lower()
    if low in ("cbc:", "ecb:"):
        mode, value = low[:3], value[4:]
    key = value.encode("utf-8")
    if not 4 <= len(key) <= 56:
        raise FishError(_("La clave debe tener entre 4 y 56 bytes"))
    return key, mode


def fingerprint(key: bytes) -> str:
    """Short hash of a key to compare with the other person through another channel."""
    h = hashlib.sha256(key).hexdigest()[:20].upper()
    return " ".join(h[i:i + 4] for i in range(0, 20, 4))


# --------------------------------------------------------------------------- blowfish
def _pad(data: bytes) -> bytes:
    return data + b"\0" * (-len(data) % 8)


def _unpad(data: bytes) -> bytes:
    return data.split(b"\0", 1)[0]


def blowcrypt_b64encode(data: bytes) -> str:
    out = []
    for i in range(0, len(data), 8):
        left, right = struct.unpack(">LL", data[i:i + 8])
        for word in (right, left):
            for _ in range(6):
                out.append(B64_FISH[word & 0x3F])
                word >>= 6
    return "".join(out)


def blowcrypt_b64decode(text: str) -> bytes:
    text = text[:len(text) - len(text) % 12]
    out = bytearray()
    for i in range(0, len(text), 12):
        words = []
        for part in (text[i:i + 6], text[i + 6:i + 12]):
            w = 0
            for n, ch in enumerate(part):
                if ch not in _FISH_INDEX:
                    raise FishError(_("Texto cifrado no válido"))
                w |= _FISH_INDEX[ch] << (6 * n)
            words.append(w & 0xFFFFFFFF)
        right, left = words
        out += struct.pack(">LL", left, right)
    return bytes(out)


def encrypt(key: bytes, mode: str, text: str) -> str:
    data = _pad(text.encode("utf-8"))
    if mode == "ecb":
        # FiSH ECB, kept only for compatibility with old clients; CBC is the default.
        enc = Cipher(Blowfish(key), modes.ECB()).encryptor()  # nosec B305
        return "+OK " + blowcrypt_b64encode(enc.update(data) + enc.finalize())
    iv = os.urandom(8)
    enc = Cipher(Blowfish(key), modes.CBC(iv)).encryptor()
    return "+OK *" + base64.b64encode(iv + enc.update(data) + enc.finalize()).decode()


def decrypt(key: bytes, text: str) -> str:
    """Decrypt "+OK ..." / "mcps ..." (CBC when the payload starts with "*")."""
    for p in PREFIXES:
        if text.startswith(p):
            payload = text[len(p):].strip()
            break
    else:
        raise FishError(_("El mensaje no está cifrado con FiSH"))
    try:
        if payload.startswith("*"):
            raw = base64.b64decode(payload[1:] + "=" * (-len(payload[1:]) % 4))
            if len(raw) < 16 or len(raw) % 8:
                raise FishError(_("Texto cifrado CBC incompleto"))
            dec = Cipher(Blowfish(key), modes.CBC(raw[:8])).decryptor()
            plain = dec.update(raw[8:]) + dec.finalize()
        else:
            raw = blowcrypt_b64decode(payload)
            if not raw:
                raise FishError(_("Texto cifrado vacío"))
            # FiSH ECB, kept only for compatibility with old clients; CBC is the default.
            dec = Cipher(Blowfish(key), modes.ECB()).decryptor()  # nosec B305
            plain = dec.update(raw) + dec.finalize()
    except (ValueError, base64.binascii.Error) as exc:
        raise FishError(_('No se pudo descifrar: {exc}').format(exc=exc)) from exc
    return _unpad(plain).decode("utf-8", errors="replace").replace("\r", "").replace("\n", " ")


def is_encrypted(text: str) -> bool:
    return text.startswith(PREFIXES)


def max_plain_bytes(budget: int, mode: str) -> int:
    """Largest plaintext (bytes) whose encrypted form fits in *budget* bytes of IRC text."""
    if mode == "ecb":
        blocks = (budget - 4) // 12
        return max(8, blocks * 8)
    # "+OK *" + base64(8 + 8*n)
    chars = budget - 5
    raw = chars // 4 * 3
    blocks = (raw - 8) // 8
    return max(8, blocks * 8)


# --------------------------------------------------------------------------- DH1080
def dh1080_b64encode(data: bytes) -> str:
    """Base64 as FiSH sends it: no "=" padding; when none was needed an "A" is appended."""
    s = base64.b64encode(data).decode()
    return s.split("=", 1)[0] if "=" in s else s + "A"


def dh1080_b64decode(text: str) -> bytes:
    if len(text) % 4 == 1 and text.endswith("A"):
        text = text[:-1]
    try:
        return base64.b64decode(text + "=" * (-len(text) % 4), validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise FishError(_("Clave pública DH1080 no válida")) from exc


def _int_to_bytes(n: int) -> bytes:
    return n.to_bytes((n.bit_length() + 7) // 8, "big")


class DH1080:
    def __init__(self):
        while True:
            self.private = int.from_bytes(os.urandom(135), "big") % DH1080_P
            self.public = pow(DH1080_G, self.private, DH1080_P)
            if 2 <= self.public <= DH1080_P - 2 and pow(self.public, DH1080_Q, DH1080_P) == 1:
                break

    def public_b64(self) -> str:
        return dh1080_b64encode(_int_to_bytes(self.public))

    def shared_key(self, other_b64: str) -> str:
        other = int.from_bytes(dh1080_b64decode(other_b64), "big")
        if not 2 <= other <= DH1080_P - 2 or pow(other, DH1080_Q, DH1080_P) != 1:
            raise FishError(_("La clave pública recibida no es válida"))
        secret = pow(other, self.private, DH1080_P)
        return dh1080_b64encode(hashlib.sha256(_int_to_bytes(secret)).digest())


def parse_dh1080(text: str) -> tuple[str, str, bool] | None:
    """NOTICE text -> ("INIT"|"FINISH", public key, cbc) or None."""
    parts = text.split()
    if len(parts) < 2:
        return None
    cmd = parts[0]
    cbc = len(parts) > 2 and parts[2].upper() == "CBC"
    if cmd == "DH1080_INIT_CBC":
        return "INIT", parts[1], True
    if cmd in ("DH1080_INIT", "DH1080_FINISH"):
        return cmd[7:], parts[1], cbc
    return None
