"""Install a new xIRC release on every kind of installation.

``updates.py`` finds the release on GitHub and downloads a package only after checking SHA256SUMS and the
maintainers' Ed25519 signature. This module decides which package fits the running installation and how to
put it in place:

=====================  ==========================================  ==============================================
installation           package                                     how it is installed
=====================  ==========================================  ==============================================
install.sh (venv)      ``xirc-X.Y.Z-py3-none-any.whl``             pip in the same environment, on the next start
.deb (/opt/xirc)       ``xirc_X.Y.Z_amd64.deb``                    ``pkexec apt-get install`` (asks the password)
Linux executable       ``xirc-X.Y.Z-linux-x86_64.tar.gz``           its folder is replaced when xIRC closes
Windows installer      ``xIRC-X.Y.Z-setup.exe``                    the installer runs when xIRC closes
Windows portable       ``xIRC-X.Y.Z-windows-portable.zip``         its folder is replaced when xIRC closes;
                                                                   ``xirc-data`` (your settings) is never touched
macOS app              ``xIRC-X.Y.Z.dmg``                          the app is replaced when xIRC closes
=====================  ==========================================  ==============================================

Archives are unpacked with checks against paths that leave the target folder. The replacing step runs from a
small script after xIRC has closed (a running program cannot replace its own files on Windows), and it opens
the new version when it is done.
"""
from __future__ import annotations

import os
import platform
import shlex
import shutil
import subprocess
import sys
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePath

from ..i18n import _
from .updates import UpdateError

DEB_PREFIX = Path("/opt/xirc")


@dataclass(frozen=True)
class Plan:
    kind: str           # venv | deb | linux | windows-installer | windows-portable | macos | manual
    asset: str          # file of the release to download ("" for manual)
    restart: bool       # True: xIRC closes to finish (the new version opens by itself)


def install_kind(frozen: bool | None = None, system: str | None = None, executable: str | None = None,
                 prefix: str | None = None, base_prefix: str | None = None) -> str:
    """What kind of installation is running (the arguments are for the tests)."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    system = system or platform.system()
    exe = Path(executable or sys.executable).resolve()
    prefix = Path(prefix or sys.prefix).resolve()
    base = Path(base_prefix or sys.base_prefix).resolve()
    if not frozen:
        if prefix == DEB_PREFIX.resolve():     # resolved like prefix (on Windows it gains a drive letter)
            return "deb"
        return "venv" if prefix != base else "manual"
    if system == "Windows":
        return "windows-portable" if (exe.parent / "portable.txt").exists() else "windows-installer"
    if system == "Darwin":
        return "macos" if app_bundle(exe) is not None else "manual"
    if system == "Linux":
        return "linux"
    return "manual"


def app_bundle(exe: Path) -> Path | None:
    """…/xIRC.app/Contents/MacOS/xirc -> …/xIRC.app"""
    for parent in exe.parents:
        if parent.suffix == ".app":
            return parent
    return None


def plan_for(version: str, assets: dict[str, str], kind: str | None = None) -> Plan:
    """The package of *version* that this installation needs, if the release publishes it."""
    kind = kind or install_kind()
    v = version.removeprefix("v")
    names = {
        "venv": f"xirc-{v}-py3-none-any.whl",
        "deb": f"xirc_{v}_amd64.deb",
        "linux": f"xirc-{v}-linux-x86_64.tar.gz",
        "windows-installer": f"xIRC-{v}-setup.exe",
        "windows-portable": f"xIRC-{v}-windows-portable.zip",
        "macos": f"xIRC-{v}.dmg",
    }
    if kind == "linux" and platform.machine().lower() not in ("x86_64", "amd64"):
        kind = "manual"                  # only x86_64 builds are published
    asset = names.get(kind, "")
    if not asset or asset not in assets:
        return Plan("manual", "", False)
    return Plan(kind, asset, kind != "venv")


# ------------------------------------------------------------------ archives
def safe_extract_zip(archive: Path, dest: Path) -> None:
    dest = dest.resolve()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            target = (dest / info.filename).resolve()
            if target != dest and dest not in target.parents:
                raise UpdateError(_("El paquete contiene una ruta no permitida: {name}").format(name=info.filename))
        z.extractall(dest)  # nosec B202 - every member was checked above


def safe_extract_tar(archive: Path, dest: Path) -> None:
    dest = dest.resolve()
    with tarfile.open(archive, "r:gz") as t:
        members = t.getmembers()
        for m in members:
            target = (dest / m.name).resolve()
            if (target != dest and dest not in target.parents) or m.isdev() or \
                    ((m.issym() or m.islnk()) and (os.path.isabs(m.linkname) or ".." in Path(m.linkname).parts)):
                raise UpdateError(_("El paquete contiene una ruta no permitida: {name}").format(name=m.name))
        if sys.version_info >= (3, 12):
            t.extractall(dest, filter="data")
        else:
            t.extractall(dest, members=members)  # nosec B202 - every member was checked above


def only_folder(directory: Path) -> Path:
    """The single top folder of an unpacked archive (xirc/ in the tar.gz, xIRC/ in the portable zip)."""
    items = [p for p in directory.iterdir() if not p.name.startswith(".")]
    if len(items) != 1 or not items[0].is_dir():
        raise UpdateError(_("El paquete no tiene la estructura esperada"))
    return items[0]


# ------------------------------------------------------------------ scripts that run after xIRC closes
def windows_portable_script(pid: int, new: PurePath, target: PurePath, exe: PurePath) -> str:
    """Copy the new files over the portable folder (keeping xirc-data), then open xIRC again."""
    return "\r\n".join([
        "@echo off",
        "rem xIRC update: waits for xIRC to close, replaces the program and opens it again",
        ":wait",
        f'tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul && (timeout /t 1 /nobreak >nul & goto wait)',
        f'robocopy "{new}" "{target}" /E /XD "{target / "xirc-data"}" /R:5 /W:1 /NFL /NDL /NJH /NJS >nul',
        f'if %ERRORLEVEL% GEQ 8 (echo xIRC: the update could not be copied & pause & exit /b 1)',
        f'start "" "{exe}"',
        f'rmdir /s /q "{new.parent}" 2>nul',
        "", ])


def windows_installer_script(pid: int, setup: PurePath, exe: PurePath) -> str:
    return "\r\n".join([
        "@echo off",
        "rem xIRC update: waits for xIRC to close, runs the installer (with its progress window) and opens xIRC",
        ":wait",
        f'tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul && (timeout /t 1 /nobreak >nul & goto wait)',
        f'start "" /wait "{setup}" /SILENT /SUPPRESSMSGBOXES /NOCANCEL /NORESTART',
        f'start "" "{exe}"',
        "", ])


def posix_replace_script(pid: int, new: PurePath, target: PurePath, relaunch: list[str], copy: str = "cp -a") -> str:
    """Replace *target* (a folder or an .app) with *new* once xIRC has closed, then open it again."""
    q = shlex.quote
    old = target.with_name(target.name + ".old-xirc")
    lines = [
        "#!/bin/sh",
        "# xIRC update: waits for xIRC to close, replaces the program and opens it again",
        f"while kill -0 {pid} 2>/dev/null; do sleep 1; done",
        f"rm -rf {q(str(old))}",
        f"mv {q(str(target))} {q(str(old))} || exit 1",
        f"if ! {copy} {q(str(new))} {q(str(target))}; then rm -rf {q(str(target))}; mv {q(str(old))} {q(str(target))}; exit 1; fi",
        f"rm -rf {q(str(old))}",
    ]
    lines.append(" ".join(q(a) for a in relaunch) + " >/dev/null 2>&1 &")
    lines.append(f"rm -rf {q(str(new.parent))}")
    return "\n".join(lines) + "\n"


def _write_script(directory: Path, name: str, text: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(text, encoding="utf-8", newline="")
    path.chmod(0o700)
    return path


def _spawn(cmd: list[str]) -> None:
    """Start the helper so that it keeps running after xIRC closes."""
    kwargs: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                    "close_fds": True}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | \
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)  # nosec B603 - our own script or a verified package, no shell


# ------------------------------------------------------------------ apply
def apply(plan: Plan, package: Path, work: Path) -> str:
    """Put the verified *package* in place. Returns what the user is told; with plan.restart, xIRC must close
    right after this (the helper waits for it)."""
    pid = os.getpid()
    exe = Path(sys.executable).resolve()
    if plan.kind == "venv":
        from .updates import install_wheel
        install_wheel(package)
        return _("Se aplicará al reiniciar xIRC.")
    if plan.kind == "deb":
        pk = shutil.which("pkexec")
        if not pk:
            raise UpdateError(_("Para instalar el paquete hace falta pkexec. Instálalo a mano con:\n"
                                "sudo apt install {path}").format(path=package))
        r = subprocess.run([pk, "apt-get", "install", "-y", str(package)], capture_output=True, text=True,  # nosec B603
                           timeout=900)
        if r.returncode != 0:
            raise UpdateError(_("No se pudo instalar el paquete:\n") + (r.stderr or r.stdout)[-2000:])
        return _("Se aplicará al reiniciar xIRC.")
    unpack = work / "new"
    shutil.rmtree(unpack, ignore_errors=True)
    unpack.mkdir(parents=True)
    if plan.kind == "windows-installer":
        script = _write_script(work, "xirc-update.cmd", windows_installer_script(pid, package, exe))
        _spawn(["cmd.exe", "/c", str(script)])
    elif plan.kind == "windows-portable":
        safe_extract_zip(package, unpack)
        new = only_folder(unpack)
        script = _write_script(work, "xirc-update.cmd", windows_portable_script(pid, new, exe.parent, exe))
        _spawn(["cmd.exe", "/c", str(script)])
    elif plan.kind == "linux":
        safe_extract_tar(package, unpack)
        new = only_folder(unpack)
        target = exe.parent
        if not os.access(target.parent, os.W_OK):
            raise UpdateError(_("No tienes permiso para cambiar {path}").format(path=target))
        script = _write_script(work, "xirc-update.sh", posix_replace_script(pid, new, target, [str(exe)]))
        _spawn(["/bin/sh", str(script)])
    elif plan.kind == "macos":
        bundle = app_bundle(exe)
        if bundle is None or not os.access(bundle.parent, os.W_OK):
            raise UpdateError(_("No tienes permiso para cambiar {path}").format(path=bundle or exe))
        mount = work / "dmg"
        mount.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mount),  # nosec B603 B607
                            str(package)], capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            raise UpdateError(_("No se pudo abrir el paquete:\n") + (r.stderr or r.stdout)[-2000:])
        app = next(mount.glob("*.app"), None)
        if app is None:
            raise UpdateError(_("El paquete no tiene la estructura esperada"))
        shutil.copytree(app, unpack / app.name, symlinks=True)
        subprocess.run(["hdiutil", "detach", str(mount), "-quiet"], capture_output=True, timeout=120)  # nosec B603 B607
        script = _write_script(work, "xirc-update.sh",
                               posix_replace_script(pid, unpack / app.name, bundle, ["open", str(bundle)], copy="ditto"))
        _spawn(["/bin/sh", str(script)])
    else:
        raise UpdateError(_("Esta instalación no se puede actualizar sola"))
    return _("xIRC se cerrará para terminar la actualización y volverá a abrirse.")
