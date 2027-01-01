# Instalación de xIRC

[English](INSTALL.md) · **Español**

xIRC es una aplicación Python + Qt 6. Lo más rápido es un [paquete de la versión](#paquetes-de-cada-versión-la-forma-más-rápida).
Para instalarla desde este código fuente hay tres formas:

1. **Instalador de usuario** (`install.sh` / `install.ps1`): la más sencilla; no necesita permisos de
   administrador. Crea un entorno virtual aislado y un lanzador.
2. **Paquetes del sistema** (`.deb`, `.rpm`, Arch `PKGBUILD`): se generan con los scripts de `packaging/`.
3. **Ejecutable independiente** (PyInstaller): no necesita Python en el equipo de destino.

El `.zip` de la versión incluye el código fuente, la documentación, las pruebas y la rueda (`dist/*.whl`).
Los paquetes binarios (`.deb`, `.exe`, `.dmg`, …) se construyen en cada plataforma con los scripts indicados.

## Paquetes de cada versión (la forma más rápida)

Cada versión, en <https://irc.xbnc.org/es/#download> y en
[GitHub Releases](https://github.com/x-bnc/xIRC/releases), trae paquetes listos, construidos y probados por
GitHub Actions:

| Archivo | Sistema | Cómo se instala |
|---|---|---|
| `xIRC-<versión>-setup.exe` | Windows 10 y 11, 64 bits | Ábrelo y sigue el instalador |
| `xIRC-<versión>-windows-portable.zip` | Windows 10 y 11, 64 bits, sin instalar | Descomprímelo donde quieras (también en una memoria USB) y abre `xIRC\xirc.exe` |
| `xIRC-<versión>.dmg` | macOS en Apple Silicon (M1 o posterior) | Ábrelo y arrastra xIRC a *Aplicaciones* |
| `xirc_<versión>_amd64.deb` | Ubuntu 22.04 (x86_64) | `sudo apt install ./xirc_<versión>_amd64.deb` |
| `xirc-<versión>-linux-x86_64.tar.gz` | Otras distribuciones Linux (x86_64) | `tar xzf xirc-<versión>-linux-x86_64.tar.gz` y ejecuta `xirc/xirc` |
| `xirc-<versión>-py3-none-any.whl` | Cualquier sistema con Python 3.10+ | `pipx install ./xirc-<versión>-py3-none-any.whl` |

- El `.deb` usa el Python de Ubuntu 22.04: en otras versiones de Debian o Ubuntu usa el ejecutable de Linux o
  el instalador de usuario (abajo). El ejecutable necesita `libxcb-cursor0` y `libegl1`.
- La edición portable guarda su configuración, historial y registros en la carpeta `xirc-data` junto a
  `xirc.exe` (por el archivo `portable.txt` que hay al lado; bórralo para usar tu perfil de usuario). Las
  contraseñas guardadas siguen yendo al Administrador de credenciales del equipo donde lo uses.
- El instalador de Windows y la app de macOS todavía no van firmados con un certificado de pago. En Windows,
  SmartScreen muestra «Windows protegió su PC»: pulsa *Más información → Ejecutar de todas formas*. En macOS, la
  primera vez: *Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente* (en versiones anteriores, clic
  derecho en la app → *Abrir*).
- Comprueba una descarga: `sha256sum -c SHA256SUMS --ignore-missing` (con el `SHA256SUMS` de la misma versión)
  y, con [GitHub CLI](https://cli.github.com), `gh attestation verify ARCHIVO --repo x-bnc/xIRC`, que demuestra
  que GitHub construyó el archivo a partir de este repositorio.
- Actualizaciones: xIRC te avisa cuando hay una versión nueva (lo mira unos segundos después de arrancar, y con
  *Herramientas → Buscar actualizaciones…*). **Instalar ahora** descarga el paquete de tu sistema, lo comprueba y
  lo instala:
  - instalado con `install.sh`: la versión nueva se instala en el mismo sitio y se usa al volver a abrir xIRC;
  - `.deb`: el sistema te pide tu contraseña e instala el paquete nuevo;
  - ejecutable de Linux, edición portable de Windows y app de macOS: xIRC se cierra, se sustituyen sus archivos (la
    carpeta `xirc-data` de la edición portable, con tu configuración, nunca se toca) y se abre la versión nueva;
  - instalador de Windows: xIRC se cierra, el instalador se ejecuta con su ventana de progreso y xIRC vuelve a
    abrirse.

  Tu configuración, tus redes y tu historial se conservan siempre. También puedes instalar el paquete nuevo encima
  del anterior.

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
unzip xirc-<versión>.zip
cd xirc-<versión>
./install.sh
```

Muestra una sola barra de progreso con el paso en el que va:

```text
Instalando xIRC v<versión>
[█████████████████░░░░░░░░░░░░░]  58%  Instalando dependencias |
```

Todo lo que escribe pip va a `~/.local/share/xirc/install.log`. Si un paso falla, el instalador se detiene,
dice cuál y muestra las últimas líneas de ese registro. `./install.sh --verbose` lo muestra todo según ocurre;
cuando la salida no es una terminal (un script, un registro), escribe una línea por paso.

`install.sh` instala en `~/.local/share/xirc/venv` y crea:

- **xIRC en el menú de aplicaciones** (Actividades / menú de inicio de tu escritorio), con su icono;
- **un icono en el escritorio** (`~/Escritorio/xirc.desktop`): ábrelo con doble clic. En GNOME, la primera vez
  puede que tengas que pulsar con el botón derecho → *Permitir lanzar* (el instalador ya intenta marcarlo como
  de confianza). Si no quieres el icono del escritorio: `XIRC_NO_DESKTOP_ICON=1 ./install.sh`;
- el comando `~/.local/bin/xirc`, por si prefieres la terminal;
- la asociación con enlaces `irc://` e `ircs://`.

Variables opcionales: `XIRC_PREFIX`, `XIRC_BIN_DIR`, `PYTHON`, `XIRC_NO_DESKTOP_ICON`.

Para actualizar a una versión nueva, descomprime el `.zip` nuevo y vuelve a ejecutar `./install.sh`: tu
configuración, tus redes y tu historial se conservan. También puedes usar *Herramientas → Buscar actualizaciones…* e
**Instalar ahora**.

Para desinstalar: `./uninstall.sh` conserva tu configuración, historial y registros para una instalación
futura; `./uninstall.sh --purge` los borra también, junto con las contraseñas que xIRC guardó en el almacén de
contraseñas del sistema. Antes enumera lo que va a borrar y pregunta. `xirc --purge` hace lo mismo sin
desinstalar el programa (con cualquier tipo de instalación, por ejemplo un `.deb`).

### macOS

Instala Python 3.10+ (python.org o Homebrew: `brew install python`) y ejecuta los mismos comandos que en Linux.
El instalador crea `~/Applications/xIRC.app`, que aparece en Launchpad y Spotlight y se puede arrastrar al Dock.

### Windows 10/11

1. Instala Python 3.10+ desde <https://www.python.org/downloads/> (marca «Add python.exe to PATH»).
2. Descomprime el `.zip`, abre PowerShell en la carpeta y ejecuta:

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

Muestra el progreso en una barra (lo que escribe pip va a `%LOCALAPPDATA%\xIRC\install.log`; si un paso falla,
se detiene, dice cuál y muestra el final del registro; `-Verbose` lo muestra todo). Se crean accesos directos
«xIRC» en el menú Inicio y en el escritorio. La instalación va a
`%LOCALAPPDATA%\xIRC\venv`. Para desinstalar:
`powershell -ExecutionPolicy Bypass -File uninstall.ps1` conserva tu configuración e historial; añade `-Purge`
para borrarlos también, junto con las contraseñas guardadas en el Administrador de credenciales. El
desinstalador del instalador de Windows hace la misma pregunta.

## 2. Paquetes del sistema

Primero genera la rueda y el sdist:

```sh
pip install -r requirements-dev.txt
sh scripts/build.sh            # ejecuta las pruebas y deja los artefactos en dist/
```

| Destino | Comando | Resultado |
|---|---|---|
| Debian / Ubuntu | `sh packaging/debian/build-deb.sh` | `dist/xirc_<versión>_<arch>.deb` (instala en `/opt/xirc`) |
| Fedora | `rpmbuild -bb packaging/fedora/xirc.spec --define "_sourcedir $PWD"` | RPM en `~/rpmbuild/RPMS` |
| Arch | `cd packaging/arch && makepkg -si` | paquete nativo con `pyside6` del sistema |

Instalar el `.deb`: `sudo apt install ./dist/xirc_<versión>_amd64.deb`.

Los paquetes `.deb` y `.rpm` incluyen un entorno virtual en `/opt/xirc` porque PySide6 6.x no está disponible
como paquete en todas las versiones de Debian/Ubuntu/Fedora. Ese entorno usa el Python del sistema, así que
**construye el paquete en la misma versión de distribución en la que se va a instalar** (por ejemplo, en un
contenedor `debian:12` o `ubuntu:24.04`). El `PKGBUILD` de Arch usa los paquetes nativos.

Los paquetes indican <https://irc.xbnc.org> como página web y el proyecto xBNC como mantenedor; si publicas tu
propia compilación en un repositorio, cámbialos en `packaging/`.

## 3. Ejecutable independiente (PyInstaller)

```sh
pip install -r requirements-dev.txt
# solo si cambias el logo (necesita: pip install shapely playwright && python -m playwright install chromium):
# python scripts/make_logo.py && python scripts/make_tray_icons.py
python scripts/gen_icons.py                       # iconos .ico/.icns/.png
pyinstaller --noconfirm packaging/pyinstaller/xirc.spec
```

- **Windows**: `scripts\build.ps1` genera `dist\xirc\xirc.exe` y, si tienes Inno Setup 6, el instalador
  `dist\xIRC-<versión>-setup.exe` (opcionalmente registra el manejador de enlaces `irc://`).
- **macOS**: `sh packaging/macos/build-macos.sh` genera `dist/xIRC.app` y `dist/xIRC-<versión>.dmg` (firmados y
  notarizados si están definidas las variables de [Firma para Windows y macOS](#firma-para-windows-y-macos)).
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
xirc --version                                     # debe mostrar: xIRC v<versión>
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

Todos los archivos están en `packaging/`. El flujo `release.yml` de GitHub Actions construye la rueda, el
sdist, el `.deb`, el ejecutable de Linux, el instalador de Windows y el `.dmg` de macOS; los formatos de esta
tabla se generan a partir de ellos con sus propias herramientas.

| Formato | Archivo |
|---|---|
| Flatpak | `packaging/flatpak/org.xbnc.xIRC.yml` (+ `packaging/linux/org.xbnc.xIRC.metainfo.xml`) |
| Snap | `packaging/snap/snapcraft.yaml` |
| Repositorio APT firmado | `packaging/apt/publish-apt-repo.sh` |
| winget | `packaging/winget/xBNC.xIRC.yaml` |
| Homebrew (cask) | `packaging/homebrew/xirc.rb` |
| Firma (GPG, paquetes APT/RPM firmados, firma del actualizador) | `packaging/signing/sign-release.sh` |

### Firma para Windows y macOS

`release.yml` está preparado para firmar: en cuanto los certificados se añaden como secretos del repositorio de
GitHub (*Settings → Secrets and variables → Actions*), cada versión sale firmada sin ningún otro cambio. Hasta
entonces los archivos se construyen sin firmar, el registro lo indica con un aviso y el sistema muestra el aviso
de «editor desconocido» descrito arriba. Con un certificado presente, cualquier error de firma detiene la
versión: nunca se publica una versión firmada a medias. Los certificados y las contraseñas nunca van al
repositorio ni a los registros.

| Secreto | Qué es |
|---|---|
| `WINDOWS_CERT_PFX_BASE64` | El certificado de firma de código de Windows (`.pfx`) en base64: `base64 -w0 cert.pfx` |
| `WINDOWS_CERT_PASSWORD` | Su contraseña |
| `MACOS_CERT_P12_BASE64` | El certificado «Developer ID Application» de Apple (`.p12`) en base64 |
| `MACOS_CERT_PASSWORD` | Su contraseña |
| `MACOS_SIGN_IDENTITY` | El nombre del certificado, p. ej. `Developer ID Application: Nombre (TEAMID)` |
| `APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD` | Cuenta de Apple, equipo y contraseña específica de app, para la notarización |

En Windows, `packaging/signing/sign-windows.ps1` firma `xirc.exe` (así el instalador y la edición portable
llevan el ejecutable firmado), el instalador y su desinstalador, con sello de tiempo RFC 3161, y verifica cada
firma. En macOS, `packaging/signing/sign-macos.sh` firma cada biblioteca y la app con el *hardened runtime*
(`packaging/macos/entitlements.plist`), después firma el `.dmg`, lo envía al servicio de notarización de Apple,
grapa el ticket y lo comprueba con Gatekeeper. Los dos scripts también funcionan a mano con las mismas
variables.

## Interfaz de terminal

`xirc --tui` abre una interfaz de texto (curses) con las mismas redes y comandos. En Windows necesita
`pip install windows-curses`.
