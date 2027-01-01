<p align="center">
  <img src="docs/branding/logo-light.png" alt="xIRC" width="420">
</p>

<p align="center"><b>El cliente IRC de <a href="https://xbnc.org">xBNC</a>.</b> Moderno, multiplataforma y de código abierto.</p>

<p align="center">Autor: <b>y2k</b></p>

<p align="center"><a href="https://irc.xbnc.org/es/"><b>irc.xbnc.org</b></a> · <a href="https://irc.xbnc.org/es/wiki/">Wiki</a> · <a href="README.md">English</a> · <b>Español</b></p>

---

**xIRC** es un cliente IRC de escritorio para Linux, Windows y macOS. Funciona con cualquier red IRC y
está hecho para sacar todo el partido a **[xBNC](https://xbnc.org)**, el bouncer que mantiene tus conexiones
abiertas y guarda tu historial: xIRC se conecta a xBNC exactamente como lo muestra el panel de xBNC (una
conexión por red, con el inicio de sesión en la contraseña del servidor), el historial llega sin duplicados y
lo que lees en un dispositivo queda marcado como leído en los demás.

![xIRC con el tema Carbón](docs/images/es/xirc-dark.png)

## Lo más destacado

- **Integración con xBNC**: pega la línea que te da el panel de xBNC (`/server bnc.example.com +6697
  alice/ExampleNet@xirc:CONTRASEÑA`) y xIRC lo rellena todo; una entrada por red; un punto de lectura
  por dispositivo; marcas de leído compartidas (`draft/read-marker`); historial con `draft/chathistory` (solo
  lo que te falta); menú xBNC (`*status`, añadir redes, panel web); certificados autofirmados aceptados de forma
  segura por huella; si xBNC rechaza el inicio de sesión, xIRC deja de reintentar para que no se bloquee tu IP;
  *Mis xBNC → Estado…* muestra cada cuenta tal como la ve el panel.
- **Conecta como espera cada red**: SASL PLAIN/EXTERNAL, NickServ, bots de servicios como Q de QuakeNet o
  AuthServ de GameSurge, Login on Connect de Undernet, modos de usuario al conectar (`+x`) y entrada en los
  canales solo cuando se confirma el inicio de sesión o la IP oculta. Lista de redes conocidas con servidores,
  puertos y TLS comprobados.
- **Scripts**: alias con bloques, `if/elseif/else`, `while`, variables, más de 60 identificadores
  (`$nick`, `$chan`, `$calc`, `$gettok`…), eventos `on TEXT/JOIN/CONNECT…`, temporizadores y un editor (Alt+R).
- **Historial y búsqueda**: todo en SQLite con búsqueda de texto completo sin distinguir mayúsculas ni acentos,
  filtros por red, canal, nick y fechas, y exportación a TXT/JSON.
- **Mensajería moderna**: mensajes agrupados y compactos por defecto (un estilo más espaciado con fotos de perfil
  de IRCv3 metadata, y uno clásico, en Preferencias), respuestas y reacciones (IRCv3), «está escribiendo…»,
  entradas/salidas agrupadas, línea de mensajes nuevos, vistas previas de enlaces e imágenes (por privacidad,
  al pulsar), emoji con selector y `:códigos:`.
- **Productividad**: paleta de comandos (Ctrl+P), ventanas separables, búsqueda en el historial (Ctrl+Shift+F),
  atajos configurables, identidades, favoritos, capturador de URL, usuarios vigilados, `/server servidor +puerto`
  para conectar en una línea,
  redes que se pliegan en la lista (una insignia cuenta sus mensajes sin leer), vista de menciones
  (Ctrl+Shift+H), Preferencias con buscador e importación de tus redes desde otro cliente IRC.
- **Para operadores**: panel del canal (modos, tema, bans/excepciones/invitaciones), motivos de expulsión,
  confirmación de acciones masivas y protección anti-flood por canal.
- **Cifrado**: mensajes de extremo a extremo con FiSH (compatible con el FiSH de otros clientes IRC y el `*crypt` de xBNC) e
  historial cifrado en tu equipo. Ver [docs/es/ENCRYPTION.md](docs/es/ENCRYPTION.md).
- **Seguridad**: TLS verificado siempre, STS, SASL, contraseñas en el almacén del sistema, bloqueo con contraseña,
  actualizaciones verificadas con SHA-256 y firma Ed25519, plugins con permisos declarados.
- **Personalización**: tema Carbón (verde y negro, por defecto), Claro, Alto contraste, Solarized, Dracula, Nord,
  Gruvbox y los propios Medianoche, Papel y Ámbar; editor de temas con importación/exportación; modo compacto,
  escala de la interfaz e icono de la bandeja en color, blanco o negro.
- **Plugins** en Python, Lua y JavaScript, con catálogo dentro de la app.
- **Accesible**: contraste WCAG AA en todos los temas, foco visible, lectores de pantalla, árabe/hebreo/CJK.
- **Más**: DCC (archivos y chat), proxies SOCKS5/HTTP, dirección local de origen, vistas previas de vídeo, subida
  de archivos a tus propios servicios, corrector ortográfico, interfaz en inglés, español, francés, alemán,
  portugués e italiano (se pueden añadir más idiomas), modo terminal (`xirc --tui`), modo portátil y edición
  portable para Windows, y *Ayuda → Informar de un problema…*, que prepara una incidencia de GitHub sin tus datos
  personales.

La lista completa está en [CHANGELOG.es.md](CHANGELOG.es.md).

## Capturas

| Página de inicio | Entrar en un canal |
|---|---|
| ![Página de inicio](docs/images/es/xirc-home.png) | ![Entrar en un canal](docs/images/es/xirc-join.png) |

| Carbón (oscuro) | Claro |
|---|---|
| ![Carbón](docs/images/es/xirc-dark.png) | ![Claro](docs/images/es/xirc-light.png) |

| Estilo clásico | Añadir tu xBNC |
|---|---|
| ![Clásico](docs/images/es/xirc-classic.png) | ![xBNC](docs/images/es/xirc-wizard.png) |

| Editor de scripts | Preferencias |
|---|---|
| ![Scripts](docs/images/es/xirc-scripts.png) | ![Preferencias](docs/images/es/xirc-preferences.png) |


## Instalación

**Ubuntu / Debian / Fedora / Arch / macOS**

```sh
unzip xirc-<versión>.zip && cd xirc-<versión>
./install.sh
```

Se crea **xIRC en el menú de aplicaciones y un icono en el escritorio** (doble clic para abrir). En macOS se
crea `~/Applications/xIRC.app`. No hace falta volver a usar la terminal.

**Windows**

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

Crea accesos directos con el icono de xIRC en el menú Inicio y en el escritorio.

Paquetes `.deb`, `.rpm`, Arch, Flatpak, Snap, instalador de Windows y `.dmg`: [INSTALL.es.md](INSTALL.es.md).

## Primer arranque

Se abre un asistente. Después, la página de inicio ofrece lo mismo (*Conectarme a una red IRC* y *Usar mi
xBNC*); aparece siempre que no hay ninguna conversación abierta, y el logo o *xIRC → Inicio* (Alt+Inicio) vuelven
a ella:

1. **Con tu xBNC**: en el panel de xBNC abre *Redes → tu red → Conecta tu cliente IRC* y copia la línea
   `/server` (por ejemplo `/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD`). Pégala en *Línea del
   panel*, pulsa **Rellenar**, escribe tu contraseña y pulsa **Conectar**. Escribe varias redes
   (`ExampleNet, SecondNet`) para tener una entrada por cada una. Detalles en [docs/es/XBNC.md](docs/es/XBNC.md).
2. **Directamente a una red IRC**: eliges una red de la lista (Libera.Chat, OFTC, Undernet, QuakeNet, DALnet,
   Rizon, EFnet, IRCnet, EsperNet, Snoonet, hackint, GameSurge, tilde.chat, IRC-Hispano) u *Otra red* para
   escribir su dirección, y después tu nick y canales. Si
   ya tienes cuenta, xIRC usa el inicio de sesión que espera esa red (SASL, NickServ, Q, X…); en las redes con
   NickServ también puede registrar tu nick.

Ya conectado, si todavía no has entrado en ningún canal, una línea encima del campo de escritura ofrece **Entrar
en un canal** (Ctrl+J) y **Ver la lista de canales**.

## Requisitos

- Python 3.10 o superior (probado con 3.10 y 3.13).
- Dependencias que se instalan solas: PySide6-Essentials (Qt 6), platformdirs, keyring, pyspellchecker,
  cryptography y lupa.
- Linux: X11 o Wayland y, para guardar contraseñas, GNOME Keyring o KWallet.

## Uso desde la línea de comandos

```sh
xirc                              # abre la aplicación
xirc ircs://irc.example.org/#xirc # abre un enlace IRC
xirc --tui                        # interfaz de texto en la terminal
xirc --portable ./datos           # configuración e historial en ./datos
xirc --debug | --minimized | --no-autoconnect | --version
xirc --self-test                  # comprueba la instalación sin abrir ninguna ventana
```

## Documentación

Todos los documentos están en inglés (principal) y en español ([English](README.md)).

| | |
|---|---|
| [docs/es/XBNC.md](docs/es/XBNC.md) | xIRC con xBNC |
| [docs/es/NETWORKS.md](docs/es/NETWORKS.md) | Conectar a redes IRC: inicios de sesión, TLS, redes conocidas |
| [docs/es/SCRIPTING.md](docs/es/SCRIPTING.md) | Lenguaje de scripts |
| [docs/es/ENCRYPTION.md](docs/es/ENCRYPTION.md) | Cifrado FiSH y del historial |
| [docs/es/COMMANDS.md](docs/es/COMMANDS.md) | Comandos |
| [docs/es/CONFIGURATION.md](docs/es/CONFIGURATION.md) | Opciones |
| [docs/es/PLUGINS.md](docs/es/PLUGINS.md) | Plugins en Python, Lua y JavaScript |
| [docs/es/PROTOCOL.md](docs/es/PROTOCOL.md) | IRC, IRCv3 y DCC |
| [docs/es/ACCESSIBILITY.md](docs/es/ACCESSIBILITY.md) | Accesibilidad |
| [docs/es/TRANSLATING.md](docs/es/TRANSLATING.md) | Traducir xIRC |
| [docs/es/PERFORMANCE.md](docs/es/PERFORMANCE.md) | Rendimiento medido |
| [docs/es/DEVELOPER_GUIDE.md](docs/es/DEVELOPER_GUIDE.md) | Guía para desarrolladores |
| [docs/es/MANUAL_TESTS.md](docs/es/MANUAL_TESTS.md) | Pruebas manuales antes de una versión |
| [docs/es/WEBSITE.md](docs/es/WEBSITE.md) | La web irc.xbnc.org y su wiki |
| [ARCHITECTURE.es.md](ARCHITECTURE.es.md) · [SECURITY.es.md](SECURITY.es.md) · [FAQ.es.md](FAQ.es.md) · [CONTRIBUTING.es.md](CONTRIBUTING.es.md) · [INSTALL.es.md](INSTALL.es.md) | |

## Enlaces

- xIRC: <https://irc.xbnc.org/es/> · Wiki de xIRC: <https://irc.xbnc.org/es/wiki/> (esta documentación,
  convertida en web; ver [docs/es/WEBSITE.md](docs/es/WEBSITE.md))
- xBNC: <https://xbnc.org> · Wiki de xBNC: <https://xbnc.org/wiki/> · Código de xBNC: <https://github.com/x-bnc/xbnc>

## Autoría y licencia

© 2026 Luis P. (y2k) · Software libre con licencia GPL-3.0-or-later ([LICENSE](LICENSE))

Puedes usar, estudiar, modificar y compartir xIRC según los términos de la Licencia Pública General de GNU,
versión 3 o posterior, que obligan a que toda copia y toda versión modificada conserven este aviso de copyright y
la misma licencia. Las contribuciones son bienvenidas ([CONTRIBUTING.es.md](CONTRIBUTING.es.md)).

xBNC se distribuye con su propia licencia (Apache 2.0).
