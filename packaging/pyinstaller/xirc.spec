# PyInstaller spec para xIRC (Windows, macOS y Linux).
# Uso desde la raíz del proyecto:  pyinstaller --noconfirm packaging/pyinstaller/xirc.spec
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parents[1]
_init = (ROOT / "src" / "xirc" / "__init__.py").read_text(encoding="utf-8")
VERSION = re.search(r'^__version__ = "([^"]+)"', _init, re.M).group(1)
AUTHOR = re.search(r'^AUTHOR = "([^"]+)"', _init, re.M).group(1)
YEAR = re.search(r'^COPYRIGHT_YEAR = "([^"]+)"', _init, re.M).group(1)
COPYRIGHT = f"Copyright (C) {YEAR} {AUTHOR}"


def windows_version_file() -> str | None:
    """The version resource of xirc.exe (File properties → Details: product, version, copyright)."""
    if sys.platform != "win32":
        return None
    nums = tuple(int(x) for x in VERSION.split(".")[:3]) + (0,)
    path = ROOT / "build" / "xirc-version.txt"
    path.parent.mkdir(exist_ok=True)
    fields = {"CompanyName": AUTHOR, "FileDescription": "xIRC", "FileVersion": VERSION,
              "InternalName": "xirc", "LegalCopyright": COPYRIGHT, "OriginalFilename": "xirc.exe",
              "ProductName": "xIRC", "ProductVersion": VERSION}
    strings = ",\n          ".join(f"StringStruct({k!r}, {v!r})" for k, v in fields.items())
    path.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
          {strings}])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", encoding="utf-8")
    return str(path)

ICON = ROOT / "packaging" / "icons" / ("xirc.ico" if sys.platform == "win32" else "xirc.icns")

a = Analysis(
    [str(ROOT / "packaging" / "pyinstaller" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(ROOT / "src" / "xirc" / "resources"), "xirc/resources"),
           (str(ROOT / "src" / "xirc" / "locales"), "xirc/locales")] + collect_data_files("spellchecker"),
    hiddenimports=collect_submodules("lupa") + ["PySide6.QtQml", "keyring.backends", "keyring.backends.SecretService", "keyring.backends.Windows",
                   "keyring.backends.macOS", "PySide6.QtSvg"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.Qt3DCore", "PySide6.QtQuick"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="xirc", console=False,
          icon=str(ICON) if ICON.exists() else None, version=windows_version_file())
coll = COLLECT(exe, a.binaries, a.datas, name="xirc")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="xIRC.app", icon=str(ICON), bundle_identifier="org.xirc.xIRC",
                 info_plist={"CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION,
                             "NSHumanReadableCopyright": COPYRIGHT,
                             "NSHighResolutionCapable": True,
                             "CFBundleURLTypes": [{"CFBundleURLName": "IRC", "CFBundleURLSchemes": ["irc", "ircs"]}]})
