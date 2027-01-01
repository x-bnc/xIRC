"""Updating xIRC on every kind of installation: which package, safe unpacking and the helper scripts."""
import io
import tarfile
import zipfile
from pathlib import PurePosixPath, PureWindowsPath

import pytest

from xirc.core import selfupdate as su
from xirc.core.updates import UpdateError

ASSETS = {n: "https://example.org/" + n for n in (
    "xirc-1.2.0-py3-none-any.whl", "xirc_1.2.0_amd64.deb", "xirc-1.2.0-linux-x86_64.tar.gz",
    "xIRC-1.2.0-setup.exe", "xIRC-1.2.0-windows-portable.zip", "xIRC-1.2.0.dmg", "SHA256SUMS")}


def test_each_installation_gets_its_package(tmp_path, monkeypatch):
    monkeypatch.setattr(su.platform, "machine", lambda: "x86_64")
    portable = tmp_path / "xIRC"
    portable.mkdir()
    (portable / "portable.txt").write_text("", encoding="utf-8")
    cases = [
        (dict(frozen=False, prefix="/home/a/.local/share/xirc/venv", base_prefix="/usr"), "venv", False),
        (dict(frozen=False, prefix="/opt/xirc", base_prefix="/usr"), "deb", True),
        (dict(frozen=False, prefix="/usr", base_prefix="/usr"), "manual", False),
        (dict(frozen=True, system="Linux", executable="/home/a/xirc/xirc"), "linux", True),
        (dict(frozen=True, system="Windows", executable=str(tmp_path / "Program" / "xirc.exe")),
         "windows-installer", True),
        (dict(frozen=True, system="Windows", executable=str(portable / "xirc.exe")), "windows-portable", True),
        (dict(frozen=True, system="Darwin", executable="/Applications/xIRC.app/Contents/MacOS/xirc"), "macos", True),
    ]
    for kwargs, kind, restart in cases:
        got = su.install_kind(**kwargs)
        assert got == kind, (kwargs, got)
        plan = su.plan_for("v1.2.0", ASSETS, got)
        assert plan.kind == kind and plan.restart == restart
        assert (plan.asset in ASSETS) == (kind != "manual")
    # a release without that package: nothing is installed, the release page is offered instead
    assert su.plan_for("1.2.0", {"SHA256SUMS": "x"}, "macos").kind == "manual"


def test_archives_cannot_write_outside_their_folder(tmp_path):
    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as z:
        z.writestr("xIRC/xirc.exe", b"ok")
        z.writestr("../../evil.txt", b"no")
    with pytest.raises(UpdateError):
        su.safe_extract_zip(bad_zip, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()
    bad_tar = tmp_path / "bad.tar.gz"
    with tarfile.open(bad_tar, "w:gz") as t:
        data = b"no"
        info = tarfile.TarInfo("../evil.sh")
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))
    with pytest.raises(UpdateError):
        su.safe_extract_tar(bad_tar, tmp_path / "out2")
    good_tar = tmp_path / "good.tar.gz"
    with tarfile.open(good_tar, "w:gz") as t:
        info = tarfile.TarInfo("xirc/xirc")
        info.size = 2
        t.addfile(info, io.BytesIO(b"ok"))
    su.safe_extract_tar(good_tar, tmp_path / "out3")
    assert su.only_folder(tmp_path / "out3").name == "xirc"


def test_helper_scripts_keep_your_data_and_open_xirc_again():
    # Each script is written for its own system, so the paths are of that system whatever runs the tests
    W, P = PureWindowsPath, PurePosixPath
    win = su.windows_portable_script(1234, W("C:/T/new/xIRC"), W("D:/xIRC"), W("D:/xIRC/xirc.exe"))
    assert 'PID eq 1234' in win and "robocopy" in win and '/XD "D:\\xIRC\\xirc-data"' in win
    assert 'start "" "D:\\xIRC\\xirc.exe"' in win and 'rmdir /s /q "C:\\T\\new"' in win
    inst = su.windows_installer_script(1234, W("C:/T/xIRC-1.2.0-setup.exe"), W("C:/P/xirc.exe"))
    assert "/wait" in inst and "/SILENT" in inst and inst.index("setup.exe") < inst.index("C:\\P\\xirc.exe")
    sh = su.posix_replace_script(99, P("/tmp/u/new/xirc"), P("/home/a/xirc"), ["/home/a/xirc/xirc"])
    assert "kill -0 99" in sh and "mv /home/a/xirc /home/a/xirc.old-xirc" in sh
    assert "mv /home/a/xirc.old-xirc /home/a/xirc" in sh        # put back if the copy fails
    mac = su.posix_replace_script(99, P("/tmp/u/new/xIRC.app"), P("/Applications/xIRC.app"),
                                  ["open", "/Applications/xIRC.app"], copy="ditto")
    assert "ditto /tmp/u/new/xIRC.app /Applications/xIRC.app" in mac and "open /Applications/xIRC.app" in mac
