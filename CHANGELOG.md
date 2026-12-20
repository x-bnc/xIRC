# Registro de cambios

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el proyecto usa
[versionado semántico](https://semver.org/lang/es/).

## [1.0.0] — 2026-12-19

Primera versión estable de xIRC, el cliente IRC de [xBNC](https://xbnc.org).

### Identidad visual
- Logotipos oficiales para fondo claro y oscuro, icono de aplicación en todos los tamaños (PNG, ICO, ICNS).
- Tema **Carbón** por defecto: negro carbón con verde xIRC como color primario. Tema **Claro** con verde oscuro.
- Galería de temas (Carbón, Claro, Alto contraste, Solarized, Dracula, Nord, Gruvbox), editor visual,
  importación y exportación en JSON. Modo compacto y escala de la interfaz.
- Interfaz moderna en todos los temas: zonas separadas por tonos en lugar de bordes, controles redondeados,
  iconos propios, cabecera limpia, barra del canal con su nombre y tema, campo de escritura con los botones
  integrados, panel de redes con encabezados por red y contador de no leídos, lista de usuarios agrupada por
  rango, barras de desplazamiento finas.
- El estilo de mensajes moderno es el predeterminado, con el texto alineado con el nick y la letra normal del
  sistema (la monoespaciada sigue disponible en Preferencias).

### xBNC
- Tipo de conexión «Cuenta de xBNC» y asistente de primer arranque.
- `soju.im/bouncer-networks` y `-notify`: todas las redes con una sola cuenta, altas y bajas automáticas.
- `draft/read-marker` (marcas de leído entre dispositivos), `draft/chathistory` con `AFTER`/`TARGETS`,
  `draft/event-playback`, eliminación de duplicados por `msgid`.
- Menú xBNC (`*status`, añadir red, recuperar historial, panel web, wiki).
- Certificados autofirmados aceptados por huella SHA-256 (TOFU) y fijados.

### Conversación
- Estilo moderno con mensajes agrupados y avatares; estilo clásico.
- Respuestas (`+draft/reply`) y reacciones (`+draft/react`), «está escribiendo…» (`+typing`).
- Entradas y salidas consecutivas agrupadas en una línea; línea de «mensajes nuevos».
- Vistas previas de enlaces, imágenes y vídeos (miniatura con botón de reproducir, que abre el vídeo en tu
  reproductor o navegador): desactivadas, al pulsar o automáticas solo para gente conocida.
- Selector de emoji, `:códigos:` y autocompletado de emoji; selector de colores IRC.
- Subida de archivos con `soju.im/FILEHOST` cuando el servidor lo ofrece y a servicios HTTPS configurables.
- Texto de derecha a izquierda (árabe, hebreo) y CJK bien mostrados; el corrector no marca escrituras sin
  diccionario.

### Historial y búsqueda
- Historial en SQLite con búsqueda de texto completo (FTS5, sin distinguir acentos), filtros y exportación.
- Las ventanas muestran las últimas líneas guardadas al abrirse y cargan las anteriores al subir hasta arriba,
  de 200 en 200, hasta el primer mensaje guardado. Los registros de texto son opcionales.

### Productividad y operadores
- Paleta de comandos (Ctrl+P), ventanas separables, F6 para recorrer paneles.
- Identidades reutilizables entre redes.
- Panel de operador: modos, tema y listas de bans/excepciones/invitaciones; motivos de expulsión;
  confirmación de acciones masivas; protección anti-flood por canal.

### Scripting y plugins
- Lenguaje de scripts estilo mIRC: alias, eventos, `if/while`, variables persistentes, temporizadores y más de
  60 identificadores; editor con resaltado (Alt+R); `/script`.
- Plugins en Python, Lua y JavaScript con la misma API versionada y permisos declarados; Lua y JavaScript sin
  acceso a archivos ni red. Cinco plugins de ejemplo.
- Catálogo de plugins dentro de la app con comprobación de sha256 y permisos; catálogo listo para publicar.

### Seguridad y mantenimiento
- Bloqueo de xIRC con contraseña (scrypt) e historial cifrado en disco opcional (AES-256-GCM).
- Cifrado de mensajes de extremo a extremo con FiSH (CBC/ECB y DH1080), compatible con mIRC, HexChat, WeeChat,
  irssi y el `*crypt` de xBNC: `/setkey`, `/delkey`, `/key`, `/keyx`.
- Comprobación de actualizaciones (estable/beta) en GitHub con notas de la versión; instalación verificada con
  SHA256SUMS y firma Ed25519; *Ayuda → Novedades de esta versión*.
- Contraste WCAG 2.1 AA en todos los temas (también los personalizados) y foco del teclado siempre visible.
- Informe de errores revisable (sin mensajes ni contraseñas) que se puede copiar o enviar como incidencia.

### Base de la versión
- Motor IRC propio (RFC 1459/2812 + IRCv3: CAP 302, SASL PLAIN/EXTERNAL, STS, message-tags, server-time,
  batch, labeled-response, echo-message, MONITOR/ISON, …), TLS verificado, IPv4/IPv6, proxies SOCKS5/HTTP,
  reconexión automática.
- DCC (archivos activos/pasivos con reanudación y chat), capturador de URL, usuarios vigilados,
  corrector ortográfico, notificaciones, favoritos, ignorados, 61 comandos.
- Interfaz en español e inglés; base para más idiomas (Weblate/JSON).
- Modo terminal `xirc --tui`.

### Distribución
- `install.sh` crea entrada en el menú, **icono en el escritorio** y, en macOS, `~/Applications/xIRC.app`;
  `install.ps1` crea accesos directos con icono.
- Paquetes `.deb`, `.rpm`, Arch, Flatpak, Snap, instalador Inno Setup, `.dmg`, manifiestos de winget y
  Homebrew, repositorio APT firmado.
- Firma de artefactos (GPG, Authenticode, Apple notarization, Ed25519 para el actualizador) y GitHub Actions
  para pruebas en Linux, Windows y macOS, pruebas contra siete servidores IRC reales, fuzzing, prueba de carga
  y publicación de versiones.

### Notas
- STARTTLS no se implementa a propósito (obsoleto en IRCv3; se usa STS).
- FiSH es el cifrado que entienden los clientes IRC; sus límites (Blowfish, sin secreto hacia adelante, DH1080
  sin autenticar) se explican en docs/ENCRYPTION.md.
- Un bucle infinito en un plugin de JavaScript o Python bloquea xIRC; los de Lua se detienen solos.
- Corregido: `requirements.txt` fijaba versiones que no se instalaban con Python 3.10 (Ubuntu 22.04).
- Corregido: el script de firma calculaba las sumas SHA-256 antes de firmar los ejecutables de Windows y macOS.

[1.0.0]: #100--2026-12-19
