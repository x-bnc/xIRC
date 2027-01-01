"""Update checking and installation from GitHub releases.

* check_for_update() asks the GitHub API for the newest release of the
  configured repository (stable, or beta = pre-releases too).
* download_verified() downloads an asset and verifies it against the release's
  SHA256SUMS file; nothing is installed unless the checksum matches. When a release
  public key is configured, SHA256SUMS must also carry a valid Ed25519 signature
  (SHA256SUMS.sig), so a modified release on GitHub is rejected too.
* install_wheel() upgrades an installation made with install.sh / pip by
  installing the verified wheel into the running interpreter's environment.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .. import __version__
from ..i18n import _

log = logging.getLogger(__name__)
API = os.environ.get("XIRC_UPDATE_API", "https://api.github.com")
USER_AGENT = f"xIRC/{__version__} (update check)"
TIMEOUT = 15


class UpdateError(Exception):
    pass


@dataclass
class ReleaseInfo:
    version: str
    tag: str
    notes: str
    url: str
    prerelease: bool
    assets: dict[str, str] = field(default_factory=dict)   # name -> download url
    signed: bool = False                                    # set by download_verified()


def public_keys(extra: str = "") -> list[bytes]:
    from .update_keys import TRUSTED_KEYS
    out = []
    for k in [*TRUSTED_KEYS, *(x for x in re.split(r"[\s,]+", extra or "") if x)]:
        try:
            raw = base64.b64decode(k, validate=True)
        except ValueError as exc:
            raise UpdateError(_('Clave pública de actualizaciones no válida: {x}…').format(x=k[:12])) from exc
        if len(raw) != 32:
            raise UpdateError(_('Clave pública de actualizaciones no válida: {x}…').format(x=k[:12]))
        out.append(raw)
    return out


def verify_signature(data: bytes, signature: bytes, keys: list[bytes]) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    sig = signature.strip()
    try:
        sig = base64.b64decode(sig, validate=True) if len(sig) != 64 else sig
    except ValueError:
        return False
    for k in keys:
        try:
            Ed25519PublicKey.from_public_bytes(k).verify(sig, data)
            return True
        except InvalidSignature:
            continue
    return False


def parse_version(v: str) -> tuple:
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)(?:-?(alpha|beta|rc)\.?(\d*))?", v.strip(), re.I)
    if not m:
        return (0, 0, 0, 0, 0)
    pre = {"alpha": 1, "beta": 2, "rc": 3}.get((m.group(4) or "").lower(), 9)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), pre, int(m.group(5) or 0))


def _get(url: str, limit: int = 5_000_000) -> bytes:
    if not url.startswith("https://") and not url.startswith(API):
        raise UpdateError(_("Solo se permiten descargas HTTPS"))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    try:
        # Scheme checked above.
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # nosec B310
            data = r.read(limit + 1)
    except OSError as exc:
        raise UpdateError(_('No se pudo consultar {url}: {exc}').format(url=url, exc=exc)) from exc
    if len(data) > limit:
        raise UpdateError(_("Respuesta demasiado grande"))
    return data


def check_for_update(repo: str, channel: str = "stable", current: str = __version__) -> ReleaseInfo | None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo or ""):
        raise UpdateError(_("Repositorio de actualizaciones no válido (formato usuario/repositorio)"))
    try:
        releases = json.loads(_get(f"{API}/repos/{repo}/releases?per_page=20"))
    except json.JSONDecodeError as exc:
        raise UpdateError(_("Respuesta de GitHub no válida")) from exc
    if not isinstance(releases, list):
        raise UpdateError(str(releases.get("message", _("Respuesta inesperada"))) if isinstance(releases, dict) else "?")
    best: ReleaseInfo | None = None
    for r in releases:
        if r.get("draft") or (r.get("prerelease") and channel != "beta"):
            continue
        tag = str(r.get("tag_name", ""))
        info = ReleaseInfo(tag.lstrip("v"), tag, str(r.get("body") or ""), str(r.get("html_url") or ""),
                           bool(r.get("prerelease")),
                           {a.get("name", ""): a.get("browser_download_url", "") for a in r.get("assets", [])})
        if best is None or parse_version(info.version) > parse_version(best.version):
            best = info
    if best and parse_version(best.version) > parse_version(current):
        return best
    return None


def download_verified(info: ReleaseInfo, asset: str, dest_dir: Path, extra_keys: str = "") -> Path:
    if asset not in info.assets:
        raise UpdateError(_('La versión {version} no incluye {asset}').format(version=info.version, asset=asset))
    sums_name = next((n for n in info.assets if n.upper() in ("SHA256SUMS", "SHA256SUMS.TXT")), None)
    if not sums_name:
        raise UpdateError(_("La versión no publica SHA256SUMS: no se puede verificar la descarga"))
    raw_sums = _get(info.assets[sums_name])
    keys = public_keys(extra_keys)
    if keys:
        sig_name = next((n for n in info.assets if n.upper() == sums_name.upper() + ".SIG"), None)
        if not sig_name:
            raise UpdateError(_("La versión no está firmada (falta SHA256SUMS.sig): descarga rechazada"))
        if not verify_signature(raw_sums, _get(info.assets[sig_name], limit=4096), keys):
            raise UpdateError(_("La firma de la versión no es válida: descarga rechazada"))
        info.signed = True
    sums = raw_sums.decode("utf-8", "replace")
    expected = None
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == asset:
            expected = parts[0].lower()
    if not expected or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise UpdateError(_('SHA256SUMS no contiene {asset}').format(asset=asset))
    data = _get(info.assets[asset], limit=300_000_000)
    got = hashlib.sha256(data).hexdigest()
    if got != expected:
        raise UpdateError(_('La suma SHA-256 de {asset} no coincide: descarga rechazada').format(asset=asset))
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / Path(asset).name
    path.write_bytes(data)
    return path


def install_wheel(wheel: Path) -> None:
    """pip-install a verified wheel into the current environment (install.sh / venv installs)."""
    if not wheel.name.endswith(".whl"):
        raise UpdateError(_("Solo se pueden instalar paquetes .whl"))
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--upgrade", str(wheel)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise UpdateError(_("pip no pudo instalar la actualización:\n") + (r.stderr or r.stdout)[-2000:])


def can_self_update() -> bool:
    """True when this installation can install a release by itself (see selfupdate.py for each kind)."""
    from .selfupdate import install_kind
    return install_kind() != "manual"
