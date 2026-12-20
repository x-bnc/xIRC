# PyInstaller spec para xIRC (Windows, macOS y Linux).
# Uso desde la raíz del proyecto:  pyinstaller --noconfirm packaging/pyinstaller/xirc.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parents[1]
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
          icon=str(ICON) if ICON.exists() else None)
coll = COLLECT(exe, a.binaries, a.datas, name="xirc")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="xIRC.app", icon=str(ICON), bundle_identifier="org.xirc.xIRC",
                 info_plist={"CFBundleShortVersionString": "1.0.0", "CFBundleVersion": "1.0.0",
                             "NSHighResolutionCapable": True,
                             "CFBundleURLTypes": [{"CFBundleURLName": "IRC", "CFBundleURLSchemes": ["irc", "ircs"]}]})
