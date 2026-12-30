"""Removes everything xIRC keeps for this user: saved passwords and keys in the system's password store,
settings, history, logs and the diagnostic log. Used by `xirc --purge` (and so by the uninstallers' --purge)."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from ..config.secrets import KINDS, SecretStore


def secret_owners(config) -> list[str]:
    """Every name a secret of this configuration is stored under."""
    owners = []
    for net in config.networks:
        owners.append(net.id)
        owners += [f"fish:{net.id}:{t.lower()}" for t in net.fish_targets]
    owners += ["upload:" + s.get("name", "") for s in config.preferences.upload_services if s.get("name")]
    from .xbnc import panel_token_owner
    owners += sorted({panel_token_owner(n.servers[0].host, n.bnc_user)
                      for n in config.networks if n.kind == "xbnc" and n.servers})       # panel API tokens
    return owners


def purge(paths, config, secrets: SecretStore) -> tuple[int, list[Path]]:
    """Deletes the secrets, then the folders. Returns (secrets asked to delete, folders removed)."""
    asked = 0
    for owner in secret_owners(config):
        for kind in KINDS:
            if secrets.get(owner, kind) is not None:
                asked += 1
            secrets.delete(owner, kind)
    removed = []
    folders = {paths.config, paths.data, paths.logs, paths.app_log.parent}
    for folder in sorted(folders, key=lambda p: len(p.parts), reverse=True):
        if folder.exists():
            _remove(folder, Path(sys.prefix).resolve())
            removed.append(folder)
    return asked, removed


def _remove(folder: Path, running: Path) -> None:
    """Delete *folder*, except the Python environment xIRC is running from when it lives inside it (install.sh
    and install.ps1 put it next to the data, in the same folder): the uninstaller removes that one afterwards."""
    folder = folder.resolve()
    if running != folder and folder not in running.parents:
        shutil.rmtree(folder)
        return
    for entry in folder.iterdir():
        if entry.resolve() == running or entry.resolve() in running.parents:
            continue
        if entry.is_dir() and not entry.is_symlink():
            _remove(entry, running)
        else:
            entry.unlink()
