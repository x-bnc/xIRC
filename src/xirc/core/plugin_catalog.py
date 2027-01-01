"""Plugin catalog: a JSON index of plugins that can be installed from inside xIRC.

Index format (``index.json``)::

    {"catalog": 1,
     "plugins": [{"id": "dados", "name": "Dados", "version": "1.0", "description": "...",
                  "author": "...", "language": "lua", "file": "dados.lua",
                  "url": "https://.../dados.lua", "sha256": "<64 hex>",
                  "permissions": ["commands", "read", "send"], "api": 1, "homepage": "https://..."}]}

Every download is HTTPS-only, size limited and must match the sha256 published in the index; the
installed file must declare exactly the permissions shown in the catalog. ``scripts/build_catalog.py``
generates an index from a folder of plugins.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .. import __version__
from ..i18n import _

MAX_INDEX = 2 * 1024 * 1024
MAX_PLUGIN = 1024 * 1024
LANG_EXT = {"python": ".py", "lua": ".lua", "javascript": ".js", "js": ".js"}
TIMEOUT = 15


class CatalogError(Exception):
    pass


@dataclass
class CatalogEntry:
    id: str
    name: str
    version: str
    description: str
    language: str
    file: str
    url: str
    sha256: str
    permissions: list[str] = field(default_factory=list)
    api: int = 1
    author: str = ""
    homepage: str = ""


def _get(url: str, limit: int) -> bytes:
    if not url.startswith("https://") and not url.startswith("http://127.0.0.1"):
        raise CatalogError(_("Solo se permiten direcciones https://"))
    req = urllib.request.Request(url, headers={"User-Agent": f"xIRC/{__version__} (plugin catalog)"})
    try:
        # Scheme checked above.
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # nosec B310
            data = r.read(limit + 1)
    except OSError as exc:
        raise CatalogError(_('No se pudo descargar {url}: {exc}').format(url=url, exc=exc)) from exc
    if len(data) > limit:
        raise CatalogError(_("El archivo es demasiado grande"))
    return data


def parse_index(data: bytes, base_url: str = "") -> list[CatalogEntry]:
    from .plugins import API_VERSION, PERMISSIONS
    try:
        doc = json.loads(data)
    except ValueError as exc:
        raise CatalogError(_("El catálogo no es un JSON válido")) from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("plugins"), list):
        raise CatalogError(_("El catálogo no tiene la lista «plugins»"))
    out = []
    for i, p in enumerate(doc["plugins"]):
        try:
            e = CatalogEntry(id=str(p["id"]), name=str(p.get("name") or p["id"]), version=str(p.get("version", "")),
                             description=str(p.get("description", "")), language=str(p.get("language", "python")).lower(),
                             file=str(p.get("file") or ""), url=str(p["url"]), sha256=str(p["sha256"]).lower(),
                             permissions=[str(x) for x in p.get("permissions", [])], api=int(p.get("api", 1)),
                             author=str(p.get("author", "")), homepage=str(p.get("homepage", "")))
        except (KeyError, TypeError, ValueError) as exc:
            raise CatalogError(_('Entrada {x} del catálogo incompleta: {exc}').format(x=i + 1, exc=exc)) from exc
        if not re.fullmatch(r"[a-z0-9_]{1,40}", e.id):
            raise CatalogError(_('Identificador de plugin no válido: {id!r}').format(id=e.id))
        if e.language not in LANG_EXT:
            raise CatalogError(_('{id}: lenguaje no admitido ({language})').format(id=e.id, language=e.language))
        e.file = e.file or e.id + LANG_EXT[e.language]
        if Path(e.file).name != e.file or Path(e.file).stem != e.id or Path(e.file).suffix != LANG_EXT[e.language]:
            raise CatalogError(_('{id}: nombre de archivo no válido ({file})').format(id=e.id, file=e.file))
        if not re.fullmatch(r"[0-9a-f]{64}", e.sha256):
            raise CatalogError(_('{id}: suma sha256 no válida').format(id=e.id))
        if set(e.permissions) - set(PERMISSIONS):
            raise CatalogError(_("{id}: permisos desconocidos").format(id=e.id))
        if e.api > API_VERSION:
            continue                     # needs a newer xIRC: not offered
        if base_url and not e.url.startswith(("https://", "http://")):
            e.url = urllib.parse.urljoin(base_url, e.url)
        out.append(e)
    return out


def fetch_index(url: str) -> list[CatalogEntry]:
    return parse_index(_get(url, MAX_INDEX), url)


def declared_permissions(path: Path, suffix: str = "") -> list[str] | None:
    """Permissions declared by a plugin file (None = none declared, i.e. all)."""
    text = path.read_text(encoding="utf-8", errors="replace")
    suffix = suffix or path.suffix
    if suffix == ".py":
        m = re.search(r"^__plugin_permissions__\s*=\s*\[([^\]]*)\]", text, re.M)
    elif suffix == ".lua":
        m = re.search(r"permissions\s*=\s*\{([^}]*)\}", text)
    else:
        m = re.search(r"permissions\s*:\s*\[([^\]]*)\]", text)
    return sorted(re.findall(r"[\"']([a-z]+)[\"']", m.group(1))) if m else None


def install(entry: CatalogEntry, directory: Path) -> Path:
    data = _get(entry.url, MAX_PLUGIN)
    got = hashlib.sha256(data).hexdigest()
    if got != entry.sha256:
        raise CatalogError(_('La suma sha256 de {file} no coincide con el catálogo: no se instala').format(file=entry.file))
    directory.mkdir(parents=True, exist_ok=True)
    tmp = directory / f".{entry.file}.descarga"
    tmp.write_bytes(data)
    try:
        perms = declared_permissions(tmp, Path(entry.file).suffix)
        if perms is None or sorted(perms) != sorted(entry.permissions):
            raise CatalogError(_('{file} no declara los mismos permisos que muestra el catálogo: no se instala').format(file=entry.file))
        dest = directory / entry.file
        tmp.replace(dest)
    finally:
        if tmp.exists():
            tmp.unlink()
    try:
        dest.chmod(0o600)
    except OSError:
        pass
    return dest


def version_key(v: str) -> tuple:
    """'1.10' > '1.9'; text parts are ignored (plugins use simple numbers)."""
    return tuple(int(x) for x in re.findall(r"\d+", v or "")) or (0,)


@dataclass
class PluginUpdate:
    entry: CatalogEntry
    installed: str          # the version you have
    automatic: bool         # True: it asks for no permission the installed version did not have


def updates_for(entries: list[CatalogEntry], installed: dict[str, tuple[str, Path]]) -> list[PluginUpdate]:
    """The plugins of the catalog that you have in an older version. *installed*: id -> (version, file).
    An update that asks for new permissions is never automatic: you see what it asks for and decide."""
    out = []
    for e in entries:
        have = installed.get(e.id)
        if have is None or version_key(e.version) <= version_key(have[0]):
            continue
        old = declared_permissions(have[1]) if have[1].exists() else None
        auto = old is not None and set(e.permissions) <= set(old)
        out.append(PluginUpdate(e, have[0], auto))
    return out


import urllib.parse  # noqa: E402  (used by parse_index)
