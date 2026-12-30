# Referencia de comandos de xIRC

[English](../COMMANDS.md) · **Español**

Generado automáticamente con `python scripts/gen_command_docs.py` a partir del código.

Escribe los comandos en el campo de escritura. Un texto que no empieza por `/` se envía como mensaje a la ventana actual. Para enviar un mensaje que empiece por `/`, escribe `//texto`.

Los comandos que xIRC no conoce se envían tal cual al servidor (por ejemplo `/stats u`).

| Comando | Uso | Descripción | Requiere conexión |
|---|---|---|---|
| `/alias` | `/alias [nombre [expansión]]` | Crea o lista alias ($1 $2 $1- $* $nick $chan) | no |
| `/ame` | `/ame acción` | Envía una acción a todos los canales de la red | sí |
| `/amsg` | `/amsg texto` | Envía un mensaje a todos los canales de la red | sí |
| `/away` | `/away [motivo]` | Te marca como ausente | sí |
| `/back` | `/back` | Quita el estado de ausente | sí |
| `/ban` | `/ban [#canal] nick\|máscara` | Banea a un usuario (por host si se conoce) | sí |
| `/banlist` | `/banlist [#canal]` | Muestra la lista de bans del canal | sí |
| `/clear` | `/clear` | Limpia la ventana actual | no |
| `/close` | `/close` | Cierra la ventana actual | no |
| `/cs` | `/cs texto` | Habla con ChanServ | sí |
| `/ctcp` | `/ctcp nick COMANDO [args]` | Envía una petición CTCP | sí |
| `/cycle` | `/cycle [#canal]` | Sale y vuelve a entrar en el canal | sí |
| `/dcc` | `/dcc send nick archivo \| chat nick \| get nick \| reject nick \| close n \| list` | Transferencias de archivos y chat directo (DCC) | no |
| `/dehop` | `/dehop nick [nick…]` | Quita half-op (-h) | sí |
| `/delkey` | `/delkey [#canal\|nick]` | Desactiva el cifrado FiSH y borra la clave | no |
| `/deop` | `/deop nick [nick…]` | Quita operador (-o) | sí |
| `/devoice` | `/devoice nick [nick…]` | Quita voz (-v) | sí |
| `/disconnect` | `/disconnect` | Se desconecta de la red actual | no |
| `/echo` | `/echo texto` | Muestra texto localmente (útil en alias) | no |
| `/help` | `/help [comando]` | Muestra la ayuda de los comandos | no |
| `/history` | `/history [n]` | Pide al servidor el historial reciente (draft/chathistory) | sí |
| `/hop` | `/hop nick [nick…]` | Da half-op (+h) | sí |
| `/hs` | `/hs texto` | Habla con HostServ | sí |
| `/ignore` | `/ignore [máscara [tipos]]` | Ignora a un usuario (tipos: all msg notice ctcp invite joinpart) | no |
| `/invite` | `/invite nick [#canal]` | Invita a un usuario a un canal | sí |
| `/join` | `/join #canal[,#otro] [clave[,clave]]` | Entra en uno o varios canales | sí |
| `/key` | `/key [#canal\|nick]` | Muestra si una conversación está cifrada con FiSH (y la huella de la clave) | no |
| `/keyx` | `/keyx [nick] [ecb]` | Intercambia una clave FiSH con un nick (DH1080); CBC por defecto | sí |
| `/kick` | `/kick [#canal] nick [motivo]` | Expulsa a un usuario del canal | sí |
| `/kickban` | `/kickban [#canal] nick [motivo]` | Banea y expulsa a un usuario | sí |
| `/lagcheck` | `/lagcheck` | Mide la latencia con el servidor | sí |
| `/list` | `/list [filtro]` | Abre la lista de canales del servidor | sí |
| `/load` | `/load nombre\|ruta.py` | Carga un plugin de Python | no |
| `/me` | `/me acción` | Envía una acción (CTCP ACTION) | no |
| `/mode` | `/mode [destino] modos [args]` | Consulta o cambia modos | sí |
| `/monitor` | `/monitor +nick \| -nick \| list \| clear` | Vigila la conexión de usuarios (MONITOR) | sí |
| `/ms` | `/ms texto` | Habla con MemoServ | sí |
| `/msg` | `/msg destino[,destino2] texto` | Envía un mensaje a uno o varios destinatarios | sí |
| `/names` | `/names [#canal]` | Lista los usuarios de un canal | sí |
| `/nick` | `/nick nuevo_nick` | Cambia tu nick | sí |
| `/notice` | `/notice destino texto` | Envía un NOTICE | sí |
| `/ns` | `/ns texto` | Habla con NickServ | sí |
| `/op` | `/op nick [nick…]` | Da operador (+o) | sí |
| `/part` | `/part [#canal] [motivo]` | Sale de un canal | sí |
| `/ping` | `/ping nick` | Mide la latencia con un usuario (CTCP PING) | sí |
| `/plugins` | `/plugins` | Lista los plugins cargados y disponibles | no |
| `/query` | `/query nick [texto]` | Abre una conversación privada | sí |
| `/quit` | `/quit [mensaje]` | Se desconecta de la red | no |
| `/raw` | `/raw LÍNEA` | Envía una línea tal cual al servidor | sí |
| `/reconnect` | `/reconnect` | Reconecta la red actual | no |
| `/reload` | `/reload nombre` | Vuelve a cargar un plugin | no |
| `/script` | `/script reload \| list \| vars` | Gestiona los scripts estilo mIRC (Alt+R abre el editor) | no |
| `/server` | `/server [-m] [servidor [+]puerto [contraseña]]` | Sin argumentos reconecta la red actual. Con servidor, conecta como en mIRC: + delante del puerto activa TLS, y una contraseña usuario/red@dispositivo:clave entra en esa red de xBNC | no |
| `/setkey` | `/setkey [#canal\|nick] [cbc:\|ecb:]clave` | Activa el cifrado FiSH con una clave compartida (CBC si no indicas el modo) | no |
| `/topic` | `/topic [#canal] [nuevo tema]` | Muestra o cambia el tema del canal | sí |
| `/umode` | `/umode modos` | Cambia tus modos de usuario | sí |
| `/unalias` | `/unalias nombre` | Elimina un alias | no |
| `/unban` | `/unban [#canal] máscara` | Quita un ban | sí |
| `/unignore` | `/unignore máscara` | Deja de ignorar | no |
| `/unload` | `/unload nombre` | Descarga un plugin | no |
| `/version` | `/version nick` | Pregunta qué cliente usa un usuario (CTCP VERSION) | sí |
| `/voice` | `/voice nick [nick…]` | Da voz (+v) | sí |
| `/who` | `/who máscara\|#canal` | Consulta WHO | sí |
| `/whois` | `/whois nick` | Información sobre un usuario | sí |
| `/whowas` | `/whowas nick` | Información sobre un usuario ya desconectado | sí |

## Nombres alternativos integrados

| Alternativo | Equivale a |
|---|---|
| `/connect` | `/server` |
| `/exit` | `/quit` |
| `/j` | `/join` |
| `/kb` | `/kickban` |
| `/leave` | `/part` |
| `/msgs` | `/msg` |
| `/quote` | `/raw` |
| `/w` | `/whois` |

## Alias de usuario predefinidos

Se pueden cambiar en *Preferencias → Alias* o con `/alias` y `/unalias`.

| Alias | Expansión |
|---|---|
| `/j` | `/join $*` |
| `/q` | `/query $*` |
| `/slap` | `/me slaps $1 around a bit with a large trout` |
| `/wi` | `/whois $1` |

### Variables en alias

| Variable | Significado |
|---|---|
| `$1` … `$9` | Argumento n-ésimo |
| `$2-` | Del argumento 2 al final |
| `$*` | Todos los argumentos |
| `$nick` | Tu nick actual |
| `$chan` | Canal/privado actual |

Un alias puede ejecutar varios comandos separándolos con un salto de línea (en Preferencias se escribe como `\n`). La anidación de alias está limitada a 5 niveles.

## Conectar con `/server`, como en mIRC

| Línea | Qué hace |
|---|---|
| `/server` | Reconecta la red actual |
| `/server irc.example.org +6697` | Conecta con TLS (el `+` delante del puerto) a una red guardada con ese servidor, o crea una con tu nick |
| `/server irc.example.org 6667` | Conecta sin cifrar (sin `+`) |
| `/server bnc.example.com +6697 alice/ExampleNet@xirc:CONTRASEÑA` | Entra en la red *ExampleNet* de la cuenta de xBNC *alice* como el dispositivo *xirc* — la línea que te da el panel de xBNC |
| `/server servidor +6697 contraseña` | Cualquier otra contraseña de servidor (PASS) |

La contraseña se guarda en el almacén seguro del sistema, nunca en el archivo de configuración.

## Tipos de ignorado (`/ignore máscara tipos`)

`all`, `msg`, `notice`, `ctcp`, `invite`, `joinpart`. La máscara admite `*` y `?` (`nick!usuario@host`). Si indicas solo un nick conocido, xIRC ignora su host (`*!*@host`).

## Atajos de teclado en el campo de escritura

| Tecla | Acción |
|---|---|
| Tab | Completar nick, canal o comando (repite para alternar) |
| ↑ / ↓ | Historial de lo escrito |
| Ctrl+B / Ctrl+I / Ctrl+U | Negrita / cursiva / subrayado |
| Ctrl+K | Código de color IRC (añade el número, p. ej. `04`) |
| Ctrl+O | Quitar formato |
| Alt+1 … Alt+9 | Ir a la ventana n |
