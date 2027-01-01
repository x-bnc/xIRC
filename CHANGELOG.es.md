# Registro de cambios

[English](CHANGELOG.md) · **Español**

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el proyecto usa
[versionado semántico](https://semver.org/lang/es/).

## [1.1.0] — 2026-12-31

Una interfaz más amigable: xIRC te dice qué puedes hacer en cada paso.

### Añadido
- **Página de inicio.** Sin ninguna conversación abierta, el centro de la ventana te ofrece qué hacer: conectarte a
  una red IRC, usar tu xBNC, entrar en un canal o traer tus redes de otro cliente. También muestra tus redes, cada
  una con un botón para conectarla o abrirla. El logo e **Inicio** (`Alt+Inicio`) vuelven a ella.
- **Avisos en la ventana de la red.** Cuando estás conectado y aún no has entrado en ningún canal, una línea encima
  del campo de escritura ofrece **Entrar en un canal** y **Ver la lista de canales**; si la red está desconectada,
  ofrece **Conectar** y **Editar la red**.
- Diálogo **Entrar en un canal** (`Ctrl+J`): escribe el nombre (la `#` se pone sola), elige uno de tus canales,
  añade su contraseña y decide si entrar cada vez que te conectes. **Buscar en la lista de canales…** abre la lista.
- **Cualquier servidor en el asistente:** «Otra red (escribir su dirección)» pide servidor, puerto y TLS.
- **Vista previa en directo** en Preferencias → Apariencia: el tema, el estilo de los mensajes, la fuente, el
  tamaño y los formatos se ven en unas líneas de chat antes de guardar.
- **Actualizaciones en todos los sistemas.** **Instalar ahora** descarga el paquete de tu instalación (instalador o
  edición portable de Windows, app de macOS, `.deb`, ejecutable de Linux o `install.sh`), comprueba su SHA-256 y la
  firma de los responsables, y lo instala; si hace falta, xIRC se cierra y abre la versión nueva por sí solo. Tu
  configuración y tu historial se conservan.
- **Los plugins se actualizan solos desde el catálogo de GitHub**: una versión nueva que no pide permisos nuevos se
  instala y se recarga al iniciar; una que pide más te espera, y **Actualizar todos** en el catálogo muestra qué
  podrá hacer cada uno (*Preferencias → Avanzado*).
- **75 redes conocidas, en orden alfabético**, en el asistente y en *Lista de redes → Red conocida…*: las redes
  que ofrecen la mayoría de clientes IRC, con sus servidores, TLS e inicio de sesión, y la codificación de texto
  correcta en las redes que aún usan una antigua (cirílico, turco…).
- **Web:** estadísticas de visitas con Google Analytics, solo después de que el visitante las acepte en un aviso
  (modo de consentimiento v2, sin funciones de publicidad), una página de privacidad en los seis idiomas y un enlace
  **Cookies** para cambiar lo elegido. Las direcciones antiguas y cortas (`/index.html`, nombres `.html`, `/en/`,
  `/docs/NETWORKS.md`, `/download`, `/changelog`…) reciben una redirección permanente (301) a la dirección amigable
  de la página, con las mismas reglas para `.htaccess`, Apache y nginx (`scripts/build_site.py --server-confs`). El
  mapa del sitio incluye las páginas de privacidad.

### Cambiado
- La barra superior dice qué hacen sus botones principales: **Redes**, **Entrar en un canal** y **Preferencias**,
  con **Inicio** delante.
- Seis menús en lugar de ocho: **xIRC**, **Conversación**, **Ver**, **Herramientas**, **xBNC** y **Ayuda**. Los
  antiguos menús Servidor, Ventana y Favoritos pasan a Conversación y Herramientas.
- Las preferencias se agrupan por tareas (Lo básico, Mensajes y archivos, Personalizar, Privacidad y seguridad,
  Para expertos). Apariencia muestra lo que más se busca; el resto está en **Más opciones de apariencia**, y el
  buscador las abre cuando encuentra ahí una opción.
- En **Editar red**, la identidad, los nicks alternativos, el usuario y el nombre real están en **Más opciones**.
- Si al arrancar no se conecta ninguna red, xIRC muestra la página de inicio en lugar de abrir la lista de redes.
- La ventana de conexión tiene dos pestañas grandes, **Red IRC** y **Mi xBNC**, siempre a la vista; se abre en la
  elegida en la página de inicio y rellena tu nick.
- El formulario de xBNC muestra solo servidor, puerto, usuario, contraseña, redes y nick, y un atajo para pegar la
  línea `/server` del panel; el dispositivo, el panel web, todas las redes en una conexión y la vista previa están en
  **Más opciones**.
- *Importar de otro cliente IRC…* es el nuevo nombre de la ventana de importar, y ni la app ni la documentación
  comparan ya xIRC con otros clientes.
- **La versión se escribe en un solo sitio** y la decide la etiqueta de la versión: `scripts/set_version.py` pone
  `vX.Y.Z` en el código y en los archivos de empaquetado, y todo lo demás (la app, los paquetes, la web, las
  capturas) la toma de ahí. La app la muestra como `xIRC v1.1.0`, también en el mensaje de salida y en la respuesta
  a CTCP VERSION.

### Corregido
- Los campos, desplegables, botones y casillas nunca quedan más bajos de lo que necesita su texto, así que lo que
  llevan escrito nunca se corta; una ventana crece al abrir **Más opciones** y se desplaza si la pantalla es
  pequeña. Una prueba abre todas las ventanas, con todas las opciones a la vista, y lo comprueba.
- **Importar de otro cliente IRC:** un mensaje largo (como la ruta de la carpeta de configuración en Windows) se
  ve entero; la ventana crece en lugar de cortar sus últimas líneas.
- El mensaje de salida es `xIRC v1.1.0 - https://irc.xbnc.org` salvo que escribas el tuyo (*Preferencias →
  Conversación*); el antiguo `xIRC` por defecto pasa a ser el nuevo.
- Un `server-time` sin zona horaria ya no rompe el orden de los mensajes (se lee como UTC).
- Una red que anuncia `CHANTYPES=` (sin canales) se entiende, y al retirar `NICKLEN` o `TARGMAX` vuelven sus valores
  por defecto; sin `TARGMAX`, `JOIN` y `PART` aceptan varios canales, como dice Modern IRC.
- Pegar texto con saltos de línea de Windows (CR LF) o un CR suelto envía cada línea en lugar de rechazar el mensaje.
- CTCP `SOURCE` responde con la dirección del código fuente.

### Seguridad
- Tu contraseña para NickServ, Q, AuthServ o X (`IDENTIFY`, `AUTH`, `LOGIN`, `SET PASSWORD`…) nunca se muestra en la
  ventana, ni se guarda en el historial ni en los registros de texto: aparece `IDENTIFY ••••••`.
- Un enlace `irc://` a un servidor que no tienes guardado pregunta antes de conectar, porque ese servidor ve tu
  dirección IP y tu nick.
- Las vistas previas de enlaces solo abren direcciones públicas: nunca este equipo, la red local ni otras
  direcciones privadas, tampoco tras una redirección.
- Una oferta DCC no puede hacer que xIRC se conecte a este equipo (salvo que el servidor IRC esté en él) ni a
  direcciones de enlace local o reservadas, y una descarga nunca crece más allá del tamaño anunciado.
- Un nick con caracteres de control de dirección (U+202E…) ya no puede dar la vuelta al resto de la línea.
- Cada línea enviada se comprueba una vez más contra CR, LF y NUL, así que ningún texto puede convertirse en otro
  comando.

## [1.0.0] — 2026-12-23

Primera versión estable de xIRC, el cliente IRC de [xBNC](https://xbnc.org).

### Lo más destacado
- Hecho para xBNC: pega las líneas de tu panel y aparecen todas tus redes, con historial y marcas de lectura compartidos.
- IRC moderno en cualquier red: IRCv3, SASL y los servicios habituales, TLS siempre verificado y todos los numéricos de Modern IRC.
- Cómodo para el día a día: mensajes agrupados y compactos, vista de menciones, búsqueda en el historial, paleta de comandos.
- A tu manera: un lenguaje de scripts, plugins en Python, Lua y JavaScript, 10 temas y 6 idiomas.
- Seguro y privado por defecto: contraseñas en el llavero del sistema, bloqueo e historial cifrado opcionales, FiSH.

### Identidad visual
- Logotipos oficiales para fondo claro y oscuro, icono de aplicación en todos los tamaños (PNG, ICO, ICNS).
- Tema **Carbón** por defecto: negro carbón con verde xIRC como color primario. Tema **Claro** con verde oscuro.
- Galería de temas (Carbón, Claro, Alto contraste, Solarized, Dracula, Nord, Gruvbox y tres propios:
  Medianoche, Papel y Ámbar), editor visual, importación y exportación en JSON. Modo compacto y escala de la
  interfaz.
- Interfaz moderna en todos los temas: zonas separadas por tonos en lugar de bordes, controles redondeados,
  iconos propios, cabecera limpia, barra del canal con su nombre y tema, campo de escritura con los botones
  integrados, panel de redes con encabezados por red y contador de no leídos, lista de usuarios agrupada por
  rango, barras de desplazamiento finas.
- El estilo de mensajes compacto es el predeterminado: mensajes agrupados por persona con poco espacio entre
  ellos bajo una cabecera `[ nick ] - 13:19`, con el texto alineado con el nick. Todo el chat —mensajes, líneas
  del servidor y MOTD— usa una sola fuente, la monoespaciada del sistema, a un único tamaño legible (12 pt). El
  estilo moderno, más espaciado, el clásico, el formato de la cabecera, la fuente y los tamaños están en
  Preferencias.

### xBNC
- Conexión exactamente como indica el panel de xBNC: una entrada por red y la contraseña de servidor
  `usuario/red@dispositivo:contraseña` (la línea `/server` del panel, p. ej.
  `/server bnc.example.com +6697 alice/ExampleNet@xirc:contraseña`).
- Formulario de xBNC (asistente, *Mis xBNC* y Lista de redes): pega la línea del panel y se rellenan
  servidor, puerto, TLS, usuario, red y dispositivo; varias redes crean una entrada cada una; vista previa de la
  contraseña de servidor y de la línea `/server`.
- *xBNC → Mis xBNC* (Ctrl+Shift+B): todas las conexiones de xBNC agrupadas por cuenta (un usuario en un
  servidor) —varios servidores, usuarios y redes—; pegar muchas líneas `/server` a la vez, comprobando cada una;
  una contraseña por cuenta; nunca dos entradas con el mismo nombre.
- Si xBNC rechaza el inicio de sesión, su explicación aparece en la ventana del servidor y xIRC deja de
  reconectar (xBNC bloquea las direcciones tras fallos repetidos).
- Modo avanzado opcional «todas mis redes en una sola conexión» (`soju.im/bouncer-networks` y `-notify`); una
  entrada normal ya no pide esa capacidad, que xBNC convierte en una conexión de control.
- `draft/read-marker` (marcas de leído entre dispositivos), `draft/chathistory` con `AFTER`/`TARGETS`,
  `draft/event-playback`, eliminación de duplicados por `msgid`.
- Menú xBNC (`*status`, añadir red —también crea su entrada en xIRC—, recuperar historial, panel web, wiki).
  El panel web se busca solo en el servidor (HTTPS en el 443, el 8443 o el puerto de IRC, respondiendo a
  `/api/v1/health`) y se recuerda; si no se encuentra, se pide su dirección.
- Certificados autofirmados aceptados por huella SHA-256 (TOFU) y fijados.
- *Mis xBNC → Estado…* muestra cada cuenta tal como la ve el panel de xBNC —versión, tiempo en marcha y, por
  red, su estado, nick, canales, dispositivos conectados y último error—, leída con un token de API de solo
  lectura guardado en el llavero del sistema.
- Todo lo de xBNC pasa por *Mis xBNC* (desaparece la opción de menú aparte «Pegar conexiones de xBNC…»).

### Conexión a redes IRC
- Métodos de inicio de sesión: SASL PLAIN/EXTERNAL, NickServ, bots de servicios (los habituales, listos para
  elegir, o cualquier otro con su dirección y su mensaje) y Login on Connect.
- Modos de usuario al conectar (p. ej. `+x`) y espera opcional al inicio de sesión o al host oculto antes de
  entrar en los canales, con tiempo máximo.
- Lista de redes conocidas con configuración comprobada ([Redes](docs/es/NETWORKS.md)), con TLS solo donde el
  certificado es válido.
- `/server servidor [+]puerto [contraseña]`: conecta a una red guardada o crea una nueva.
- Dirección local de origen; las contraseñas de servidor erróneas (464) y los bans (465) detienen la reconexión.
- Todos los numéricos del documento Modern IRC (modern.ircdocs.horse) tratados y probados uno a uno; los errores
  van a la ventana del canal o de la conversación de la que hablan.
- CTCP VERSION responde `xIRC 1.0.0 · Ubuntu 24.04 (Linux 6.8, x86_64) - https://irc.xbnc.org`, con el sistema y
  su versión leídos del equipo y nada que te identifique; a través de xBNC, la versión y la dirección de xBNC en
  su lugar: `… via xBNC 1.1.12 - https://xbnc.org`.

### Conversación
- Estilos compacto y moderno con mensajes agrupados; estilo clásico. Fotos de perfil (IRCv3 metadata, la clave registrada
  `avatar`), desactivadas por defecto y solo en las redes que las comparten; la tuya se publica en ellas.
- Respuestas (`+draft/reply`) y reacciones (`+draft/react`), «está escribiendo…» (`+typing`).
- Entradas y salidas consecutivas agrupadas en una línea; línea de «mensajes nuevos».
- La presentación del servidor (datos, número de usuarios y MOTD) plegada en una línea que se abre al pulsarla;
  los MOTD hechos con figlet, la ayuda del servidor y demás arte ASCII, con letra de ancho fijo y sus espacios.
- `/help` agrupado por la función de cada comando, en columnas alineadas.
- Las redes se pliegan en el panel de redes (con su flecha, un doble clic, ←/→ o *Ver → Plegar todas las
  redes*); una red plegada muestra una sola insignia con sus mensajes sin leer, y la lista lo recuerda.
- Las listas, árboles y tablas mantienen espacio entre filas en cualquier escritorio; *Mis xBNC* cabe en
  pantallas pequeñas.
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
- *Herramientas → Menciones* (Ctrl+Shift+H) reúne todos los mensajes que te mencionan; el contador de menciones
  de la barra de estado también la abre.
- Importar de otro cliente IRC: redes, servidores, nicks, canales de entrada automática e
  identificaciones de su lista de redes (`servlist.conf` o `servers.ini`), y sus alias de una línea;
  las contraseñas van al llavero.
- Preferencias agrupadas en cuatro secciones, con un buscador que encuentra cualquier opción (sin importar
  tildes ni mayúsculas).
- La barra de estado cuenta los usuarios del canal; el aviso de conexión sin cifrar aparece una vez por red y
  sesión.
- Identidades reutilizables entre redes.
- Panel de operador: modos, tema y listas de bans/excepciones/invitaciones; motivos de expulsión;
  confirmación de acciones masivas; protección anti-flood por canal.

### Scripting y plugins
- Lenguaje de scripts: alias, eventos, `if/while`, variables persistentes, temporizadores y más de
  60 identificadores; editor con resaltado (Alt+R); `/script`.
- Plugins en Python, Lua y JavaScript con la misma API versionada y permisos declarados; Lua y JavaScript sin
  acceso a archivos ni red. Cinco plugins de ejemplo.
- Catálogo de plugins dentro de la app con comprobación de sha256 y permisos; catálogo listo para publicar.

### Seguridad y mantenimiento
- Bloqueo de xIRC con contraseña (scrypt) e historial cifrado en disco opcional (AES-256-GCM).
- Cifrado de mensajes de extremo a extremo con FiSH (CBC/ECB y DH1080), compatible con el FiSH de otros
  clientes IRC y el `*crypt` de xBNC: `/setkey`, `/delkey`, `/key`, `/keyx`.
- Comprobación de actualizaciones (estable/beta) en GitHub con notas de la versión; instalación verificada con
  SHA256SUMS y firma Ed25519; *Ayuda → Novedades de esta versión*, que también se muestra una vez tras
  actualizar.
- Contraste WCAG 2.1 AA en todos los temas (también los personalizados) y foco del teclado siempre visible.
- Informe de errores revisable (sin mensajes ni contraseñas) que se puede copiar o enviar como incidencia.
- *Ayuda → Informar de un problema…* abre una incidencia de GitHub ya rellena con la versión y el sistema, con
  tus direcciones, servidores y correos sustituidos; no se envía nada hasta que tú la publicas.

### Base de la versión
- Motor IRC propio (RFC 1459/2812 + IRCv3: CAP 302, SASL PLAIN/EXTERNAL, STS, message-tags, server-time,
  batch, labeled-response, echo-message, MONITOR/ISON, …), TLS verificado, IPv4/IPv6, proxies SOCKS5/HTTP,
  reconexión automática.
- DCC (archivos activos/pasivos con reanudación y chat), capturador de URL, usuarios vigilados,
  corrector ortográfico, notificaciones, favoritos, ignorados, 65 comandos.
- Interfaz en inglés, español, francés, alemán, portugués de Brasil e italiano, también en los mensajes del
  núcleo (errores, avisos, ayuda de los comandos) y en los botones propios de Qt; el primer arranque usa el
  idioma del sistema; un texto que falte en una traducción sale en inglés; base para más idiomas (Weblate/JSON).
- Documentación completa en inglés (principal) y en español.
- Modo terminal `xirc --tui`.

### Distribución
- `install.sh` crea entrada en el menú, **icono en el escritorio** y, en macOS, `~/Applications/xIRC.app`;
  `install.ps1` crea accesos directos con icono.
- `install.sh` e `install.ps1` muestran una barra de progreso en lugar de la salida de pip (que queda en
  `install.log` y se muestra si un paso falla); `install.ps1` ahora se detiene si pip falla.
- Un icono propio para la bandeja (solo la marca, llenando el hueco junto al reloj) en todos los tamaños que piden
  los escritorios, en color o de un solo color para barras claras u oscuras.
- Edición portable para Windows (`xIRC-1.0.0-windows-portable.zip`): funciona sin instalar y guarda su
  configuración, historial y registros junto a ella.
- `./uninstall.sh --purge`, `uninstall.ps1 -Purge`, el desinstalador de Windows y `xirc --purge` borran también
  tu configuración, historial, registros y contraseñas guardadas, tras preguntar.
- Paquetes `.deb`, `.rpm`, Arch, Flatpak, Snap, instalador Inno Setup, `.dmg`, manifiestos de winget y
  Homebrew, repositorio APT firmado.
- Firma de artefactos (GPG, Ed25519 para el actualizador); la firma Authenticode de Windows y la firma y
  notarización de Apple están preparadas en `release.yml` y se activan solas al añadir los certificados como
  secretos de GitHub. GitHub Actions para pruebas en Linux, Windows y macOS, pruebas contra siete servidores IRC reales, fuzzing y prueba de
  carga.
- Las versiones solo las construye GitHub: pruebas, revisiones de seguridad (`pip-audit`, `bandit`,
  `gitleaks`), cada paquete instalado y arrancado con `xirc --self-test` en su propio sistema, procedencia
  firmada por GitHub y un borrador que `xirc-admin` verifica y firma antes de publicarlo.
- `xirc --self-test`: comprueba una copia instalada sin abrir ninguna ventana.

### Web
- <https://irc.xbnc.org>: página principal en seis idiomas y wiki en `/wiki` en inglés y en español, con
  capturas en cada idioma, una vista previa de cada tema, tema oscuro y claro,
  adaptada a móviles y ordenadores, con buscador, datos estructurados, mapa del sitio y una
  Content-Security-Policy estricta. La wiki es esta documentación: la genera `scripts/build_site.py` y el flujo
  `website.yml` la publica en el servidor al publicar una versión (docs/es/WEBSITE.md).
- *Ayuda → Wiki de xIRC* y *Ayuda → Sitio web de xIRC* la abren en el idioma de la interfaz.

### Notas
- STARTTLS no se implementa a propósito (obsoleto en IRCv3; se usa STS).
- FiSH es el cifrado que entienden los clientes IRC; sus límites (Blowfish, sin secreto hacia adelante, DH1080
  sin autenticar) se explican en docs/ENCRYPTION.md.
- Un bucle infinito en un plugin de JavaScript o Python bloquea xIRC; los de Lua se detienen solos.
- Rendimiento (docs/es/PERFORMANCE.md): los eventos llegan a la ventana en tramos de 30 ms como máximo, así que
  una ráfaga larga (un bouncer que repite horas de historial en seis redes) nunca la congela: 30 000 mensajes con
  pausas de menos de 0,1 s.
- Corregido: el inicio de sesión en xBNC usaba el orden `usuario@dispositivo/red` y, sin red, el modo de todas
  las redes; ahora sigue el formato del panel y una entrada por red.
- Corregido: algunas redes predefinidas usaban TLS en el puerto 6697 aunque no lo ofrecen (o no con un
  certificado válido), así que no se podía conectar a ellas.
- Corregido: menús con esquinas redondeadas que podían verse con esquinas opacas en algunos escritorios, el submenú de
  temas con solo dos temas, botones «…» cortados, textos de la interfaz en español con el idioma inglés y
  formularios que se cortaban por abajo.
- Corregido: `requirements.txt` fijaba versiones que no se instalaban con Python 3.10 (Ubuntu 22.04).
- Corregido: el script de firma calculaba las sumas SHA-256 antes de firmar los ejecutables de Windows y macOS.

[1.1.0]: #110--2026-12-31
[1.0.0]: #100--2026-12-23
