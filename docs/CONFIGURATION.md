# Configuración de xIRC

Toda la configuración se edita desde la interfaz (*Preferencias*, *Lista de redes*, menús contextuales).
Se guarda en `config.json` (ver ubicaciones en el [README](../README.md#configuración)) con escritura atómica y
permisos privados. Puedes editar el archivo a mano con xIRC cerrado: los valores de tipo incorrecto se ignoran
con un aviso en el registro y se usan los valores por defecto.

Las contraseñas **no** están en este archivo (ver [SECURITY.md](../SECURITY.md)).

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
| `theme` | `dark` (Carbón), `light`, `contrast`, `solarized`, `dracula`, `nord`, `gruvbox` o `custom:<nombre>` | `dark` | Tema de la interfaz |
| `accent_color` | `""` o color `#rrggbb` | `""` | Acento y enlaces (vacío = el verde del tema) |
| `language` | `""`, `es`, `en` | `""` | Idioma de la interfaz (vacío = el del sistema); requiere reiniciar |
| `ui_scale` | decimal 0.75–2.0 | 1.0 | Escala de toda la interfaz; requiere reiniciar |
| `compact_mode` | bool | false | Márgenes y botones más pequeños |
| `message_style` | `modern` \| `classic` | `modern` | Mensajes agrupados con avatar, o una línea por mensaje con hora |
| `show_avatars` | bool | true | Avatares (iniciales) en el estilo moderno |
| `collapse_joinpart` | bool | true | Agrupar entradas/salidas consecutivas en una línea |
| `link_previews` | `off` \| `click` \| `auto` | `click` | Vistas previas de enlaces |
| `image_previews` | bool | true | Miniaturas de imágenes en las vistas previas |
| `preview_max_kb` | entero | 2048 | Tamaño máximo que se descarga para una vista previa |
| `send_typing` / `show_typing` | bool | true | Enviar / mostrar «está escribiendo» |
| `emoji_completion` | bool | true | Completar `:códigos:` de emoji con Tab |
| `screen_reader_announce` | bool | true | Anunciar menciones y privados al lector de pantalla |
| `kick_reasons` | lista de textos | | Motivos del menú de expulsión |
| `confirm_mass_actions` | bool | true | Confirmar acciones sobre varios usuarios |
| `app_lock` | bool | false | Pedir contraseña al abrir xIRC (el hash scrypt se guarda en `app_lock_hash`/`app_lock_salt`) |
| `check_updates` | bool | true | Buscar actualizaciones al iniciar |
| `update_channel` | `stable` \| `beta` | `stable` | Canal de actualizaciones |
| `update_repo` | `propietario/repositorio` | `x-bnc/xirc` | Repositorio de GitHub donde se publican las versiones |
| `crash_dialog` | bool | true | Mostrar el informe si xIRC falla |
| `chat_monospace` | bool | false | Fuente monoespaciada del sistema en el chat |
| `preview_auto_known_only` | bool | true | Con vistas previas automáticas: solo de ti, nicks vigilados, privados abiertos, operadores y usuarios con voz |
| `upload_services` | lista | `[]` | Servicios de subida: `name`, `url` (https), `field`, `response` (`text`, `location`, `json:clave`), `header`; el token va al almacén seguro |
| `fish_auto_keyx` | bool | true | Responder a los intercambios de claves FiSH (DH1080) que inicien otros |
| `plugin_catalog_url` | URL | catálogo de x-bnc/xirc-plugins | Índice del catálogo de plugins |
| `update_public_key` | base64 | `""` | Clave pública Ed25519 adicional para verificar actualizaciones |
| `font_family` | texto | `""` | Fuente del chat (vacío = la del sistema) |
| `chat_monospace` | bool | false | Sin `font_family`: usar la fuente monoespaciada del sistema (estilo terminal) |
| `font_size` | entero (pt) | 11 | Tamaño del chat |
| `ui_font_size` | entero (pt) | 10 | Tamaño del resto de la interfaz |
| `show_timestamps` | bool | true | Mostrar hora en cada línea |
| `timestamp_format` | formato `strftime` | `%H:%M` | p. ej. `%H:%M:%S`, `[%d/%m %H:%M]` |
| `nick_format` | texto con `{nick}` | `<{nick}>` | p. ej. `{nick}:` |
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
| `minimize_to_tray` | bool | false | Cerrar la ventana la oculta en la bandeja |
| `logging_enabled` | bool | true | Guardar además registros de texto por canal (el historial SQLite siempre se guarda) |
| `load_scrollback_lines` | entero | 100 | Líneas del registro mostradas al abrir una ventana |
| `confirm_multiline_paste` | bool | true | Confirmar al pegar varias líneas |
| `open_query_on_message` | bool | true | Abrir ventana al recibir un privado |
| `focus_new_query` | bool | false | Cambiar a esa ventana |
| `tab_completion_suffix` | texto | `": "` | Se añade al completar un nick al principio de la línea |
| `quit_message` / `part_message` / `away_message` | texto | | Mensajes por defecto |
| `ctcp_version_reply` | bool | true | Responder a CTCP VERSION |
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
| `network_list` | Lista de redes | Ctrl+S |
| `channel_list` | Lista de canales | Ctrl+Shift+L |
| `preferences` | Preferencias | Ctrl+, |
| `next_buffer` / `prev_buffer` | Ventana siguiente / anterior | Ctrl+PgDown / Ctrl+PgUp |
| `next_unread` | Siguiente ventana con actividad | Alt+A |
| `close_buffer` | Cerrar ventana | Ctrl+W |
| `search` | Buscar | Ctrl+F |
| `clear` | Limpiar ventana | Ctrl+L |
| `toggle_userlist` / `toggle_networks` / `toggle_topic` / `toggle_menubar` | Paneles | F7 / F9 / Ctrl+Shift+T / Ctrl+Shift+M |
| `focus_input` | Ir al campo de escritura | Ctrl+Shift+I |
| `dcc_window` | Transferencias DCC | Ctrl+Shift+D |
| `url_grabber` | Capturador de URL | Ctrl+Shift+U |
| `notify_list` | Usuarios vigilados | Ctrl+Shift+N |
| `plugins` | Plugins | Ctrl+Shift+X |
| `palette` | Paleta de comandos | Ctrl+P |
| `history_search` | Buscar en el historial | Ctrl+Shift+F |
| `script_editor` | Editor de scripts | Alt+R |
| `channel_ops` | Panel del canal (operador) | Ctrl+Shift+O |
| `detach` | Separar la ventana actual | Ctrl+Shift+W |
| `themes` | Temas | Ctrl+Shift+Y |
| `lock` | Bloquear xIRC | Ctrl+Alt+L |
| `quit` | Salir | Ctrl+Q |

## Redes (`networks[]`)

| Clave | Descripción |
|---|---|
| `id` | Identificador interno (no cambiar) |
| `name` | Nombre visible |
| `servers` | Lista de `{ "host", "port", "tls" }`; se prueban en orden y se rota al reconectar |
| `nick`, `alt_nicks` | Nick y alternativos; si todos están ocupados se añaden cifras |
| `username`, `realname` | Ident y nombre real |
| `auth_method` | `none`, `sasl_plain`, `sasl_external`, `nickserv` |
| `auth_username` | Cuenta para SASL/NickServ (vacío = nick) |
| `has_auth_password`, `has_server_password` | Indican si hay contraseña en el almacén seguro |
| `client_cert`, `client_key` | Certificado de cliente PEM (para SASL EXTERNAL / CertFP) |
| `ca_file` | CA adicional de confianza (PEM) |
| `autoconnect` | Conectar al iniciar |
| `autojoin` | Canales: `"#canal"` o `"#canal clave"` |
| `perform` | Comandos al conectar, antes de entrar en canales |
| `monitor` | Nicks vigilados (MONITOR, o ISON si el servidor no lo admite) |
| `ip_preference` | `any`, `ipv4`, `ipv6` |
| `connect_timeout`, `ping_interval`, `ping_timeout` | Segundos |
| `reconnect`, `reconnect_delay`, `reconnect_max_delay`, `reconnect_max_attempts` | Reconexión (0 intentos = ilimitados) |
| `sasl_required` | Desconectar si SASL falla (y no reintentar) |
| `fallback_encoding` | Codificación para líneas que no son UTF-8 (por defecto `cp1252`) |
| `request_history` | Pedir `CHATHISTORY` al entrar en canales si el servidor lo admite |
| `proxy_type` | `none`, `socks5`, `http` |
| `proxy_host`, `proxy_port`, `proxy_username` | Proxy (la contraseña va al almacén seguro; `has_proxy_password`) |
| `channel_prefs` | Por canal (clave en minúsculas IRC): `mute`, `hide_joinpart` (`null` = global), `favorite`, `flood_protect`, `flood_lines`, `flood_seconds`, `flood_action` (`kick`, `ban`, `kickban`) |
| `kind` | `irc` o `xbnc` |
| `bnc_user`, `bnc_device`, `bnc_network`, `bnc_panel_url` | Cuenta de xBNC (ver [XBNC.md](XBNC.md)) |
| `bnc_parent`, `bnc_netid` | Redes creadas automáticamente a partir de una cuenta de xBNC (no editar) |
| `identity_id` | Identidad usada por la red (vacío = los datos propios de la red) |
| `fish_targets` | Canales y nicks con clave FiSH (las claves están en el almacén seguro, no aquí) |

## Identidades (`identities[]`)

`id`, `name`, `nick`, `alt_nicks`, `username`, `realname`, `quit_message`, `away_message`. Se gestionan en
*Preferencias → Identidades* y se asignan en *Editar red*.

## Otros archivos

| Archivo | Contenido |
|---|---|
| `config/scripts/*.xrc` | Scripts y alias ([SCRIPTING.md](SCRIPTING.md)) |
| `config/scripts/variables.json` | Variables `%globales` de los scripts |
| `config/themes/*.json` | Temas personalizados |
| `data/history.sqlite3` | Historial y búsqueda |
| `data/known_hosts.json` | Huellas de certificados en los que confías |

## Variables de entorno y opciones de línea de comandos

| Opción | Efecto |
|---|---|
| `XIRC_HOME=dir` o `--portable dir` | Configuración en `dir/config`, datos y registros en `dir/data` |
| `--debug` | Registro detallado en `xirc.log` |
| `--no-keyring` | No usar el almacén del sistema (contraseñas solo en memoria) |
| `--no-autoconnect`, `--minimized` | Arranque sin conexiones / en la bandeja |
| `QT_QPA_PLATFORM` | Plataforma Qt (`xcb`, `wayland`, `offscreen`…) |

## Importar y exportar

*xIRC → Exportar configuración…* genera un JSON con redes, preferencias, alias e ignorados (sin contraseñas ni
geometría de ventana). *Importar…* lo fusiona: las redes con el mismo `id` se sustituyen, las demás se añaden.
