"""TLS certificate fingerprints and trust-on-first-use (TOFU) pins.

A certificate that fails normal verification (for example the self-signed
certificate of an xBNC installed with an IP address) is only accepted when the
user explicitly trusts its SHA-256 fingerprint. From then on the connection is
accepted only while the server presents exactly that certificate.
"""
from __future__ import annotations

import hashlib
import json
import logging
import ssl
import time
from pathlib import Path

from ..config.settings import write_json_atomic
from ..i18n import _

log = logging.getLogger(__name__)


def fingerprint(der: bytes) -> str:
    h = hashlib.sha256(der).hexdigest().upper()
    return ":".join(h[i:i + 2] for i in range(0, len(h), 2))


def normalize_fp(fp: str) -> str:
    clean = "".join(c for c in fp.upper() if c in "0123456789ABCDEF")
    if len(clean) != 64:
        raise ValueError(_("Una huella SHA-256 tiene 64 caracteres hexadecimales"))
    return ":".join(clean[i:i + 2] for i in range(0, 64, 2))


def describe_cert(der: bytes) -> dict:
    """Subject/issuer/validity of a DER certificate (best effort, stdlib only)."""
    info = {"fingerprint": fingerprint(der)}
    try:
        import tempfile
        import os
        pem = ssl.DER_cert_to_PEM_cert(der)
        with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as fh:
            fh.write(pem)
            name = fh.name
        try:
            decoded = ssl._ssl._test_decode_cert(name)  # type: ignore[attr-defined]
        finally:
            os.unlink(name)
        info["subject"] = ", ".join("=".join(x) for rdn in decoded.get("subject", ()) for x in rdn)
        info["issuer"] = ", ".join("=".join(x) for rdn in decoded.get("issuer", ()) for x in rdn)
        info["not_after"] = decoded.get("notAfter", "")
        info["san"] = ", ".join(v for _k, v in decoded.get("subjectAltName", ()))
    except Exception:  # pragma: no cover - informational only
        pass
    return info


class KnownHosts:
    def __init__(self, path: Path | None):
        self.path = path
        self.pins: dict[str, dict] = {}
        if path and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self.pins = {k: v for k, v in data.items() if isinstance(v, dict) and "fingerprint" in v}
            except (OSError, json.JSONDecodeError) as exc:
                log.warning("No se pudo leer known_hosts: %s", exc)

    @staticmethod
    def key(host: str, port: int) -> str:
        return f"{host.lower()}:{port}"

    def pinned(self, host: str, port: int) -> str | None:
        entry = self.pins.get(self.key(host, port))
        return entry["fingerprint"] if entry else None

    def trust(self, host: str, port: int, fp: str) -> None:
        self.pins[self.key(host, port)] = {"fingerprint": normalize_fp(fp), "added": int(time.time())}
        self._save()

    def forget(self, host: str, port: int) -> bool:
        if self.pins.pop(self.key(host, port), None) is not None:
            self._save()
            return True
        return False

    def _save(self) -> None:
        if self.path:
            write_json_atomic(self.path, self.pins)
