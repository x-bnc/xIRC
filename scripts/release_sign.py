"""Sign xIRC releases for the in-app updater (Ed25519).

    python scripts/release_sign.py keygen  [--out xirc-update.key]   # once; keep the key secret
    python scripts/release_sign.py sign    dist/SHA256SUMS           # writes dist/SHA256SUMS.sig
    python scripts/release_sign.py verify  dist/SHA256SUMS PUBLIC_KEY

The private key is read from $XIRC_UPDATE_SIGNING_KEY (base64) or from --key FILE.
Put the printed public key in src/xirc/core/update_keys.py.
"""
from __future__ import annotations

import argparse
import base64
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def _raw_pub(priv: Ed25519PrivateKey) -> str:
    return base64.b64encode(priv.public_key().public_bytes(serialization.Encoding.Raw,
                                                           serialization.PublicFormat.Raw)).decode()


def _load(args) -> Ed25519PrivateKey:
    data = Path(args.key).read_text(encoding="utf-8").strip() if args.key else os.environ.get("XIRC_UPDATE_SIGNING_KEY", "").strip()
    if not data:
        sys.exit("Falta la clave privada: --key FICHERO o XIRC_UPDATE_SIGNING_KEY")
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(data))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("keygen")
    k.add_argument("--out", default="xirc-update.key")
    s = sub.add_parser("sign")
    s.add_argument("file")
    s.add_argument("--key")
    v = sub.add_parser("verify")
    v.add_argument("file")
    v.add_argument("public_key")
    args = ap.parse_args()
    if args.cmd == "keygen":
        priv = Ed25519PrivateKey.generate()
        raw = priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                 serialization.NoEncryption())
        out = Path(args.out)
        if out.exists():
            sys.exit(f"{out} ya existe: no se sobrescribe")
        out.write_text(base64.b64encode(raw).decode() + "\n", encoding="utf-8")
        os.chmod(out, 0o600)
        print(f"Clave privada guardada en {out} (no la subas al repositorio).")
        print(f"Clave pública (para src/xirc/core/update_keys.py): {_raw_pub(priv)}")
    elif args.cmd == "sign":
        priv = _load(args)
        data = Path(args.file).read_bytes()
        sig = base64.b64encode(priv.sign(data)).decode()
        Path(args.file + ".sig").write_text(sig + "\n", encoding="utf-8")
        print(f"Firmado: {args.file}.sig (clave pública {_raw_pub(priv)})")
    else:
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(args.public_key)).verify(
                base64.b64decode(Path(args.file + ".sig").read_text(encoding="utf-8").strip()), Path(args.file).read_bytes())
        except Exception as exc:  # noqa: BLE001
            sys.exit(f"Firma NO válida: {exc}")
        print("Firma válida")


if __name__ == "__main__":
    main()
