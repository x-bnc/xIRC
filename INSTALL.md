# Instalación de xIRC 1.0.0

xIRC es una aplicación Python + Qt 6. Hay tres formas de instalarla:

1. **Instalador de usuario** (`install.sh` / `install.ps1`): la más sencilla; no necesita permisos de
   administrador. Crea un entorno virtual aislado y un lanzador.
2. **Paquetes del sistema** (`.deb`, `.rpm`, Arch `PKGBUILD`): se generan con los scripts de `packaging/`.
3. **Ejecutable independiente** (PyInstaller): no necesita Python en el equipo de destino.

El `.zip` de la versión incluye el código fuente, la documentación, las pruebas y la rueda (`dist/*.whl`).
Los paquetes binarios (`.deb`, `.exe`, `.dmg`, …) se construyen en cada plataforma con los scripts indicados.

## Requisitos comunes

- Python 3.10 o superior con el módulo `venv`.
- Conexión a Internet durante la instalación (descarga PySide6, pyspellchecker y las demás dependencias
  desde PyPI).

## 1. Instalador de usuario

### Linux (Ubuntu/Debian, Fedora, Arch y derivadas)

Dependencias del sistema:

| Distribución | Comando |
|---|---|
| Ubuntu / Debian | `sudo apt install python3 python3-venv libxcb-cursor0 libegl1` |
| Fedora | `sudo dnf install python3 xcb-util-cursor mesa-libEGL` |
| Arch | `sudo pacman -S python xcb-util-cursor` |

Después:

```sh
unzip xirc-1.0.0.zip
cd xirc-1.0.0
./install.sh
```

`install.sh` instala en `~/.local/share/xirc/venv` y crea:

- **xIRC en el menú de aplicaciones** (Actividades / menú de inicio de tu escritorio), con su icono;
- **un icono en el escritorio** (`~/Escritorio/xirc.desktop`): ábrelo con doble clic. En GNOME, la primera vez
  puede que tengas que pulsar con el botón derecho → *Permitir lanzar* (el instalador ya intenta marcarlo como
  de confianza). Si no quieres el icono del escritorio: `XIRC_NO_DESKTOP_ICON=1 ./install.sh`;
- el comando `~/.local/bin/xirc`, por si prefieres la terminal;
- la asociación con enlaces `irc://` e `ircs://`.

Variables opcionales: `XIRC_PREFIX`, `XIRC_BIN_DIR`, `PYTHON`, `XIRC_NO_DESKTOP_ICON`.

Para actualizar a una versión nueva, descomprime el `.zip` nuevo y vuelve a ejecutar `./install.sh`: tu
configuración, tus redes y tu historial se conservan. También puedes usar *Ayuda → Buscar actualizaciones*.

Para desinstalar: `./uninstall.sh` (conserva tu configuración y tus registros).

### macOS

Instala Python 3.10+ (python.org o Homebrew: `brew install python`) y ejecuta los mismos comandos que en Linux.
El instalador crea `~/Applications/xIRC.app`, que aparece en Launchpad y Spotlight y se puede arrastrar al Dock.

### Windows 10/11

1. Instala Python 3.10+ desde <https://www.python.org/downloads/> (marca «Add python.exe to PATH»).
2. Descomprime el `.zip`, abre PowerShell en la carpeta y ejecuta:

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

Se crean accesos directos «xIRC» en el menú Inicio y en el escritorio. La instalación va a
`%LOCALAPPDATA%\xIRC\venv`; para desinstalar basta con borrar esa carpeta y los accesos directos.

## 2. Paquetes del sistema

Primero genera la rueda y el sdist:

```sh
pip install -r requirements-dev.txt
sh scripts/build.sh            # ejecuta las pruebas y deja los artefactos en dist/
```

| Destino | Comando | Resultado |
|---|---|---|
| Debian / Ubuntu | `sh packaging/debian/build-deb.sh` | `dist/xirc_1.0.0_<arch>.deb` (instala en `/opt/xirc`) |
| Fedora | `rpmbuild -bb packaging/fedora/xirc.spec --define "_sourcedir $PWD"` | RPM en `~/rpmbuild/RPMS` |
| Arch | `cd packaging/arch && makepkg -si` | paquete nativo con `pyside6` del sistema |

Instalar el `.deb`: `sudo apt install ./dist/xirc_1.0.0_amd64.deb`.

Los paquetes `.deb` y `.rpm` incluyen un entorno virtual en `/opt/xirc` porque PySide6 6.x no está disponible
como paquete en todas las versiones de Debian/Ubuntu/Fedora. Ese entorno usa el Python del sistema, así que
**construye el paquete en la misma versión de distribución en la que se va a instalar** (por ejemplo, en un
contenedor `debian:12` o `ubuntu:24.04`). El `PKGBUILD` de Arch usa los paquetes nativos.

Antes de publicar paquetes en un repositorio, sustituye los valores de ejemplo `example.invalid` (página web y
correo del mantenedor) en `packaging/`.

## 3. Ejecutable independiente (PyInstaller)

```sh
pip install -r requirements-dev.txt
python scripts/gen_icons.py                       # iconos .ico/.icns/.png
pyinstaller --noconfirm packaging/pyinstaller/xirc.spec
```

- **Windows**: `scripts\build.ps1` genera `dist\xirc\xirc.exe` y, si tienes Inno Setup 6, el instalador
  `dist\xIRC-1.0.0-setup.exe` (opcionalmente registra el manejador de enlaces `irc://`).
- **macOS**: `sh packaging/macos/build-macos.sh` genera `dist/xIRC.app` y `dist/xIRC-1.0.0.dmg` (sin firmar).
- **Linux**: `dist/xirc/xirc`.

PyInstaller no hace compilación cruzada: cada ejecutable se construye en su propio sistema operativo.

## Ejecutar sin instalar

```sh
python3 -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
PYTHONPATH=src python -m xirc                      # Windows: set PYTHONPATH=src && python -m xirc
```

## Comprobar la instalación

```sh
xirc --version                                     # debe mostrar: xIRC 1.0.0
pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen python -m pytest -q      # todas las pruebas deben pasar
```

## Problemas frecuentes

- **`qt.qpa.plugin: Could not load the Qt platform plugin "xcb"`** (Linux): instala `libxcb-cursor0`
  (Debian/Ubuntu) o `xcb-util-cursor` (Fedora/Arch).
- **«no hay almacén seguro de contraseñas»**: instala y arranca GNOME Keyring o KWallet. Sin él, xIRC sigue
  funcionando pero las contraseñas solo se recuerdan durante la sesión.
- **Wayland**: Qt lo usa automáticamente; para forzar X11: `QT_QPA_PLATFORM=xcb xirc`.

## Otros formatos de distribución

Todos los archivos están en `packaging/`; los genera el flujo `release.yml` de GitHub Actions.

| Formato | Archivo |
|---|---|
| Flatpak | `packaging/flatpak/org.xbnc.xIRC.yml` (+ `packaging/linux/org.xbnc.xIRC.metainfo.xml`) |
| Snap | `packaging/snap/snapcraft.yaml` |
| Repositorio APT firmado | `packaging/apt/publish-apt-repo.sh` |
| winget | `packaging/winget/xBNC.xIRC.yaml` |
| Homebrew (cask) | `packaging/homebrew/xirc.rb` |
| Firma (GPG, Authenticode, notarización de Apple) | `packaging/signing/sign-release.sh` |

La firma de Windows y macOS necesita certificados de desarrollador que no se incluyen; sin ellos los
ejecutables funcionan pero el sistema muestra un aviso de «editor desconocido».

## Interfaz de terminal

`xirc --tui` abre una interfaz de texto (curses) con las mismas redes y comandos. En Windows necesita
`pip install windows-curses`.
