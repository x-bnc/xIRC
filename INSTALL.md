# Installing xIRC

**English** · [Español](INSTALL.es.md)

xIRC is a Python + Qt 6 application. The quickest way is a [release package](#release-packages-the-quickest-way).
To install it from this source code there are three ways:

1. **User installer** (`install.sh` / `install.ps1`): the simplest; it needs no administrator rights. It creates
   an isolated virtual environment and a launcher.
2. **System packages** (`.deb`, `.rpm`, Arch `PKGBUILD`): built with the scripts in `packaging/`.
3. **Standalone executable** (PyInstaller): it needs no Python on the target computer.

The release `.zip` includes the source code, the documentation, the tests and the wheel (`dist/*.whl`). Binary
packages (`.deb`, `.exe`, `.dmg`, …) are built on each platform with the scripts given below.

## Release packages (the quickest way)

Each release on <https://irc.xbnc.org/#download> and on
[GitHub Releases](https://github.com/x-bnc/xIRC/releases) has ready-made packages, built and tested by GitHub
Actions:

| File | System | How to install |
|---|---|---|
| `xIRC-<version>-setup.exe` | Windows 10 and 11, 64-bit | Open it and follow the installer |
| `xIRC-<version>-windows-portable.zip` | Windows 10 and 11, 64-bit, without installing | Unzip it anywhere (a USB stick too) and open `xIRC\xirc.exe` |
| `xIRC-<version>.dmg` | macOS on Apple Silicon (M1 or later) | Open it and drag xIRC to *Applications* |
| `xirc_<version>_amd64.deb` | Ubuntu 22.04 (x86_64) | `sudo apt install ./xirc_<version>_amd64.deb` |
| `xirc-<version>-linux-x86_64.tar.gz` | Other Linux distributions (x86_64) | `tar xzf xirc-<version>-linux-x86_64.tar.gz` and run `xirc/xirc` |
| `xirc-<version>-py3-none-any.whl` | Any system with Python 3.10+ | `pipx install ./xirc-<version>-py3-none-any.whl` |

- The `.deb` uses the Python of Ubuntu 22.04: on other Debian or Ubuntu versions use the Linux executable or
  the user installer (below). The executable needs `libxcb-cursor0` and `libegl1`.
- The portable edition keeps its settings, history and logs in the `xirc-data` folder next to `xirc.exe`
  (because of the `portable.txt` file beside it; delete that file to use your user profile instead). Saved
  passwords still go to the Credential Manager of the computer you use it on.
- The Windows installer and the macOS app are not signed with a paid certificate yet. On Windows, SmartScreen
  shows "Windows protected your PC": press *More info → Run anyway*. On macOS, the first time: *System Settings
  → Privacy & Security → Open Anyway* (on older versions, right-click the app → *Open*).
- Check a download: `sha256sum -c SHA256SUMS --ignore-missing` (with `SHA256SUMS` from the same release) and,
  with the [GitHub CLI](https://cli.github.com), `gh attestation verify FILE --repo x-bnc/xIRC`, which proves
  that GitHub built the file from this repository.
- Updates: xIRC tells you when there is a new release (it checks a few seconds after it starts, and with *Tools →
  Check for updates…*). **Install now** downloads the package of your system, checks it and installs it:
  - installed with `install.sh`: the new version is installed in the same place and starts next time;
  - `.deb`: the system asks for your password and installs the new package;
  - Linux executable, Windows portable edition and macOS app: xIRC closes, its files are replaced (the portable
    `xirc-data` folder with your settings is never touched) and the new version opens;
  - Windows installer: xIRC closes, the installer runs with its progress window and xIRC opens again.

  Your settings, networks and history are always kept. You can also install the new package over the old one.

## Common requirements

- Python 3.10 or later with the `venv` module.
- An Internet connection during installation (it downloads PySide6, pyspellchecker and the other dependencies
  from PyPI).

## 1. User installer

### Linux (Ubuntu/Debian, Fedora, Arch and derivatives)

System dependencies:

| Distribution | Command |
|---|---|
| Ubuntu / Debian | `sudo apt install python3 python3-venv libxcb-cursor0 libegl1` |
| Fedora | `sudo dnf install python3 xcb-util-cursor mesa-libEGL` |
| Arch | `sudo pacman -S python xcb-util-cursor` |

Then:

```sh
unzip xirc-<version>.zip
cd xirc-<version>
./install.sh
```

It shows a single progress bar with the step it is on:

```text
Installing xIRC v<version>
[█████████████████░░░░░░░░░░░░░]  58%  Installing dependencies |
```

Everything pip prints goes to `~/.local/share/xirc/install.log`. If a step fails, the installer stops, says
which one and shows the last lines of that log. `./install.sh --verbose` shows everything as it happens; when the
output is not a terminal (a script, a log), it prints one line per step.

`install.sh` installs into `~/.local/share/xirc/venv` and creates:

- **xIRC in the applications menu** (Activities / your desktop's start menu), with its icon;
- **an icon on the desktop** (`~/Desktop/xirc.desktop`, or the localized name of your desktop folder): open it
  with a double click. On GNOME, the first time you may have to right-click → *Allow Launching* (the installer
  already tries to mark it as trusted). If you do not want the desktop icon:
  `XIRC_NO_DESKTOP_ICON=1 ./install.sh`;
- the command `~/.local/bin/xirc`, if you prefer the terminal;
- the handler for `irc://` and `ircs://` links.

Optional variables: `XIRC_PREFIX`, `XIRC_BIN_DIR`, `PYTHON`, `XIRC_NO_DESKTOP_ICON`.

To update to a new version, unzip the new `.zip` and run `./install.sh` again: your settings, networks and
history are kept. You can also use *Tools → Check for updates…* and **Install now**.

To uninstall: `./uninstall.sh` keeps your settings, history and logs for a future installation;
`./uninstall.sh --purge` also deletes them, and the passwords xIRC saved in the system's password store. It
lists what it will delete and asks first. `xirc --purge` does the same without uninstalling the program (with any
kind of installation, for example a `.deb`).

### macOS

Install Python 3.10+ (python.org or Homebrew: `brew install python`) and run the same commands as on Linux. The
installer creates `~/Applications/xIRC.app`, which appears in Launchpad and Spotlight and can be dragged to the
Dock.

### Windows 10/11

1. Install Python 3.10+ from <https://www.python.org/downloads/> (tick "Add python.exe to PATH").
2. Unzip the `.zip`, open PowerShell in the folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

It shows the progress in a bar (pip's output goes to `%LOCALAPPDATA%\xIRC\install.log`; if a step fails it
stops, says which one and shows the end of the log; `-Verbose` shows everything). "xIRC" shortcuts are created in
the Start menu and on the desktop. The installation goes to
`%LOCALAPPDATA%\xIRC\venv`. To uninstall:
`powershell -ExecutionPolicy Bypass -File uninstall.ps1` keeps your settings and history; add `-Purge` to delete
them too, with the passwords saved in the Credential Manager. The Windows installer's uninstaller asks the same
question.

## 2. System packages

First build the wheel and the sdist:

```sh
pip install -r requirements-dev.txt
sh scripts/build.sh            # runs the tests and leaves the artifacts in dist/
```

| Target | Command | Result |
|---|---|---|
| Debian / Ubuntu | `sh packaging/debian/build-deb.sh` | `dist/xirc_<version>_<arch>.deb` (installs into `/opt/xirc`) |
| Fedora | `rpmbuild -bb packaging/fedora/xirc.spec --define "_sourcedir $PWD"` | RPM in `~/rpmbuild/RPMS` |
| Arch | `cd packaging/arch && makepkg -si` | native package with the system's `pyside6` |

Installing the `.deb`: `sudo apt install ./dist/xirc_<version>_amd64.deb`.

The `.deb` and `.rpm` packages include a virtual environment in `/opt/xirc` because PySide6 6.x is not packaged
in every Debian/Ubuntu/Fedora version. That environment uses the system's Python, so **build the package on the
same distribution version where it will be installed** (for example in a `debian:12` or `ubuntu:24.04`
container). The Arch `PKGBUILD` uses native packages.

The packages give <https://irc.xbnc.org> as their web page and the xBNC project as maintainer; if you publish
your own build in a repository, change them in `packaging/`.

## 3. Standalone executable (PyInstaller)

```sh
pip install -r requirements-dev.txt
# only after changing the logo (needs: pip install shapely playwright && python -m playwright install chromium):
# python scripts/make_logo.py && python scripts/make_tray_icons.py
python scripts/gen_icons.py                       # .ico/.icns/.png icons
pyinstaller --noconfirm packaging/pyinstaller/xirc.spec
```

- **Windows**: `scripts\build.ps1` makes `dist\xirc\xirc.exe` and, if you have Inno Setup 6, the installer
  `dist\xIRC-<version>-setup.exe` (it can register the `irc://` link handler).
- **macOS**: `sh packaging/macos/build-macos.sh` makes `dist/xIRC.app` and `dist/xIRC-<version>.dmg` (signed and
  notarized if the variables of [Signing for Windows and macOS](#signing-for-windows-and-macos) are set).
- **Linux**: `dist/xirc/xirc`.

PyInstaller does not cross-compile: each executable is built on its own operating system.

## Running without installing

```sh
python3 -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
PYTHONPATH=src python -m xirc                      # Windows: set PYTHONPATH=src && python -m xirc
```

## Checking the installation

```sh
xirc --version                                     # must show: xIRC v<version>
pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen python -m pytest -q      # every test must pass
```

## Common problems

- **`qt.qpa.plugin: Could not load the Qt platform plugin "xcb"`** (Linux): install `libxcb-cursor0`
  (Debian/Ubuntu) or `xcb-util-cursor` (Fedora/Arch).
- **"there is no secure password store"**: install and start GNOME Keyring or KWallet. Without it xIRC keeps
  working, but passwords are only remembered during the session.
- **Wayland**: Qt uses it automatically; to force X11: `QT_QPA_PLATFORM=xcb xirc`.

## Other distribution formats

All the files are in `packaging/`. The GitHub Actions `release.yml` workflow builds the wheel, the sdist, the
`.deb`, the Linux executable, the Windows installer and the macOS `.dmg`; the formats in this table are built
from those with their own tools.

| Format | File |
|---|---|
| Flatpak | `packaging/flatpak/org.xbnc.xIRC.yml` (+ `packaging/linux/org.xbnc.xIRC.metainfo.xml`) |
| Snap | `packaging/snap/snapcraft.yaml` |
| Signed APT repository | `packaging/apt/publish-apt-repo.sh` |
| winget | `packaging/winget/xBNC.xIRC.yaml` |
| Homebrew (cask) | `packaging/homebrew/xirc.rb` |
| Signing (GPG, signed APT/RPM packages, updater signature) | `packaging/signing/sign-release.sh` |

### Signing for Windows and macOS

`release.yml` is ready to sign: as soon as the certificates are added as secrets of the GitHub repository
(*Settings → Secrets and variables → Actions*), every release is signed with no other change. Until then the
files are built unsigned, the log says so in a notice, and the system shows the "unknown publisher" warning
described above. When a certificate is present, any signing error stops the release: a half-signed release is
never published. The certificates and passwords never go into the repository or into the logs.

| Secret | What it is |
|---|---|
| `WINDOWS_CERT_PFX_BASE64` | The Windows code-signing certificate (`.pfx`) in base64: `base64 -w0 cert.pfx` |
| `WINDOWS_CERT_PASSWORD` | Its password |
| `MACOS_CERT_P12_BASE64` | The Apple "Developer ID Application" certificate (`.p12`) in base64 |
| `MACOS_CERT_PASSWORD` | Its password |
| `MACOS_SIGN_IDENTITY` | The certificate's name, e.g. `Developer ID Application: Name (TEAMID)` |
| `APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD` | Apple account, team and app-specific password, for notarization |

On Windows, `packaging/signing/sign-windows.ps1` signs `xirc.exe` (so the installer and the portable edition
carry the signed executable), the installer and its uninstaller, with an RFC 3161 timestamp, and verifies each
signature. On macOS, `packaging/signing/sign-macos.sh` signs every library and the app with the hardened
runtime (`packaging/macos/entitlements.plist`), then signs the `.dmg`, sends it to Apple's notary service,
staples the ticket and checks it with Gatekeeper. Both scripts also work by hand with the same variables.

## Terminal interface

`xirc --tui` opens a text interface (curses) with the same networks and commands. On Windows it needs
`pip install windows-curses`.
