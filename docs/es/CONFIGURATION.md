# Configuración de xIRC

[English](../CONFIGURATION.md) · **Español**

Toda la configuración se edita desde la interfaz (*Preferencias*, *Lista de redes*, menús contextuales).
Se guarda en `config.json` con escritura atómica y permisos privados. Puedes editar el archivo a mano con xIRC
cerrado: los valores de tipo incorrecto se ignoran con un aviso en el registro y se usan los valores por defecto.

Dónde están los archivos:

| Sistema | Configuración | Historial, registros y otros datos |
|---|---|---|
| Linux | `~/.config/xirc/` | `~/.local/share/xirc/` |
| Windows | `%LOCALAPPDATA%\xirc\` | `%LOCALAPPDATA%\xirc\` |
| macOS | `~/Library/Application Support/xirc/` | `~/Library/Application Support/xirc/` |
| Portátil (`--portable dir` o `XIRC_HOME=dir`) | `dir/config/` | `dir/data/` |
| Edición portable de Windows (`portable.txt` junto a `xirc.exe`) | `xirc-data\config\` junto a `xirc.exe` | `xirc-data\data\` junto a `xirc.exe` |

Las contraseñas **no** están en este archivo (ver [SECURITY.md](../../SECURITY.es.md)).

## Estructura

```json
{
  "version": 1,
  "preferences": { ... },
  "networks": [ { ... } ],
  "aliases": { "j": "/join $*" },
  "identities": [ { "id": "...", "name": "Trabajo", "nick": "ana", ... } ],
  "first_run_done": true,
  "ignores": [ { "mask": "spam!*@*", "types": ["msg"], "network_id": "" } ],
  "window": { "geometry": "", "splitter": "" }
}
```

## Preferencias (`preferences`)

| Clave | Tipo / valores | Por defecto | Descripción |
|---|---|---|---|
| `theme` | `dark` (Carbón), `light`, `contrast`, `solarized`, `dracula`, `nord`, `gruvbox`, `midnight`, `paper`, `amber` o `custom:<nombre>` | `dark` | Tema de la interfaz |
| `accent_color` | `""` o color `#rrggbb` | `""` | Acento y enlaces (vacío = el verde del tema) |
| `language` | `en`, `es`, `fr`, `de`, `pt` (de Brasil), `it` o cualquier catálogo instalado | el idioma del sistema en el primer arranque (inglés si xIRC no lo tiene) | Idioma de la interfaz; requiere reiniciar |
| `ui_scale` | entero, porcentaje, 75–300 | 100 | Escala de toda la interfaz; requiere reiniciar |
| `compact_mode` | bool | false | Márgenes y botones más pequeños |
| `message_style` | `compact` \| `modern` \| `classic` | `compact` | Mensajes agrupados por persona con poco espacio entre ellos; agrupados con más espacio (y fotos de perfil si `show_avatars`); o una línea por mensaje con hora |
| `show_avatars` | bool | false | Fotos de perfil en el estilo moderno, solo en las redes que las comparten (IRCv3 metadata); quien no tiene ninguna muestra su inicial. Cada foto se descarga de su servidor, que ve tu dirección IP |
| `avatar_url` | texto | "" | Tu foto de perfil (una dirección https), publicada en esas redes |
| `collapse_joinpart` | bool | true | Agrupar entradas/salidas consecutivas en una línea |
| `motd_display` | `folded`, `full`, `hidden` | `folded` | Presentación del servidor y MOTD al conectar: una línea que se abre al pulsarla, entera o nada |
| `folded_networks` | lista | [] | Redes plegadas en el panel de redes (se guarda al plegar o desplegar una con su flecha, un doble clic, ←/→, su menú o *Ver → Plegar todas las redes*). Una red plegada muestra una sola insignia con los mensajes sin leer de sus ventanas, en rojo si alguno te menciona; ir a una de sus ventanas (Alt+A, una notificación) la despliega, y Ctrl+Re Pág/Av Pág y Alt+1…9 se saltan sus ventanas |
| `link_previews` | `off` \| `click` \| `auto` | `click` | Vistas previas de enlaces |
| `image_previews` | bool | true | Miniaturas de imágenes en las vistas previas |
| `preview_max_kb` | entero | 4096 | Tamaño máximo que se descarga para una vista previa |
| `send_typing` / `show_typing` | bool | true | Enviar / mostrar «está escribiendo» |
| `emoji_completion` | bool | true | Completar `:códigos:` de emoji con Tab |
| `screen_reader_announce` | bool | true | Anunciar menciones y privados al lector de pantalla |
| `kick_reasons` | lista de textos | en el idioma de la interfaz | Motivos del menú de expulsión |
| `confirm_mass_actions` | bool | true | Confirmar acciones sobre varios usuarios |
| `app_lock` | bool | false | Pedir contraseña al abrir xIRC (el hash scrypt se guarda en `app_lock_hash`/`app_lock_salt`) |
| `check_updates` | bool | true | Buscar actualizaciones al iniciar |
| `update_channel` | `stable` \| `beta` | `stable` | Canal de actualizaciones |
| `update_repo` | `propietario/repositorio` | `x-bnc/xIRC` | Repositorio de GitHub donde se publican las versiones |
| `crash_dialog` | bool | true | Mostrar el informe si xIRC falla |
| `preview_auto_known_only` | bool | true | Con vistas previas automáticas: solo de ti, nicks vigilados, privados abiertos, operadores y usuarios con voz |
| `upload_services` | lista | `[]` | Servicios de subida: `name`, `url` (https), `field`, `response` (`text`, `location`, `json:clave`), `header`; el token va al almacén seguro |
| `fish_auto_keyx` | bool | true | Responder a los intercambios de claves FiSH (DH1080) que inicien otros |
| `plugin_catalog_url` | URL | catálogo de x-bnc/xirc-plugins | Índice del catálogo de plugins |
| `plugin_auto_update` | bool | true | Actualizar al iniciar los plugins del catálogo cuando la versión nueva no pide permisos nuevos |
| `update_public_key` | base64 | `""` | Clave pública Ed25519 adicional para verificar actualizaciones |
| `font_family` | texto | `""` | Fuente del chat (vacío = la del sistema) |
| `chat_monospace` | bool | true | Sin `font_family`: la fuente monoespaciada del sistema, la misma de los MOTD y el arte ASCII, para todo el chat (desactivado: la fuente de la interfaz) |
| `font_size` | entero (pt) | 12 | Tamaño del chat: lo usan los mensajes, las líneas del servidor y el MOTD |
| `ui_font_size` | entero (pt) | 11 | Tamaño del resto de la interfaz |
| `show_timestamps` | bool | true | Mostrar hora en cada línea |
| `timestamp_format` | formato `strftime` | `%H:%M` | p. ej. `%H:%M:%S`, `[%d/%m %H:%M]` |
| `header_format` | texto con `{nick}` y `{time}` | `[ {nick} ] - {time}` | La línea sobre cada grupo de mensajes (estilos compacto y moderno); sin marcas de tiempo se quitan la hora y el separador anterior |
| `nick_format` | texto con `{nick}` | `<{nick}>` | El nick en el estilo clásico, p. ej. `{nick}:` |
| `colored_nicks` | bool | true | Color distinto por nick |
| `show_mode_prefix` | bool | true | Mostrar `@`, `+`… junto al nick en el chat |
| `prefix_colors` | objeto símbolo→color | `~` `#e5534b`, `&` `#e0823d`, `@` `#5cb82e`, `%` `#d4a72c`, `+` `#2fa38f` | Colores por privilegio (`~ & @ % +`) en chat y lista de usuarios |
| `render_irc_colors` | bool | true | Interpretar colores/formato IRC |
| `hide_joinpart` | bool | false | Ocultar entradas, salidas y desconexiones |
| `autoscroll` | bool | true | Bajar al final al llegar mensajes (si ya estabas abajo) |
| `max_scrollback` | entero | 5000 | Líneas guardadas en pantalla por ventana (mín. 200) |
| `highlight_words` | lista de textos | `[]` | Palabras que generan mención |
| `highlight_nick` | bool | true | Tu nick genera mención |
| `notify_highlight` | bool | true | Notificación en bandeja por mención |
| `notify_private` | bool | true | Notificación por mensaje privado |
| `notify_only_unfocused` | bool | true | Solo si xIRC no es la ventana activa |
| `sound_highlight` / `sound_private` | bool | false | Aviso sonoro del sistema |
| `tray_icon` | bool | true | Icono en la bandeja del sistema |
| `tray_icon_style` | `color` \| `light` \| `dark` | `color` | El icono de la bandeja en color, blanco (para barras oscuras) o negro (para barras claras; en macOS sigue a la barra de menús) |
| `minimize_to_tray` | bool | false | Cerrar la ventana la oculta en la bandeja |
| `logging_enabled` | bool | true | Guardar además registros de texto por canal (el historial SQLite siempre se guarda) |
| `log_directory` | ruta | `""` | Carpeta de los registros de texto (vacío = la carpeta de datos) |
| `load_scrollback_lines` | entero | 100 | Líneas del registro mostradas al abrir una ventana |
| `confirm_multiline_paste` | bool | true | Confirmar al pegar varias líneas |
| `open_query_on_message` | bool | true | Abrir ventana al recibir un privado |
| `focus_new_query` | bool | false | Cambiar a esa ventana |
| `tab_completion_suffix` | texto | `": "` | Se añade al completar un nick al principio de la línea |
| `quit_message` / `part_message` / `away_message` | texto | `""` (vacío: `xIRC <versión> - https://irc.xbnc.org`) / `""` / «Ausente» en el idioma de la interfaz | Mensajes por defecto |
| `ctcp_version_reply` | bool | true | Responder a CTCP VERSION |
| `ctcp_version_system` | bool | true | Incluir el sistema operativo en esa respuesta: `xIRC v<versión> · Ubuntu 24.04 (Linux 6.8, x86_64)` |
| `show_userlist` / `show_networks` / `show_topic` / `show_menubar` | bool | true | Paneles visibles |
| `shortcuts` | objeto acción→tecla | `{}` | Atajos personalizados (ver tabla de acciones) |
| `url_grabber` | bool | true | Capturar URL en la ventana *Capturador de URL* |
| `url_grabber_max` | entero | 500 | URL guardadas como máximo |
| `spell_check` | bool | true | Corrector ortográfico en el campo de escritura |
| `spell_languages` | lista de códigos | `["es","en"]` | `es en fr de pt it nl ru eu ar fa lv` |
| `plugins_autoload` | bool | true | Cargar al iniciar los plugins de la carpeta de plugins |
| `dcc_download_dir` | ruta | `""` | Carpeta de descargas DCC (vacío = Descargas del sistema) |
| `dcc_public_ip` | IP | `""` | IP que se anuncia en DCC (vacío = la de la conexión IRC) |
| `dcc_port_min` / `dcc_port_max` | entero | 0 / 0 | Rango de puertos para DCC (0 = cualquiera) |
| `dcc_passive` | bool | false | Ofrecer DCC pasivo/inverso (útil detrás de NAT) |
| `dcc_auto_accept` | bool | false | Aceptar archivos sin preguntar |
| `flood_burst` | entero | 5 | Líneas que se envían de golpe |
| `flood_rate` | decimal | 1.0 | Líneas por segundo después de la ráfaga |

### Acciones con atajo configurable

| Id | Acción | Por defecto |
|---|---|---|
| `home` | Inicio (página de inicio) | Alt+Inicio (Alt+Home) |
| `network_list` | Lista de redes | Ctrl+S |
| `join_channel` | Entrar en un canal | Ctrl+J |
| `channel_list` | Lista de canales | Ctrl+Shift+L |
| `preferences` | Preferencias | Ctrl+, |
| `next_buffer` / `prev_buffer` | Ventana siguiente / anterior | Ctrl+PgDown / Ctrl+PgUp |
| `next_unread` | Siguiente ventana con actividad | Alt+A |
| `close_buffer` | Cerrar ventana | Ctrl+W |
| `search` | Buscar en la conversación | Ctrl+F |
| `clear` | Limpiar ventana | Ctrl+L |
| `toggle_userlist` / `toggle_networks` / `toggle_topic` / `toggle_menubar` | Paneles | F7 / F9 / Ctrl+Shift+T / Ctrl+Shift+M |
| `fold_networks` / `unfold_networks` | Plegar / desplegar todas las redes del panel de redes (menú *Ver*) | ninguno |
| `focus_input` | Ir al campo de escritura | Ctrl+Shift+I |
| `dcc_window` | Transferencias DCC | Ctrl+Shift+D |
| `url_grabber` | Capturador de URL | Ctrl+Shift+U |
| `notify_list` | Usuarios vigilados | Ctrl+Shift+N |
| `plugins` | Plugins | Ctrl+Shift+X |
| `palette` | Paleta de comandos | Ctrl+P |
| `history_search` | Buscar en el historial | Ctrl+Shift+F |
| `script_editor` | Editor de scripts | Alt+R |
| `channel_ops` | Opciones del canal (operador) | Ctrl+Shift+O |
| `detach` | Separar la ventana actual | Ctrl+Shift+W |
| `themes` | Temas | Ctrl+Shift+Y |
| `lock` | Bloquear xIRC | Ctrl+Alt+L |
| `xbnc_accounts` | Mis xBNC | Ctrl+Shift+B |
| `quit` | Salir | Ctrl+Q |

## Redes (`networks[]`)

| Clave | Descripción |
|---|---|
| `id` | Identificador interno (no cambiar) |
| `name` | Nombre visible |
| `kind` | `irc` (conexión directa) o `xbnc` (una red a través de xBNC) |
| `servers` | Lista de `{ "host", "port", "tls" }`; se prueban en orden y se rota al reconectar |
| `nick`, `alt_nicks` | Nick y alternativos; si todos están ocupados se añaden cifras |
| `username`, `realname` | Ident y nombre real |
| `identity_id` | Identidad usada por la red (vacío = los datos propios de la red) |
| `auth_method` | `none`, `sasl_plain`, `sasl_external`, `nickserv`, `service` (bot de servicios como Q o AuthServ), `undernet_loc` (Login on Connect de Undernet). Ver [NETWORKS.md](NETWORKS.md) |
| `auth_username` | Cuenta para SASL, NickServ, el bot de servicios o LoC (vacío = el nick, en SASL y NickServ) |
| `auth_service` | Método `service`: a quién se envía el inicio de sesión, p. ej. `bot@services.example.org` |
| `auth_command` | Método `service`: el mensaje; se sustituyen `{account}` y `{password}`, p. ej. `AUTH {account} {password}` |
| `loc_flags` | Método `undernet_loc`: modos como `+x!` (`+x` oculta tu host, `!` = no conectar si X no está disponible) |
| `has_auth_password`, `has_server_password`, `has_proxy_password` | Indican si hay contraseña en el almacén seguro |
| `sasl_required` | Desconectar si SASL falla (y no reintentar) |
| `client_cert`, `client_key` | Certificado de cliente PEM (para SASL EXTERNAL / CertFP) |
| `ca_file` | CA adicional de confianza (PEM) |
| `user_modes` | Modos que se ponen al conectar, p. ej. `+x` o `+iw` |
| `wait_for_login` | Retener las entradas automáticas hasta que se confirme el inicio de sesión (o el host oculto) |
| `login_wait_timeout` | Segundos de espera antes de entrar igualmente (0–120, por defecto 15) |
| `local_address` | IP local desde la que conectar (vacío = automática; solo sin proxy) |
| `autoconnect` | Conectar al iniciar |
| `autojoin` | Canales: `"#canal"` o `"#canal clave"` |
| `perform` | Comandos al conectar, antes de entrar en canales |
| `monitor` | Nicks vigilados (MONITOR, o ISON si el servidor no lo admite) |
| `ip_preference` | `any`, `ipv4`, `ipv6` |
| `connect_timeout`, `ping_interval`, `ping_timeout` | Segundos |
| `reconnect`, `reconnect_delay`, `reconnect_max_delay`, `reconnect_max_attempts` | Reconexión (0 intentos = ilimitados) |
| `fallback_encoding` | Codificación para líneas que no son UTF-8 (por defecto `cp1252`) |
| `request_history` | Pedir `CHATHISTORY` al entrar en canales si el servidor lo admite |
| `proxy_type` | `none`, `socks5`, `http` |
| `proxy_host`, `proxy_port`, `proxy_username` | Proxy (la contraseña va al almacén seguro) |
| `channel_prefs` | Por canal (clave en minúsculas IRC): `mute`, `hide_joinpart` (`null` = global), `favorite`, `flood_protect`, `flood_lines`, `flood_seconds`, `flood_action` (`kick`, `ban`, `kickban`) |
| `fish_targets` | Canales y nicks con clave FiSH (las claves están en el almacén seguro, no aquí) |
| `bnc_user` | Tipo `xbnc`: el usuario de xBNC |
| `bnc_network` | Tipo `xbnc`: el nombre corto de la red en el panel de xBNC (una entrada por red) |
| `bnc_device` | Tipo `xbnc`: el nombre del dispositivo (vacío = `xirc-<equipo>`) |
| `bnc_all_networks` | Tipo `xbnc`, avanzado: sin red, todas en una sola conexión (`soju.im/bouncer-networks`) |
| `bnc_panel_url` | Tipo `xbnc`: dirección del panel web |
| `bnc_parent`, `bnc_netid` | Entradas creadas automáticamente por el modo de todas las redes (no editar) |

La contraseña de servidor de una entrada `xbnc` se forma como `bnc_user/bnc_network@bnc_device:contraseña`, el
formato del panel de xBNC (ver [XBNC.md](XBNC.md)).

## Identidades (`identities[]`)

`id`, `name`, `nick`, `alt_nicks`, `username`, `realname`. Se gestionan en
*Preferencias → Identidades* y se asignan en *Editar red*.

## Otros archivos

| Archivo | Contenido |
|---|---|
| `config/scripts/*.xrc` | Scripts y alias ([SCRIPTING.md](SCRIPTING.md)) |
| `config/scripts/variables.json` | Variables `%globales` de los scripts |
| `config/themes/*.json` | Temas personalizados |
| `config/plugins/` | Plugins ([PLUGINS.md](PLUGINS.md)) |
| `data/history.sqlite3` | Historial y búsqueda |
| `data/known_hosts.json` | Huellas de certificados en los que confías |
| `data/sts.json` | Políticas STS recordadas |
| `xirc.log` (en la carpeta de registros) | Registro de la aplicación, sin contraseñas |

## Variables de entorno y opciones de línea de comandos

| Opción | Efecto |
|---|---|
| `XIRC_HOME=dir` o `--portable dir` | Configuración en `dir/config`, datos y registros en `dir/data` |
| `portable.txt` junto al ejecutable | La edición portable de Windows: todo en la carpeta `xirc-data` junto a él (manda un `XIRC_HOME` o `--portable` indicado) |
| `--debug` | Registro detallado en `xirc.log` |
| `--no-keyring` | No usar el almacén del sistema (contraseñas solo en memoria) |
| `--no-autoconnect`, `--minimized` | Arranque sin conexiones / en la bandeja |
| `--self-test` | Comprueba la instalación sin abrir ninguna ventana (código de salida 0 si todo funciona) |
| `--tui` | Interfaz de texto en la terminal |
| `QT_QPA_PLATFORM` | Plataforma Qt (`xcb`, `wayland`, `offscreen`…) |

## Importar y exportar

*xIRC → Exportar configuración…* genera un JSON con redes, preferencias, alias e ignorados (sin contraseñas ni
geometría de ventana). *Importar…* lo fusiona: las redes con el mismo `id` se sustituyen, las demás se añaden.
Las redes importadas no llevan contraseñas.
