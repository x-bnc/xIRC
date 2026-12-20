# Preguntas frecuentes

**¿Cómo conecto xIRC a mi xBNC?**
*xBNC → Configurar xBNC (asistente)…*: servidor, puerto `6697`, usuario y contraseña del panel. Detalles en
[docs/XBNC.md](docs/XBNC.md).

**¿Cómo abro xIRC sin la terminal?**
Después de `./install.sh` tienes xIRC en el menú de aplicaciones y un icono en el escritorio (doble clic). En
GNOME, si el icono del escritorio no se abre: clic derecho → *Permitir lanzar*.

**¿Cómo me conecto a una red?**
Abre *xIRC → Lista de redes* (Ctrl+S), elige la red y pulsa *Conectar*. Para una red que no aparece, pulsa
*Añadir* e indica servidor y puerto (TLS suele ser el 6697).

**¿Cómo registro mi nick y entro automáticamente?**
Registra el nick con los servicios de la red (en Libera.Chat: `/msg NickServ REGISTER contraseña correo`). Luego
edita la red → *Autenticación* → *SASL PLAIN*, escribe tu cuenta y contraseña. SASL te identifica antes de entrar
en los canales, así que es preferible a NickServ IDENTIFY.

**¿Dónde se guardan mis contraseñas?**
En el almacén del sistema (GNOME Keyring/KWallet, Administrador de credenciales de Windows, Llavero de macOS).
Nunca en `config.json`. Si tu sistema no tiene almacén, xIRC te avisa y solo las recuerda durante la sesión.

**El servidor usa un certificado autofirmado y xIRC no conecta. ¿Puedo desactivar la verificación?**
No, pero no hace falta: xIRC te muestra la huella SHA-256 del certificado. Compárala con la del servidor (en
xBNC: `sudo xbncd info`) y pulsa *Confiar en este certificado*. Desde entonces solo se acepta ese certificado
exacto. También puedes añadir la CA en *Editar red → Autenticación → CA de confianza extra*.

**¿Por qué no hay STARTTLS?**
IRCv3 lo declaró obsoleto porque un atacante puede impedir la actualización a TLS. xIRC usa TLS directo y STS.

**¿Cómo oculto las entradas y salidas de un canal concreto?**
Clic derecho sobre el canal en el panel izquierdo → *Ocultar entradas/salidas*. Para todos los canales:
*Preferencias → Conversación*.

**¿Cómo silencio las notificaciones de un canal?**
Clic derecho sobre el canal → *Silenciar notificaciones*.

**¿Cómo creo un comando propio?**
`/alias saludo /me saluda a $1` y luego `/saludo pepe`. Para alias con bloques, condiciones y eventos como en
mIRC, abre el editor de scripts (Alt+R). Ver [docs/SCRIPTING.md](docs/SCRIPTING.md).

**¿Cómo ignoro a alguien?**
`/ignore nick` (o con máscara y tipos: `/ignore *!*@host.example msg ctcp`). Se lista con `/ignore` y se quita
con `/unignore`.

**¿Puedo usar xIRC desde una memoria USB?**
Sí: `xirc --portable carpeta` guarda configuración y registros en esa carpeta.

**¿Dónde está mi historial? ¿Cómo busco un mensaje antiguo?**
Todo se guarda en `history.sqlite3` (carpeta de datos). *Herramientas → Buscar en el historial* (Ctrl+Shift+F)
busca en todas las redes y exporta los resultados. Si además quieres archivos de texto, activa *Guardar
registros de texto* en Preferencias (*Ayuda → Abrir carpeta de registros*).

**¿Cómo envío un archivo?**
Clic derecho sobre el nick → *Enviar archivo (DCC)…*, suelta el archivo en la ventana privada o usa
`/dcc send nick ruta`. El progreso aparece en *Ventana → Transferencias DCC* (Ctrl+Shift+D).

**Las transferencias DCC no conectan.**
Si estás detrás de un router, activa *Preferencias → DCC → DCC pasivo*, o redirige un rango de puertos en el
router, ponlo en *Puerto mínimo/máximo* e indica tu IP pública. Al menos uno de los dos extremos debe poder
recibir conexiones.

**¿Puedo usar xIRC con Tor o un proxy?**
Sí: *Editar red → Conexión y proxy*, tipo SOCKS5, `127.0.0.1` puerto `9050` para Tor. El nombre del servidor
lo resuelve el proxy.

**¿Hay scripts como en mIRC o HexChat?**
Sí, de dos tipos: scripts estilo mIRC ([docs/SCRIPTING.md](docs/SCRIPTING.md)) y plugins en Python
([docs/PLUGINS.md](docs/PLUGINS.md)).

**Prefiero el aspecto clásico, una línea por mensaje con la hora y letra de terminal.**
*Preferencias → Apariencia*: *Estilo de los mensajes → Clásico* y marca *Fuente monoespaciada*.

**¿Cómo cambio el color o el tema?**
*Herramientas → Temas* (Ctrl+Shift+Y). Puedes crear el tuyo y exportarlo.

**¿Se cifran los mensajes de extremo a extremo?**
Si quieres, sí: con FiSH (`/setkey #canal clave` o `/keyx nick`), compatible con mIRC, HexChat, WeeChat, irssi
y el `*crypt` de xBNC. Lee antes qué protege y qué no en [docs/ENCRYPTION.md](docs/ENCRYPTION.md).

**¿Puedo proteger el historial guardado en mi equipo?**
Sí: activa el bloqueo con contraseña y *Cifrar el historial* en *Preferencias → Seguridad*.

**¿Cómo veo mensajes antiguos de un canal?**
Sube hasta arriba en la conversación: xIRC carga los mensajes anteriores del historial de tu equipo, de 200 en
200. Para buscar algo concreto usa Ctrl+Shift+F.

**¿Funciona con árabe, hebreo, chino o japonés?**
Sí. Los mensajes de derecha a izquierda conservan su dirección y la puntuación en su sitio, y el corrector no
marca como errores las escrituras sin diccionario.

**¿Cómo quito el subrayado rojo de una palabra?**
Clic derecho sobre ella → *Añadir al diccionario*. El corrector se desactiva o cambia de idioma en
*Preferencias → Ortografía*.

**¿Cómo informo de un fallo?**
Arranca con `xirc --debug`, reproduce el problema y adjunta el archivo `xirc.log` (las contraseñas ya
aparecen ocultas). Ubicación: `~/.local/state/xirc/log/` en Linux, o la carpeta de datos en modo portátil.
