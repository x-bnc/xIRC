# Pruebas manuales antes de una versión

[English](../MANUAL_TESTS.md) · **Español**

GitHub Actions prueba cada cambio en Linux, Windows y macOS, construye cada paquete en su propio sistema, lo
instala y lo arranca con `xirc --self-test` (ver [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md)). Algunas cosas solo
las puede comprobar una persona en un equipo real: las ventanas propias del sistema (SmartScreen, Gatekeeper, el
llavero), un escritorio con Wayland, un lector de pantalla, tu propio bouncer y el servidor de la web. Estas son
sus listas de comprobación.

Marca cada punto cuando pase. Si alguno falla, abre una incidencia con *Ayuda → Informar de un problema…* en xIRC
e indica qué punto era.

## Windows 10 y 11

Instalador (`xIRC-<versión>-setup.exe`):

- [ ] Mientras la versión no esté firmada, SmartScreen muestra «Windows protegió su PC»; *Más información →
      Ejecutar de todas formas* abre el instalador. Cuando el certificado esté en los secretos de GitHub
      ([INSTALL.es.md](../../INSTALL.es.md#firma-para-windows-y-macos)), aparece el editor y no hay aviso.
- [ ] El instalador habla el idioma de tu Windows (inglés, español, francés, alemán, portugués o italiano).
- [ ] Las opciones *acceso directo en el escritorio* y *Abrir enlaces irc:// con xIRC* funcionan: el icono está en
      el escritorio y un enlace `irc://irc.example.org/#xirc` en el navegador abre xIRC en ese canal.
- [ ] xIRC arranca en el idioma de Windows, también los botones propios de Qt (Sí, No, Cancelar).
- [ ] El icono de la bandeja llena su hueco junto al reloj; *Preferencias → Notificaciones → Icono de la
      bandeja* lo cambia a blanco o negro y el cambio es inmediato.
- [ ] Una mención con la ventana en segundo plano muestra una notificación de Windows.
- [ ] Una contraseña guardada aparece en *Administrador de credenciales → Credenciales de Windows* y nunca en los
      archivos de `%APPDATA%\xirc`.
- [ ] Con la pantalla al 150 % y al 200 % el texto se ve nítido y nada queda cortado; *Preferencias → Apariencia →
      Escala de la interfaz* cambia el tamaño tras reiniciar.
- [ ] *Configuración → Aplicaciones → xIRC → Desinstalar* pregunta si borrar tu configuración, historial,
      registros y contraseñas, y hace lo que respondas.

Edición portable (`xIRC-<versión>-windows-portable.zip`):

- [ ] Descomprímela en una memoria USB y abre `xIRC\xirc.exe`: arranca sin instalar nada.
- [ ] Al añadir una red aparece una carpeta `xirc-data` junto a `xirc.exe`, y `%APPDATA%\xirc` no existe.
- [ ] Al borrar `portable.txt`, el siguiente arranque usa el perfil de usuario.

## macOS (Apple Silicon)

- [ ] El `.dmg` se abre y xIRC se puede arrastrar a *Aplicaciones*.
- [ ] Mientras la versión no esté notarizada, el primer arranque necesita *Ajustes del Sistema → Privacidad y
      seguridad → Abrir igualmente*; una vez notarizada, se abre con doble clic y sin aviso.
- [ ] Al guardar una contraseña se pide el llavero una vez; aparece en *Acceso a Llaveros* como «xirc».
- [ ] El icono de la barra de menús sigue a la barra clara u oscura cuando el icono de la bandeja es negro o
      blanco.
- [ ] Cambiar *Ajustes del Sistema → Apariencia* entre claro y oscuro no deja textos ilegibles.
- [ ] Los atajos usan `⌘`: `⌘,` abre Preferencias y `⌘Q` sale.
- [ ] Las notificaciones aparecen en el centro de notificaciones tras permitirlas la primera vez.

## Linux con Wayland (GNOME y KDE Plasma)

Arranca xIRC desde una sesión Wayland (`echo $XDG_SESSION_TYPE` dice `wayland`).

- [ ] La ventana se abre, cambia de tamaño y lo recuerda; las ventanas separadas se pueden mover.
- [ ] En KDE aparece el icono de la bandeja; en GNOME aparece con la extensión *AppIndicator*, y sin ella xIRC
      sigue funcionando (cerrar la ventana entonces sale en lugar de ocultarla).
- [ ] Copiar una línea del panel de xBNC en el navegador y pegarla en *Mis xBNC → Pegar líneas…* funciona.
- [ ] Con escalado fraccionario (125 %, 150 %) el texto y los iconos se ven nítidos.
- [ ] Las notificaciones aparecen (usan la bandeja, así que en GNOME también necesitan la extensión
      *AppIndicator*).
- [ ] La entrada del menú y el icono del escritorio que crea `install.sh` muestran el icono de xIRC.

## Lectores de pantalla

NVDA en Windows, VoiceOver en macOS y Orca en Linux.

- [ ] Cada botón de la barra de herramientas y del campo de escritura se lee con su nombre, no como «botón».
- [ ] F6 pasa entre la lista de redes, la conversación, el campo de escritura y la lista de usuarios, y se anuncia
      cada uno.
- [ ] Con *Anunciar menciones y privados a los lectores de pantalla* (Preferencias → Seguridad, activado por
      defecto), una mención en otra ventana se lee en voz alta.
- [ ] La paleta de comandos (Ctrl+P) lee cada resultado al moverse con ↑/↓.
- [ ] En Preferencias, el buscador filtra las opciones y el lector dice lo que queda; Tab llega a todas las
      opciones de la página en orden.
- [ ] Con el tema Alto contraste, el foco siempre se ve.

## Actualizar desde la versión anterior

La actualización se comprueba automáticamente (`tests/test_selfupdate.py` y `tests/test_ui.py`), pero sustituir
un programa en marcha solo se puede probar en cada sistema. Con la versión anterior instalada, publica la nueva
como versión de prueba, elige *Preferencias → Seguridad → Canal de actualizaciones → Beta* y usa *Herramientas →
Buscar actualizaciones…*:

- [ ] Instalador de Windows: **Instalar ahora** cierra xIRC, el instalador muestra su progreso y xIRC vuelve a
      abrirse con la versión nueva (*Ayuda → Acerca de xIRC*); las redes y el historial siguen ahí.
- [ ] Edición portable de Windows: xIRC se cierra y vuelve a abrirse con la versión nueva; la carpeta `xirc-data`
      junto a `xirc.exe` no cambia.
- [ ] macOS: xIRC se cierra, se sustituye `/Applications/xIRC.app` y vuelve a abrirse; Gatekeeper no protesta si
      la versión está firmada y notarizada.
- [ ] `.deb`: el sistema pide tu contraseña, se instala el paquete y xIRC pide reiniciar.
- [ ] Ejecutable de Linux (`.tar.gz`): xIRC se cierra y vuelve a abrirse con la versión nueva.
- [ ] Plugins: con un plugin del catálogo instalado y una versión más nueva en el catálogo, la barra de estado dice
      *Plugins actualizados* unos segundos después de abrir xIRC; una versión con permisos nuevos espera en
      *Plugins → Catálogo…*.

## Tu xBNC

Con tu propio xBNC, varios servidores o usuarios y varias redes. Usa tus cuentas reales, pero no pegues sus
direcciones ni contraseñas en una incidencia.

- [ ] *Mis xBNC → Pegar líneas…* con las líneas de todas las redes de todas las cuentas añade una entrada por red,
      cada una con su servidor, usuario, red y dispositivo.
- [ ] La contraseña se pide una vez por cuenta y todas las redes de esa cuenta se conectan.
- [ ] *Mis xBNC → Estado…*, con un token de solo lectura del panel, muestra la versión, el tiempo en marcha y
      cada red con su estado, nick y canales.
- [ ] Tras una noche desconectado, el historial que guardó xBNC aparece una sola vez, con la hora real de cada
      mensaje y sin duplicados; la ventana sigue respondiendo mientras llega.
- [ ] Leer un canal en un dispositivo lo marca como leído en otro conectado a la misma cuenta.
- [ ] Con el módulo CTCP de xBNC desactivado (cuando está activado, xBNC responde él mismo a VERSION),
      `/ctcp <tu nick> VERSION` desde otro cliente responde `xIRC v<versión> · <tu sistema> via xBNC <versión> -
      https://xbnc.org`.
- [ ] Al reiniciar xBNC, xIRC se reconecta solo y entra en los mismos canales.
- [ ] Una contraseña equivocada: xIRC muestra la explicación de xBNC en la ventana del servidor y deja de
      reintentar.

## La web en el servidor

Tras `xirc-admin site` (o una versión publicada) con el servidor preparado como indica
[WEBSITE.md](WEBSITE.md):

- [ ] `https://irc.xbnc.org/` y `/es/`, `/fr/`, `/de/`, `/pt/`, `/it/` cargan, cada una en su idioma y con las
      capturas en ese idioma; `/wiki/` y `/es/wiki/` cargan y su buscador encuentra «SASL».
- [ ] El menú de idioma lleva a la misma página en cada idioma; un navegador en otro idioma que la página tiene
      muestra la barra de sugerencia en ese idioma, nunca una redirección.
- [ ] `curl -sI https://irc.xbnc.org/` muestra `Strict-Transport-Security`, la `Content-Security-Policy` y
      `X-Content-Type-Options: nosniff`; `http://` redirige a `https://`.
- [ ] Una página que no existe (`/nada/`) muestra la página 404 con el diseño de la web.
- [ ] Los botones de descarga apuntan a los archivos de la versión publicada y se descargan.
- [ ] Al compartir la dirección en una aplicación de chat se ve la imagen de ese idioma.
- [ ] La elección de tema oscuro/claro se recuerda entre páginas, y la página funciona con JavaScript desactivado.
