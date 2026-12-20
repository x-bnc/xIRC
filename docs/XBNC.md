# xIRC con xBNC

[xBNC](https://xbnc.org) es un bouncer IRC: se queda conectado a tus redes día y noche, guarda el historial y
te deja leerlo desde cualquier dispositivo. xIRC es su cliente de escritorio.

## Conectar

La forma más rápida es el asistente (*xBNC → Configurar xBNC (asistente)…*, o al abrir xIRC por primera vez):

| Campo | Qué poner |
|---|---|
| Servidor xBNC | El dominio o la IP de tu servidor (`sudo xbncd info` lo muestra) |
| Puerto | `6697` (TLS). `8443` si elegiste un único puerto para el panel y el IRC |
| Usuario y contraseña | Los mismos del panel web |
| Dispositivo | Un nombre para este equipo (por defecto `xirc-<equipo>`). Cada dispositivo tiene su propio punto de lectura |
| Red | Vacío = todas tus redes. O el nombre corto de una red concreta |

También puedes crear la conexión en *Lista de redes → Añadir → Tipo de conexión: Cuenta de xBNC*.

xIRC se autentica con la contraseña de servidor en el formato de xBNC: `usuario@dispositivo[/red]:contraseña`.
La contraseña se guarda en el almacén seguro del sistema, nunca en archivos.

## Todas tus redes con una sola cuenta

Si dejas la red vacía y tu xBNC ofrece `soju.im/bouncer-networks`, xIRC:

1. abre una conexión de control y pide la lista de redes (`BOUNCER LISTNETWORKS`);
2. abre una conexión por red, enlazada con `BOUNCER BIND` antes de terminar el registro;
3. añade o quita redes en el panel izquierdo cuando cambian en xBNC (`soju.im/bouncer-networks-notify`).

*xBNC → Añadir una red…* crea la red en el bouncer (`BOUNCER ADDNETWORK`, o `*status addnetwork` si el servidor
no admite la extensión).

Si tu xBNC no acepta conexiones sin red, escribe el nombre de la red en «Red concreta» y crea una entrada por red.

## Historial sin duplicados

- Al entrar en un canal, xIRC pide con `CHATHISTORY AFTER` solo los mensajes posteriores al último que tiene
  guardado (o `LATEST` la primera vez).
- Al conectar pregunta con `CHATHISTORY TARGETS` qué privados tienen mensajes nuevos y los abre.
- Con `draft/event-playback` también recupera entradas, salidas, cambios de nick, temas y modos.
- Cada mensaje con `msgid` se guarda una sola vez en el historial local (SQLite), aunque xBNC lo vuelva a enviar.
- *xBNC → Recuperar historial de esta ventana…* pide más mensajes (o usa `/history 200`).

## Leído en un sitio, leído en todos

Con `draft/read-marker`, cuando lees una ventana xIRC envía `MARKREAD` con la hora del último mensaje. Si lo
lees en otro dispositivo (por ejemplo en Goguma o en el panel web), xBNC avisa a xIRC y el contador de no
leídos se pone a cero.

## Certificados autofirmados

Si instalaste xBNC con una IP, su certificado es autofirmado. xIRC no desactiva la verificación: te muestra la
**huella SHA-256** del certificado. Compárala con la del servidor (`sudo xbncd info` o el panel) y, si coincide,
pulsa *Confiar en este certificado*. Desde ese momento xIRC solo acepta exactamente ese certificado para ese
servidor y puerto, y se niega a conectar si cambia. Puedes olvidar la huella en *Editar red → Autenticación*.

## El menú xBNC

| Opción | Qué hace |
|---|---|
| Estado de la conexión | `/msg *status status` |
| Mis redes | `/msg *status networks` |
| Clientes conectados | `/msg *status clients` |
| Añadir una red… | Crea una red en tu xBNC |
| Recuperar historial de esta ventana… | `CHATHISTORY` o `*status playbuffer` |
| Abrir el panel web | Abre el panel en el navegador |
| Wiki de xBNC | <https://xbnc.org/wiki/> |

Las respuestas de `*status` aparecen en su propia ventana privada. También puedes escribir directamente
`/msg *status help`.

## Subida de archivos

Si el servidor anuncia un servicio de subida (`soju.im/FILEHOST`), aparece el botón 📎 junto al campo de
escritura: sube el archivo con tu cuenta y pega el enlace en el mensaje. Si tu servidor no lo anuncia, el
botón no aparece (puedes usar DCC).
