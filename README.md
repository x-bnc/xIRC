<p align="center">
  <img src="docs/branding/logo-light.png" alt="xIRC" width="420">
</p>

<p align="center"><b>El cliente IRC de <a href="https://xbnc.org">xBNC</a>.</b> Moderno, multiplataforma y de código abierto.</p>

---

**xIRC 1.0.0** es un cliente IRC de escritorio para Linux, Windows y macOS. Funciona con cualquier red IRC,
pero está hecho para sacar todo el partido a **[xBNC](https://xbnc.org)**, el bouncer que mantiene tus
conexiones abiertas y guarda tu historial: con xIRC ves todas tus redes de xBNC con una sola cuenta, el
historial llega sin duplicados y lo que lees en un dispositivo queda marcado como leído en los demás.

![xIRC con el tema Carbón](docs/images/xirc-dark.png)

## Lo más destacado

- **Integración con xBNC**: asistente de conexión, todas tus redes con una sola cuenta (`soju.im/bouncer-networks`),
  un punto de lectura por dispositivo, marcas de leído compartidas (`draft/read-marker`), historial con
  `draft/chathistory` (solo lo que te falta), menú xBNC (`*status`, añadir redes, panel web) y certificados
  autofirmados aceptados de forma segura por huella.
- **Scripting estilo mIRC**: alias con bloques, `if/elseif/else`, `while`, variables, más de 60 identificadores
  (`$nick`, `$chan`, `$calc`, `$gettok`…), eventos `on TEXT/JOIN/CONNECT…`, temporizadores y un editor (Alt+R).
- **Historial y búsqueda**: todo en SQLite con búsqueda de texto completo sin distinguir mayúsculas ni acentos,
  filtros por red, canal, nick y fechas, y exportación a TXT/JSON.
- **Mensajería moderna**: estilo agrupado con avatares, respuestas y reacciones (IRCv3), «está escribiendo…»,
  entradas/salidas agrupadas, línea de mensajes nuevos, vistas previas de enlaces e imágenes (por privacidad,
  al pulsar), emoji con selector y `:códigos:`.
- **Productividad**: paleta de comandos (Ctrl+P), ventanas separables, búsqueda en el historial (Ctrl+Shift+F),
  atajos configurables, identidades, favoritos, capturador de URL, usuarios vigilados.
- **Para operadores**: panel del canal (modos, tema, bans/excepciones/invitaciones), motivos de expulsión,
  confirmación de acciones masivas y protección anti-flood por canal.
- **Cifrado**: mensajes de extremo a extremo con FiSH (compatible con mIRC, HexChat y el `*crypt` de xBNC) e
  historial cifrado en tu equipo. Ver [docs/ENCRYPTION.md](docs/ENCRYPTION.md).
- **Seguridad**: TLS verificado siempre, STS, SASL, contraseñas en el almacén del sistema, bloqueo con contraseña,
  actualizaciones verificadas con SHA-256 y firma Ed25519, plugins con permisos declarados.
- **Personalización**: tema Carbón (verde y negro, por defecto), Claro, Alto contraste, Solarized, Dracula, Nord y
  Gruvbox; editor de temas con importación/exportación; modo compacto y escala de la interfaz.
- **Plugins** en Python, Lua y JavaScript, con catálogo dentro de la app.
- **Accesible**: contraste WCAG AA en todos los temas, foco visible, lectores de pantalla, árabe/hebreo/CJK.
- **Más**: DCC (archivos y chat), proxies SOCKS5/HTTP, vistas previas de vídeo, subida de archivos a tus propios
  servicios, corrector ortográfico, interfaz en español e inglés, modo terminal (`xirc --tui`) y modo portátil.

La lista completa está en [CHANGELOG.md](CHANGELOG.md).

## Capturas

| Carbón (oscuro) | Claro |
|---|---|
| ![Carbón](docs/images/xirc-dark.png) | ![Claro](docs/images/xirc-light.png) |

| Estilo clásico | Asistente de xBNC |
|---|---|
| ![Clásico](docs/images/xirc-classic.png) | ![Asistente](docs/images/xirc-wizard.png) |

| Editor de scripts | Preferencias |
|---|---|
| ![Scripts](docs/images/xirc-scripts.png) | ![Preferencias](docs/images/xirc-preferences.png) |

## Instalación

**Ubuntu / Debian / Fedora / Arch / macOS**

```sh
unzip xirc-1.0.0.zip && cd xirc-1.0.0
./install.sh
```

Se crea **xIRC en el menú de aplicaciones y un icono en el escritorio** (doble clic para abrir). En macOS se
crea `~/Applications/xIRC.app`. No hace falta volver a usar la terminal.

**Windows**

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

Crea accesos directos con el icono de xIRC en el menú Inicio y en el escritorio.

Paquetes `.deb`, `.rpm`, Arch, Flatpak, Snap, instalador de Windows y `.dmg`: [INSTALL.md](INSTALL.md).

## Primer arranque

Se abre un asistente:

1. **Con tu xBNC**: servidor, puerto (6697), usuario y contraseña del panel, y el nombre de este dispositivo.
   Si dejas la red vacía verás todas tus redes de xBNC.
2. **Directamente a una red IRC**: eliges la red, tu nick y canales; opcionalmente registra el nick con NickServ.

## Requisitos

- Python 3.10 o superior (probado con 3.10 y 3.13).
- Dependencias que se instalan solas: PySide6-Essentials (Qt 6), platformdirs, keyring, pyspellchecker,
  cryptography y lupa.
- Linux: X11 o Wayland y, para guardar contraseñas, GNOME Keyring o KWallet.

## Uso desde la línea de comandos

```sh
xirc                              # abre la aplicación
xirc ircs://irc.libera.chat/#xirc # abre un enlace IRC
xirc --tui                        # interfaz de texto en la terminal
xirc --portable ./datos           # configuración e historial en ./datos
xirc --debug | --minimized | --no-autoconnect | --version
```

## Documentación

| | |
|---|---|
| [docs/XBNC.md](docs/XBNC.md) | xIRC con xBNC |
| [docs/SCRIPTING.md](docs/SCRIPTING.md) | Scripting estilo mIRC |
| [docs/ENCRYPTION.md](docs/ENCRYPTION.md) | Cifrado FiSH y del historial |
| [docs/COMMANDS.md](docs/COMMANDS.md) | Comandos |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Opciones |
| [docs/PLUGINS.md](docs/PLUGINS.md) | Plugins en Python, Lua y JavaScript |
| [docs/PROTOCOL.md](docs/PROTOCOL.md) | IRC, IRCv3 y DCC |
| [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md) | Accesibilidad |
| [docs/TRANSLATING.md](docs/TRANSLATING.md) | Traducir xIRC |
| [docs/PERFORMANCE.md](docs/PERFORMANCE.md) | Rendimiento medido |
| [docs/DEVELOPER_GUIDE.md](docs/DEVELOPER_GUIDE.md) | Guía para desarrolladores |
| [ARCHITECTURE.md](ARCHITECTURE.md) · [SECURITY.md](SECURITY.md) · [FAQ.md](FAQ.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [INSTALL.md](INSTALL.md) | |

## Enlaces

- xBNC: <https://xbnc.org> · Wiki: <https://xbnc.org/wiki/> · Código de xBNC: <https://github.com/x-bnc/xbnc>

## Licencia

xIRC: GPL-3.0-or-later ([LICENSE](LICENSE)). xBNC se distribuye con su propia licencia (Apache 2.0).
