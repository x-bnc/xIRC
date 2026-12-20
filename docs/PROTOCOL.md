# Soporte del protocolo

Base: RFC 1459, RFC 2812 y el documento «Modern IRC» (<https://modern.ircdocs.horse>), sobre el que se apoyan
las especificaciones IRCv3 (<https://ircv3.net/irc/>).

## Registro de la conexión

```
C: CAP LS 302
C: PASS <contraseña>            (solo si hay contraseña de servidor)
C: NICK <nick>
C: USER <ident> 0 * :<nombre real>
S: CAP * LS * :...              (puede llegar en varias líneas)
S: CAP * LS :...
C: CAP REQ :<capacidades deseadas ∩ ofrecidas>
S: CAP <nick> ACK :...
C: AUTHENTICATE PLAIN|EXTERNAL  (si se configuró SASL y el servidor lo ofrece)
S: AUTHENTICATE +
C: AUTHENTICATE <base64 en trozos de 400>  (o «+» en EXTERNAL)
S: 900 / 903                     (o 902/904/905/906 → error)
C: CAP END
S: 001 … 005 … 376/422
C: (NickServ IDENTIFY) → comandos «perform» → JOIN de canales → MONITOR +
```

- Si el servidor no entiende `CAP` (responde 421 o lo ignora), el registro sigue con normalidad al recibir 001.
- `CAP END` se envía cuando se han respondido todas las peticiones `REQ` y ha terminado SASL.
- Nick ocupado o no válido durante el registro (432/433/436/437): se prueban los nicks alternativos y después
  el nick con tres cifras.
- Si se anuncia `sts` en una conexión sin cifrar con `port=`, xIRC cierra y reconecta por TLS a ese puerto.
  En conexiones TLS guarda la política (`duration`) en `sts.json`.

## Capacidades IRCv3

| Capacidad | Uso en xIRC |
|---|---|
| `message-tags` | Se analizan todas las etiquetas; se envían etiquetas (`label`) cuando procede |
| `server-time` | Hora real del mensaje (importante para historial) |
| `account-tag`, `account-notify`, `extended-join` | Cuenta de cada usuario (descripción emergente de la lista) |
| `away-notify` | Usuarios ausentes en cursiva/atenuados |
| `chghost`, `setname` | Actualización de host y nombre real |
| `multi-prefix` | Todos los privilegios de cada usuario |
| `userhost-in-names` | Host de cada usuario desde NAMES (bans por host) |
| `batch` | Agrupa respuestas; necesario para historial y labeled-response |
| `labeled-response` | Las respuestas y errores de un comando se muestran en la ventana donde se escribió |
| `echo-message` | Tus mensajes se muestran como los confirma el servidor (sin eco local) |
| `invite-notify` | Avisos de invitaciones en el canal |
| `cap-notify` | Capacidades añadidas/retiradas en caliente (CAP NEW/DEL) |
| `sasl` | PLAIN y EXTERNAL, comprobando los mecanismos anunciados |
| `sts` | Ver arriba |
| `draft/chathistory`, `chathistory` | Al entrar: `AFTER` desde el último mensaje guardado o `LATEST` la primera vez; al conectar: `TARGETS` para abrir privados con mensajes nuevos; `/history n`. Los duplicados se eliminan por `msgid` |
| `draft/event-playback` | El historial incluye entradas, salidas, nicks, temas y modos |
| `draft/read-marker` | `MARKREAD` al leer una ventana y al recibirlo de otros dispositivos |
| `soju.im/bouncer-networks`, `-notify` | `BOUNCER LISTNETWORKS/BIND/ADDNETWORK`; redes del bouncer ([XBNC.md](XBNC.md)) |
| `+typing` (etiqueta de cliente) | «Está escribiendo» (`TAGMSG`, máx. uno cada 3 s; `done` al enviar o vaciar) |
| `+draft/reply`, `+draft/react` | Respuestas y reacciones a un `msgid` |
| `SOJU.IM/FILEHOST` (ISUPPORT) | Subida de archivos por HTTPS con tu cuenta |
| `MONITOR` (ISUPPORT) | Avisos de conexión/desconexión de nicks vigilados |
| `FAIL`/`WARN`/`NOTE` | Respuestas estándar mostradas como error/aviso |

Las etiquetas de cliente (`+typing`, `+draft/reply`, `+draft/react`) solo se envían si el servidor anuncia
`message-tags`. Si no lo hace, los botones de responder y reaccionar no aparecen.

## Certificados

Si un certificado no se puede verificar, xIRC detiene la conexión y muestra su huella SHA-256. Si el usuario
confía en ella, se guarda en `known_hosts.json` y las conexiones siguientes a ese servidor y puerto aceptan
**solo** un certificado con esa huella exacta (sin comprobar la cadena). Un cambio de certificado bloquea la
conexión con un aviso.

## ISUPPORT (005)

Se interpretan `PREFIX`, `CHANTYPES`, `CHANMODES`, `CASEMAPPING` (`rfc1459`, `strict-rfc1459`, `ascii`),
`NETWORK`, `MODES`, `NICKLEN`, `TARGMAX`, `STATUSMSG`, `MONITOR`, `CHATHISTORY`, incluidas las retiradas
(`-TOKEN`) y los valores escapados (`\x20`).

## Mensajes y CTCP

- Los mensajes largos se dividen para no superar 512 bytes contando el prefijo que el servidor añadirá
  (`:nick!user@host`), preferentemente por espacios y sin cortar caracteres UTF-8.
- CTCP soportado: `ACTION`, `VERSION`, `PING`, `TIME`, `CLIENTINFO`, `SOURCE`. Respuestas limitadas a 4 cada
  10 segundos. CTCP desconocidos se muestran pero no se responden.
- Formato mIRC: `\x02` negrita, `\x03` color (0–98, 99 = por defecto), `\x04` color hexadecimal, `\x0f`
  reinicio, `\x11` monoespaciado, `\x16` inverso, `\x1d` cursiva, `\x1e` tachado, `\x1f` subrayado.
- Codificación: UTF-8; las líneas inválidas se decodifican con la codificación alternativa de la red.
- Fin de línea: CRLF; un CR o un LF sueltos también terminan la línea (como hacen los servidores), de modo que un
  CR nunca puede quedar dentro de un mensaje.
- Texto bidireccional: cada mensaje que no es ASCII se aísla con FSI/PDI (Unicode) al mostrarlo, para que los
  mensajes en árabe o hebreo conserven su dirección; esos caracteres no se copian ni se envían.

## Cifrado FiSH

- Envío: `PRIVMSG destino :+OK *<base64(IV de 8 bytes + Blowfish-CBC)>` (CBC) o `+OK <base64 de FiSH>` (ECB),
  texto rellenado con ceros a bloques de 8 bytes; `/me` cifra el texto dentro de `\x01ACTION …\x01`. Los
  mensajes se dividen antes de cifrar para que quepan en 512 bytes.
- Recepción: `+OK ` y `mcps `, CBC si el texto empieza por `*`; también en `TOPIC` y en el numérico 332.
- DH1080: `NOTICE nick :DH1080_INIT <clave pública> CBC` → `NOTICE nick :DH1080_FINISH <clave pública> CBC`
  (se acepta también `DH1080_INIT_CBC`). Primo seguro de 1080 bits, generador 2; se valida que la clave
  pública del otro esté en el subgrupo. Clave = base64 de FiSH (sin relleno) del SHA-256 del secreto.
- Detalles de uso y límites: [ENCRYPTION.md](ENCRYPTION.md).

## Mantenimiento de la conexión

- Respuesta inmediata a `PING`.
- Si no llega nada durante `ping_interval` segundos, se envía un `PING`; si no hay respuesta en `ping_timeout`
  segundos, la conexión se da por perdida y se reconecta.
- Reconexión con espera `reconnect_delay × 2^n` (con variación aleatoria ±20 %) hasta `reconnect_max_delay`.
  Tras reconectar se vuelve a entrar en los canales abiertos (con su clave).
- `ERROR` con K/G/Z-line detiene la reconexión automática.

## Vigilancia de usuarios

Con `MONITOR` en ISUPPORT se usa `MONITOR +/-/L/C` y los numéricos 730–734. Sin `MONITOR`, xIRC envía
`ISON` con la lista de la red cada 60 segundos y avisa de los cambios (numérico 303).

## Proxies

- **SOCKS5** (RFC 1928, autenticación RFC 1929): se envía el nombre del servidor (ATYP 3) para que lo resuelva
  el proxy; no hay consultas DNS locales.
- **HTTP CONNECT** con `Proxy-Authorization: Basic` si hay usuario.
- Tras el túnel, TLS se negocia directamente con el servidor IRC y se verifica igual que sin proxy.

## DCC

| Mensaje CTCP | Uso |
|---|---|
| `DCC SEND <archivo> <ip> <puerto> <tamaño>` | Oferta activa: quien recibe se conecta |
| `DCC SEND <archivo> <ip> 0 <tamaño> <token>` | Oferta pasiva: quien recibe escucha y responde con su IP/puerto y el mismo token |
| `DCC RESUME <archivo> <puerto> <posición> [token]` / `DCC ACCEPT …` | Reanudación de una descarga parcial |
| `DCC CHAT chat <ip> <puerto> [token]` | Chat directo (activo o pasivo) |

- IPv4 se codifica como entero; IPv6 como texto. Los nombres de archivo con espacios van entre comillas.
- Durante la recepción se envían confirmaciones de 4 bytes (posición total recibida, módulo 2³²).
- Ofertas pendientes limitadas a 20; esperas de conexión de 180 s.

## Numéricos

Se tratan expresamente, entre otros: 001–005, 221, 301, 303, 305, 306, 311–319, 321–324, 329–333, 338, 341, 346,
348, 352, 353, 366, 367, 369, 372, 375, 376, 378, 379, 396, 406, 422, 432, 433, 436, 437, 471–477, 520, 671,
728, 730–734, 900–908. El resto se muestra en la ventana del servidor; los errores (4xx/5xx), en la ventana
activa (o en la de origen si hay `labeled-response`).
