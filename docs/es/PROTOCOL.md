# Soporte del protocolo

[English](../PROTOCOL.md) · **Español**

Base: RFC 1459, RFC 2812 y el documento «Modern IRC» (<https://modern.ircdocs.horse>), sobre el que se apoyan
las especificaciones IRCv3 (<https://ircv3.net/irc/>).

## Registro de la conexión

```
C: CAP LS 302
C: PASS <contraseña>            (solo si hay: contraseña de servidor, inicio de sesión de xBNC o LoC de Undernet)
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
C: CAP END                       (no se envía a un servidor que nunca respondió a CAP LS: ircu, p. ej. ExampleNet)
S: 001 … 005 … 376/422
C: METADATA * SUB avatar         (con draft/metadata-2: fotos de perfil; y SET avatar con la tuya)
C: MODE <nick> <modos de usuario>  (si se configuraron, p. ej. +x)
C: NickServ IDENTIFY / inicio de sesión con el bot de servicios (si se configuró)
C: comandos «perform»
   … espera al inicio de sesión (900 o la respuesta del bot) y/o al host oculto (396), como mucho login_wait_timeout s
C: JOIN de los canales → MONITOR +
```

Al host oculto solo se espera si hay un inicio de sesión configurado: en Undernet, QuakeNet y GameSurge, `+x`
oculta la dirección solo de quien ha iniciado sesión, así que sin ella no hay nada que esperar. Un servidor sin
IRCv3 registra al cliente sin responder a `CAP LS`; xIRC no envía entonces `CAP END` (solo recibiría
`421 CAP Unknown command`) y lo indica en la presentación del servidor. Todo lo que envía el servidor hasta un
momento después de entrar en los canales (los numéricos, el MOTD y sus avisos, como los de Undernet) es un
bloque que el chat pliega en una sola línea.

- Si el servidor no entiende `CAP` (responde 421 o lo ignora), el registro sigue con normalidad al recibir 001.
- `CAP END` se envía cuando se han respondido todas las peticiones `REQ` y ha terminado SASL.
- Nick ocupado o no válido durante el registro (432/433/436/437): se prueban los nicks alternativos y después
  el nick con tres cifras.
- Si se anuncia `sts` en una conexión sin cifrar con `port=`, xIRC cierra y reconecta por TLS a ese puerto.
  En conexiones TLS guarda la política (`duration`) en `sts.json`.

### Qué va en `PASS`

| Entrada | `PASS` |
|---|---|
| Red normal con contraseña de servidor | La contraseña tal cual |
| Red de xBNC | `usuario/red@dispositivo:contraseña` — el formato del panel de xBNC ([XBNC.md](XBNC.md)) |
| xBNC, todas las redes (avanzado) | `usuario@dispositivo:contraseña`; las conexiones de cada red añaden `BOUNCER BIND <id>` antes de `CAP END` |
| Login on Connect de Undernet | `<modos> <cuenta> <contraseña>`, p. ej. `+x! cuenta contraseña` ([NETWORKS.md](NETWORKS.md)) |

Una contraseña con espacios (LoC) o que empieza por `:` se envía como último parámetro (`PASS :…`), así llega
entera. La línea nunca se escribe en los registros.

### Cuando se rechaza el registro

- Numérico 464 (contraseña incorrecta) o 465 (ban) antes del 001, y `ERROR` con K/G/Z-line o «banned»: se
  detiene la reconexión automática.
- Con una entrada de xBNC, cualquier `ERROR` antes del 001 detiene también la reconexión: en ese momento xBNC
  solo cierra la conexión por problemas del inicio de sesión (contraseña errónea, red desconocida, cuenta
  bloqueada…) y bloquea las direcciones tras fallos repetidos. Su explicación aparece en la ventana del servidor.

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
| `draft/metadata-2` | Fotos de perfil: la clave `avatar` del registro de IRCv3 (`METADATA`, 760/761/766/774). Solo se muestran con *Mostrar fotos de perfil* activado, solo fotos https (hasta 512 KB y 2048 px), y la columna aparece solo en las redes que las comparten; la tuya se publica con `METADATA * SET avatar` |
| `soju.im/bouncer-networks`, `-notify` | `BOUNCER LISTNETWORKS/BIND/ADDNETWORK`; se piden **solo** en una entrada de xBNC con el modo de todas las redes y en sus conexiones por red ([XBNC.md](XBNC.md)) |
| `+typing` (etiqueta de cliente) | «Está escribiendo» (`TAGMSG`, máx. uno cada 3 s; `done` al enviar o vaciar) |
| `+draft/reply`, `+draft/react` | Respuestas y reacciones a un `msgid` |
| `SOJU.IM/FILEHOST` (ISUPPORT) | Subida de archivos por HTTPS con tu cuenta |
| `MONITOR` (ISUPPORT) | Avisos de conexión/desconexión de nicks vigilados |
| `FAIL`/`WARN`/`NOTE` | Respuestas estándar mostradas como error/aviso |

Las etiquetas de cliente (`+typing`, `+draft/reply`, `+draft/react`) solo se envían si el servidor anuncia
`message-tags`. Si no lo hace, los botones de responder y reaccionar no aparecen.

## Certificados

El certificado se verifica siempre (cadena y nombre del servidor, TLS 1.2 o superior). Si no se puede verificar, xIRC detiene la conexión y muestra su huella SHA-256. Si el usuario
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
- Formato de texto de IRC: `\x02` negrita, `\x03` color (0–98, 99 = por defecto), `\x04` color hexadecimal, `\x0f`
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
- Si una entrada tiene varios servidores, se prueban en orden y se rota en cada reconexión.

## Vigilancia de usuarios

Con `MONITOR` en ISUPPORT se usa `MONITOR +/-/L/C` y los numéricos 730–734. Sin `MONITOR`, xIRC envía
`ISON` con la lista de la red cada 60 segundos y avisa de los cambios (numérico 303).

## Proxies y dirección local

- **SOCKS5** (RFC 1928, autenticación RFC 1929): se envía el nombre del servidor (ATYP 3) para que lo resuelva
  el proxy; no hay consultas DNS locales.
- **HTTP CONNECT** con `Proxy-Authorization: Basic` si hay usuario.
- Tras el túnel, TLS se negocia directamente con el servidor IRC y se verifica igual que sin proxy.
- Sin proxy se puede fijar una **dirección local**; la familia IP de la conexión la sigue.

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

Se cubren los 130 numéricos del documento Modern IRC, y `tests/test_numerics.py` pasa cada uno por la sesión
con los parámetros que da el documento: ninguno puede fallar, ninguno puede perderse sin dejar rastro y los
errores se muestran como errores.

- **Presentación del servidor** (002–004, LUSERS 250–255/265/266, MOTD 372/375/376/422): un bloque que el chat
  pliega en una sola línea (*Preferencias → Presentación del servidor*: plegada, completa u oculta). El 001 sigue
  a la vista. Las líneas del MOTD, la ayuda del servidor (704–706) y las que parecen arte ASCII se dibujan con
  letra de ancho fijo y conservando todos los espacios.
- **Respuestas con texto propio**: 010 (el servidor propone otro), 263 (inténtalo más tarde), 329 (fecha de
  creación del canal), 336 (invitación pendiente), 391 (hora del servidor), 696 (parámetro de modo no válido),
  900/901 (sesión de la cuenta iniciada y cerrada), 903/907 (SASL hecho o ya hecho), 908 (mecanismos SASL).
- **Errores** (4xx, 5xx, 691, 696, 723; también 902/904–906 fuera de SASL): van a la ventana del canal o del
  privado del que hablan si está abierta (por ejemplo, el 482 en `#canal`); si no, a la ventana donde se escribió
  la orden (con `labeled-response`, a esa exactamente). El 422 (sin MOTD) no es un error.
- El resto (STATS, ADMIN, INFO, LINKS, VERSION, TIME…) se muestra en la ventana del servidor, o en la del canal
  si nombra uno en el que estás.

## CTCP VERSION

Nada de la respuesta está escrito a mano: la versión de xIRC sale del paquete y el sistema se lee al construir
la respuesta (en Linux, la distribución de `/etc/os-release` y el núcleo del propio sistema; en Windows, su
versión y compilación, para que Windows 11 no salga como 10; en macOS, su versión; y la arquitectura). No dice
nada que te identifique (ni nombre del equipo ni de usuario).

- **Directo a un servidor**: `xIRC v<versión> · <sistema> - https://irc.xbnc.org`, por ejemplo
  `xIRC v<versión> · Ubuntu 24.04 (Linux 6.8, x86_64) - https://irc.xbnc.org` o
  `xIRC v<versión> · Windows 11 (build 26100, x86_64) - https://irc.xbnc.org`.
- **A través de xBNC**: la versión y la dirección de xBNC en lugar de las de xIRC:
  `xIRC v<versión> · Ubuntu 24.04 (Linux 6.8, x86_64) via xBNC 1.1.12 - https://xbnc.org`. xIRC sabe que está detrás
  de xBNC por la entrada (una entrada de xBNC) o por los propios mensajes de xBNC (`*status!xbnc@…`), así que
  también reconoce una entrada creada a mano; la versión y la dirección de xBNC son las que el propio xBNC
  anuncia cuando xIRC se conecta (`xBNC v1.1.12 - https://xbnc.org`), así que en xIRC no hay nada de xBNC escrito.
- **xBNC 1.1.12** responde él mismo a VERSION mientras su módulo *Respuestas CTCP* está activado (lo está por
  defecto), y xIRC no llega a ver la petición. Para tener la respuesta de arriba, desactiva ese módulo para la red
  en el panel de xBNC (xBNC deja entonces de responder a PING y TIME cuando no hay clientes conectados, y de frenar
  las inundaciones de CTCP).

*Preferencias → Avanzado* quita la parte del sistema (`ctcp_version_system`) o la respuesta entera
(`ctcp_version_reply`).
