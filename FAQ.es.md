# Preguntas frecuentes

[English](FAQ.md) · **Español**

**¿Cómo conecto xIRC a mi xBNC?**
En el panel de xBNC abre *Redes → tu red → Conecta tu cliente IRC* y copia la línea `/server` (por ejemplo
`/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD`). En xIRC, *xBNC → Mis xBNC → Pegar líneas…*: pégala
(o una línea por conexión, todas las que tengas) con tu contraseña y pulsa *Añadir*. O escribe directamente esa línea
`/server` con tu contraseña en cualquier ventana de xIRC. Detalles en [docs/es/XBNC.md](docs/es/XBNC.md).

**xBNC dice «Say which network to use in the server password».**
Tu cuenta tiene varias redes y la entrada no dice cuál. Edita la red y escríbela en *Red* (el nombre corto del
panel). Una conexión es una red: para dos redes, dos entradas.

**xIRC dejó de reconectar a mi xBNC.**
xBNC rechazó el inicio de sesión (contraseña errónea, red desconocida…) y xIRC se detiene para que xBNC no
bloquee tu dirección tras fallos repetidos. El motivo está en la ventana del servidor. Corrígelo y vuelve a
conectar.

**¿Cómo abro xIRC sin la terminal?**
Después de `./install.sh` tienes xIRC en el menú de aplicaciones y un icono en el escritorio (doble clic). En
GNOME, si el icono del escritorio no se abre: clic derecho → *Permitir lanzar*.

**¿Cómo actualizo xIRC?**
xIRC te avisa cuando hay una versión nueva; pulsa **Instalar ahora**. Descarga el paquete de tu sistema (instalador
o edición portable de Windows, app de macOS, `.deb`, ejecutable de Linux o `install.sh`), comprueba su SHA-256 y la
firma de los responsables, y lo instala. Tu configuración y tu historial se conservan. Los plugins del catálogo
también se actualizan solos, salvo que una versión nueva pida permisos nuevos. Detalles en
[INSTALL.es.md](INSTALL.es.md).

**¿Cómo me conecto a una red?**
En la página de inicio (el logo, o *xIRC → Inicio*), pulsa *Conectarme a una red IRC*: elige una red de la
lista, u *Otra red* para escribir su dirección, escribe tu nick y pulsa *Conectar*. Tus redes guardadas también
están en la página de inicio y en *xIRC → Lista de redes* (Ctrl+S), cada una con su botón *Conectar*. *Red conocida…* añade una red con la
configuración comprobada (la lista está en [Redes](docs/es/NETWORKS.md)). Para cualquier otra red pulsa
*Añadir* e indica servidor y puerto (TLS suele ser el 6697), o escribe `/server irc.example.org +6697`.

**¿Cómo registro mi nick y entro automáticamente?**
Registra el nick con los servicios de la red (en la mayoría de las redes: `/msg NickServ REGISTER contraseña correo`). Luego
edita la red → *Autenticación* → *SASL PLAIN*, escribe tu cuenta y contraseña. SASL te identifica antes de entrar
en los canales, así que es preferible a NickServ IDENTIFY. Ver [docs/es/NETWORKS.md](docs/es/NETWORKS.md).

**¿Cómo inicio sesión en Undernet (X) o QuakeNet (Q)?**
Undernet: *Autenticación → Undernet Login on Connect*, con tu cuenta de X, la contraseña y los modos `+x!`
(inicia sesión y oculta tu IP antes de que nadie la vea). QuakeNet: *Bot de servicios*, elige *QuakeNet — Q* en
*Ejemplos…* y escribe tu cuenta y contraseña; con el modo de usuario `+x`, xIRC espera al host oculto antes de
entrar en los canales.

**¿Dónde se guardan mis contraseñas?**
En el almacén del sistema (GNOME Keyring/KWallet, Administrador de credenciales de Windows, Llavero de macOS).
Nunca en `config.json`. Si tu sistema no tiene almacén, xIRC te avisa y solo las recuerda durante la sesión.

**El servidor usa un certificado autofirmado y xIRC no conecta. ¿Puedo desactivar la verificación?**
No, pero no hace falta: xIRC te muestra la huella SHA-256 del certificado. Compárala con la del servidor (en
xBNC: `sudo xbncd info`) y pulsa *Confiar en este certificado*. Desde entonces solo se acepta ese certificado
exacto. También puedes añadir la CA en *Editar red → Autenticación → CA de confianza extra*.

**¿Por qué xIRC conecta a Undernet o QuakeNet sin cifrar?**
Esas redes no ofrecen TLS. xIRC te avisa en la ventana del servidor; con el Login on Connect de Undernet tu
contraseña solo va al servidor y tu IP queda oculta.

**¿Por qué no hay STARTTLS?**
IRCv3 lo declaró obsoleto porque un atacante puede impedir la actualización a TLS. xIRC usa TLS directo y STS.

**¿Cómo oculto las entradas y salidas de un canal concreto?**
Clic derecho sobre el canal en el panel izquierdo → *Ocultar entradas/salidas*. Para todos los canales:
*Preferencias → Conversación*.

**¿Cómo silencio las notificaciones de un canal?**
Clic derecho sobre el canal → *Silenciar notificaciones*.

**¿Cómo creo un comando propio?**
`/alias saludo /me saluda a $1` y luego `/saludo pepe`. Para alias con bloques, condiciones y eventos, abre el
editor de scripts (Alt+R). Ver [docs/es/SCRIPTING.md](docs/es/SCRIPTING.md).

**¿Cómo ignoro a alguien?**
`/ignore nick` (o con máscara y tipos: `/ignore *!*@host.example msg ctcp`). Se lista con `/ignore` y se quita
con `/unignore`.

**¿Puedo usar xIRC desde una memoria USB?**
Sí. En Windows, la edición portable (`xIRC-<versión>-windows-portable.zip`) funciona sin instalar y lo guarda todo en
la carpeta `xirc-data` junto a ella. En cualquier sistema, `xirc --portable carpeta` guarda configuración y
registros en esa carpeta.

**Uso otro cliente IRC. ¿Tengo que volver a escribir mis redes?**
No: *xIRC → Importar de otro cliente IRC…* lee su lista de redes (`servlist.conf` o `servers.ini`) y trae las
redes que marques, con sus servidores, nicks, canales de entrada automática e identificaciones (las contraseñas
van al llavero del sistema), además de sus alias de una línea. Las redes que ya tienes en xIRC se marcan
y no se tocan.

**¿Dónde están los mensajes que me mencionan?**
*Herramientas → Menciones* (Ctrl+Shift+H), o pulsa el contador de menciones de la barra de estado: todos los
mensajes que te mencionan, de todas las redes; un doble clic te lleva a cada uno.

**¿Dónde está mi historial? ¿Cómo busco un mensaje antiguo?**
Todo se guarda en `history.sqlite3` (carpeta de datos). *Herramientas → Buscar en el historial* (Ctrl+Shift+F)
busca en todas las redes y exporta los resultados. Si además quieres archivos de texto, activa *Guardar
registros de texto* en Preferencias (*Ayuda → Abrir carpeta de registros*).

**¿Cómo envío un archivo?**
Clic derecho sobre el nick → *Enviar archivo (DCC)…*, suelta el archivo en la ventana privada o usa
`/dcc send nick ruta`. El progreso aparece en *Herramientas → Transferencias DCC* (Ctrl+Shift+D).

**Las transferencias DCC no conectan.**
Si estás detrás de un router, activa *Preferencias → DCC → DCC pasivo*, o redirige un rango de puertos en el
router, ponlo en *Puerto mínimo/máximo* e indica tu IP pública. Al menos uno de los dos extremos debe poder
recibir conexiones.

**¿Puedo usar xIRC con Tor o un proxy?**
Sí: *Editar red → Conexión y proxy*, tipo SOCKS5, `127.0.0.1` puerto `9050` para Tor. El nombre del servidor
lo resuelve el proxy.

**¿Puedo escribir scripts?**
Sí, de dos tipos: scripts en el lenguaje de xIRC ([docs/es/SCRIPTING.md](docs/es/SCRIPTING.md)) y plugins en Python, Lua
y JavaScript ([docs/es/PLUGINS.md](docs/es/PLUGINS.md)).

**Prefiero el aspecto clásico, una línea por mensaje con la hora y letra de terminal.**
*Preferencias → Apariencia → Estilo de los mensajes → Clásico*. El chat ya usa la letra monoespaciada por defecto.

**El texto se ve muy pequeño (o muy grande). ¿Puedo cambiar la fuente?**
*Preferencias → Apariencia*: *Tamaño del chat* (mensajes, líneas del servidor y el MOTD; 12 pt por defecto),
*Tamaño de la interfaz* (menús y listas) y *Escala de la interfaz* (todo). Para otra fuente, desmarca *Usar la
fuente del sistema* y elige cualquiera instalada; *Cabecera de los mensajes agrupados* cambia la línea
`[ nick ] - 13:19`.

**¿Cómo cambio el color o el tema?**
*Ver → Tema de colores*, o *Ver → Temas* (Ctrl+Shift+Y) para crear el tuyo y exportarlo.

**¿Cómo cambio el idioma?**
*Preferencias → Apariencia → Idioma de la interfaz* (inglés, español, francés, alemán, portugués o italiano)
y reinicia xIRC. En el primer arranque xIRC usa el
idioma del sistema.

**¿Se cifran los mensajes de extremo a extremo?**
Si quieres, sí: con FiSH (`/setkey #canal clave` o `/keyx nick`), compatible con el FiSH de
otros clientes IRC y el `*crypt` de xBNC. Lee antes qué protege y qué no en [docs/es/ENCRYPTION.md](docs/es/ENCRYPTION.md).

**¿Puedo proteger el historial guardado en mi equipo?**
Sí: activa el bloqueo con contraseña y *Cifrar el historial* en *Preferencias → Seguridad*.

**¿Cómo veo mensajes antiguos de un canal?**
Sube hasta arriba en la conversación: xIRC carga los mensajes anteriores del historial de tu equipo, de 200
en 200. Para buscar algo concreto usa Ctrl+Shift+F.

**¿Funciona con árabe, hebreo, chino o japonés?**
Sí. Los mensajes de derecha a izquierda conservan su dirección y la puntuación en su sitio, y el corrector no
marca como errores las escrituras sin diccionario.

**¿Cómo quito el subrayado rojo de una palabra?**
Clic derecho sobre ella → *Añadir al diccionario*. El corrector se desactiva o cambia de idioma en
*Preferencias → Ortografía*.

**¿Cómo informo de un fallo?**
Arranca con `xirc --debug`, reproduce el problema y adjunta el archivo `xirc.log` (las contraseñas ya
aparecen ocultas). Ubicación: `~/.local/state/xirc/log/` en Linux, o la carpeta de datos en modo portátil.
