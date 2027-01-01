# xIRC configuration

**English** · [Español](es/CONFIGURATION.md)

All the settings are edited from the interface (*Preferences*, *Network list*, context menus). They are saved
in `config.json` with atomic writes and private permissions. You can edit the file by hand while xIRC is
closed: values of the wrong type are ignored with a warning in the log, and the default is used.

Where the files are:

| System | Settings | History, logs and other data |
|---|---|---|
| Linux | `~/.config/xirc/` | `~/.local/share/xirc/` |
| Windows | `%LOCALAPPDATA%\xirc\` | `%LOCALAPPDATA%\xirc\` |
| macOS | `~/Library/Application Support/xirc/` | `~/Library/Application Support/xirc/` |
| Portable (`--portable dir` or `XIRC_HOME=dir`) | `dir/config/` | `dir/data/` |
| Windows portable edition (`portable.txt` next to `xirc.exe`) | `xirc-data\config\` next to `xirc.exe` | `xirc-data\data\` next to `xirc.exe` |

Passwords are **not** in this file (see [SECURITY.md](../SECURITY.md)).

## Structure

```json
{
  "version": 1,
  "preferences": { ... },
  "networks": [ { ... } ],
  "aliases": { "j": "/join $*" },
  "identities": [ { "id": "...", "name": "Work", "nick": "ana", ... } ],
  "first_run_done": true,
  "ignores": [ { "mask": "spam!*@*", "types": ["msg"], "network_id": "" } ],
  "window": { "geometry": "", "splitter": "" }
}
```

## Preferences (`preferences`)

| Key | Type / values | Default | Description |
|---|---|---|---|
| `theme` | `dark` (Charcoal), `light`, `contrast`, `solarized`, `dracula`, `nord`, `gruvbox`, `midnight`, `paper`, `amber` or `custom:<name>` | `dark` | Interface theme |
| `accent_color` | `""` or a `#rrggbb` color | `""` | Accent and links (empty = the theme's green) |
| `language` | `en`, `es`, `fr`, `de`, `pt` (Brazilian), `it` or any installed catalog | the system language on the first start (English if xIRC does not have it) | Interface language; needs a restart |
| `ui_scale` | integer, percent, 75–300 | 100 | Scale of the whole interface; needs a restart |
| `compact_mode` | bool | false | Smaller margins and buttons |
| `message_style` | `compact` \| `modern` \| `classic` | `compact` | Messages grouped by person with little space between them; grouped with more room (and profile pictures if `show_avatars`); or one line per message with the time |
| `show_avatars` | bool | false | Profile pictures in the modern style, only on networks that share them (IRCv3 metadata); people without one get their initial. Each picture is downloaded from its server, which sees your IP address |
| `avatar_url` | text | "" | Your profile picture (an https address), published on those networks |
| `collapse_joinpart` | bool | true | Group consecutive joins/parts into one line |
| `motd_display` | `folded`, `full`, `hidden` | `folded` | Server introduction and MOTD when connecting: one line you click to open, all of it, or nothing |
| `folded_networks` | list | [] | Networks folded in the network panel (saved when you fold or unfold one with its arrow, a double click, ←/→, its menu or *View → Fold all networks*). A folded network shows one badge with the unread messages of its windows, red if one mentions you; going to one of its windows (Alt+A, a notification) unfolds it, and Ctrl+PgUp/PgDown and Alt+1…9 skip its windows |
| `link_previews` | `off` \| `click` \| `auto` | `click` | Link previews |
| `image_previews` | bool | true | Image thumbnails in previews |
| `preview_max_kb` | integer | 4096 | Largest size downloaded for a preview |
| `preview_auto_known_only` | bool | true | With automatic previews: only from you, watched nicks, open private chats, operators and voiced users |
| `send_typing` / `show_typing` | bool | true | Send / show "is typing" |
| `emoji_completion` | bool | true | Complete emoji `:shortcodes:` with Tab |
| `screen_reader_announce` | bool | true | Announce mentions and private messages to the screen reader |
| `kick_reasons` | list of texts | in the interface language | Reasons in the kick menu |
| `confirm_mass_actions` | bool | true | Confirm actions on several users |
| `app_lock` | bool | false | Ask for a password when xIRC opens (the scrypt hash is stored in `app_lock_hash`/`app_lock_salt`) |
| `check_updates` | bool | true | Look for updates at start-up |
| `update_channel` | `stable` \| `beta` | `stable` | Update channel |
| `update_repo` | `owner/repository` | `x-bnc/xIRC` | GitHub repository where releases are published |
| `update_public_key` | base64 | `""` | Extra Ed25519 public key to verify updates |
| `crash_dialog` | bool | true | Show the report if xIRC fails |
| `upload_services` | list | `[]` | Upload services: `name`, `url` (https), `field`, `response` (`text`, `location`, `json:key`), `header`; the token goes to the secure store |
| `fish_auto_keyx` | bool | true | Answer FiSH key exchanges (DH1080) started by others |
| `plugin_catalog_url` | URL | catalog of x-bnc/xirc-plugins | Index of the plugin catalog |
| `plugin_auto_update` | bool | true | Update the catalog plugins at start when the new version asks for no new permission |
| `font_family` | text | `""` | Chat font (empty = the system's) |
| `chat_monospace` | bool | true | Without `font_family`: the system's monospaced font, the same one MOTDs and ASCII art use, for the whole chat (off: the interface font) |
| `font_size` | integer (pt) | 12 | Chat size: messages, server lines and the MOTD all use it |
| `ui_font_size` | integer (pt) | 11 | Size of the rest of the interface |
| `show_timestamps` | bool | true | Show the time on each line |
| `timestamp_format` | `strftime` format | `%H:%M` | e.g. `%H:%M:%S`, `[%d/%m %H:%M]` |
| `header_format` | text with `{nick}` and `{time}` | `[ {nick} ] - {time}` | The line above each group of messages (compact and modern styles); without timestamps the time and the separator before it are left out |
| `nick_format` | text with `{nick}` | `<{nick}>` | The nick in the classic style, e.g. `{nick}:` |
| `colored_nicks` | bool | true | A different color per nick |
| `show_mode_prefix` | bool | true | Show `@`, `+`… next to the nick in the chat |
| `prefix_colors` | object symbol→color | `~` `#e5534b`, `&` `#e0823d`, `@` `#5cb82e`, `%` `#d4a72c`, `+` `#2fa38f` | Colors per privilege (`~ & @ % +`) in the chat and the user list |
| `render_irc_colors` | bool | true | Interpret IRC colors and formatting |
| `hide_joinpart` | bool | false | Hide joins, parts and quits |
| `autoscroll` | bool | true | Scroll to the end when messages arrive (if you were already at the end) |
| `max_scrollback` | integer | 5000 | Lines kept on screen per window (200 at least) |
| `highlight_words` | list of texts | `[]` | Words that count as a mention |
| `highlight_nick` | bool | true | Your nick counts as a mention |
| `notify_highlight` | bool | true | Tray notification for mentions |
| `notify_private` | bool | true | Notification for private messages |
| `notify_only_unfocused` | bool | true | Only when xIRC is not the active window |
| `sound_highlight` / `sound_private` | bool | false | System sound |
| `tray_icon` | bool | true | Icon in the system tray |
| `tray_icon_style` | `color` \| `light` \| `dark` | `color` | The tray icon in color, white (for dark bars) or black (for light bars; on macOS it follows the menu bar) |
| `minimize_to_tray` | bool | false | Closing the window hides it in the tray |
| `logging_enabled` | bool | true | Also keep plain-text logs per channel (the SQLite history is always kept) |
| `log_directory` | path | `""` | Folder of the text logs (empty = the data folder) |
| `load_scrollback_lines` | integer | 100 | Lines of history shown when a window opens |
| `confirm_multiline_paste` | bool | true | Confirm when pasting several lines |
| `open_query_on_message` | bool | true | Open a window when a private message arrives |
| `focus_new_query` | bool | false | Switch to that window |
| `tab_completion_suffix` | text | `": "` | Added when completing a nick at the start of the line |
| `quit_message` / `part_message` / `away_message` | text | `""` (empty: `xIRC <version> - https://irc.xbnc.org`) / `""` / "Away" in the interface language | Default messages |
| `ctcp_version_reply` | bool | true | Answer CTCP VERSION |
| `ctcp_version_system` | bool | true | Include the operating system in that reply: `xIRC v<version> · Ubuntu 24.04 (Linux 6.8, x86_64)` |
| `show_userlist` / `show_networks` / `show_topic` / `show_menubar` | bool | true | Visible panels |
| `shortcuts` | object action→key | `{}` | Custom shortcuts (see the table of actions) |
| `url_grabber` | bool | true | Collect URLs in the *URL grabber* window |
| `url_grabber_max` | integer | 500 | Most URLs kept |
| `spell_check` | bool | true | Spell checking in the input box |
| `spell_languages` | list of codes | `["es","en"]` | `es en fr de pt it nl ru eu ar fa lv` |
| `plugins_autoload` | bool | true | Load the plugins of the plugin folder at start-up |
| `dcc_download_dir` | path | `""` | DCC download folder (empty = the system's Downloads) |
| `dcc_public_ip` | IP | `""` | IP announced in DCC (empty = the one of the IRC connection) |
| `dcc_port_min` / `dcc_port_max` | integer | 0 / 0 | Port range for DCC (0 = any) |
| `dcc_passive` | bool | false | Offer passive/reverse DCC (useful behind NAT) |
| `dcc_auto_accept` | bool | false | Accept files without asking |
| `flood_burst` | integer | 5 | Lines sent at once |
| `flood_rate` | decimal | 1.0 | Lines per second after the burst |

### Actions with a configurable shortcut

| Id | Action | Default |
|---|---|---|
| `home` | Home (start page) | Alt+Home |
| `network_list` | Network list | Ctrl+S |
| `join_channel` | Join a channel | Ctrl+J |
| `channel_list` | Channel list | Ctrl+Shift+L |
| `preferences` | Preferences | Ctrl+, |
| `next_buffer` / `prev_buffer` | Next / previous window | Ctrl+PgDown / Ctrl+PgUp |
| `next_unread` | Next window with activity | Alt+A |
| `close_buffer` | Close window | Ctrl+W |
| `search` | Find in the conversation | Ctrl+F |
| `clear` | Clear window | Ctrl+L |
| `toggle_userlist` / `toggle_networks` / `toggle_topic` / `toggle_menubar` | Panels | F7 / F9 / Ctrl+Shift+T / Ctrl+Shift+M |
| `fold_networks` / `unfold_networks` | Fold / unfold every network in the network panel (*View* menu) | none |
| `focus_input` | Go to the input box | Ctrl+Shift+I |
| `dcc_window` | DCC transfers | Ctrl+Shift+D |
| `url_grabber` | URL grabber | Ctrl+Shift+U |
| `notify_list` | Watched users | Ctrl+Shift+N |
| `plugins` | Plugins | Ctrl+Shift+X |
| `palette` | Command palette | Ctrl+P |
| `history_search` | Search history | Ctrl+Shift+F |
| `script_editor` | Script editor | Alt+R |
| `channel_ops` | Channel options (operator) | Ctrl+Shift+O |
| `detach` | Detach the current window | Ctrl+Shift+W |
| `themes` | Themes | Ctrl+Shift+Y |
| `lock` | Lock xIRC | Ctrl+Alt+L |
| `xbnc_accounts` | My xBNC | Ctrl+Shift+B |
| `quit` | Quit | Ctrl+Q |

## Networks (`networks[]`)

| Key | Description |
|---|---|
| `id` | Internal identifier (do not change) |
| `name` | Visible name |
| `kind` | `irc` (a direct connection) or `xbnc` (a network through xBNC) |
| `servers` | List of `{ "host", "port", "tls" }`; tried in order, rotated when reconnecting |
| `nick`, `alt_nicks` | Nick and alternatives; if all are taken, digits are added |
| `username`, `realname` | Ident and real name |
| `identity_id` | Identity used by the network (empty = the network's own fields) |
| `auth_method` | `none`, `sasl_plain`, `sasl_external`, `nickserv`, `service` (a services bot such as Q or AuthServ), `undernet_loc` (Undernet Login on Connect). See [NETWORKS.md](NETWORKS.md) |
| `auth_username` | Account for SASL, NickServ, the services bot or LoC (empty = the nick, for SASL and NickServ) |
| `auth_service` | `service` method: who receives the login, e.g. `bot@services.example.org` |
| `auth_command` | `service` method: the message; `{account}` and `{password}` are replaced, e.g. `AUTH {account} {password}` |
| `loc_flags` | `undernet_loc` method: modes such as `+x!` (`+x` hides your host, `!` = do not connect if X is unavailable) |
| `has_auth_password`, `has_server_password`, `has_proxy_password` | Whether there is a password in the secure store |
| `sasl_required` | Disconnect if SASL fails (and do not retry) |
| `client_cert`, `client_key` | PEM client certificate (for SASL EXTERNAL / CertFP) |
| `ca_file` | Extra trusted CA (PEM) |
| `user_modes` | Modes set on connect, e.g. `+x` or `+iw` |
| `wait_for_login` | Hold the automatic joins until the login (or the hidden host) is confirmed |
| `login_wait_timeout` | Seconds to wait for that before joining anyway (0–120, default 15) |
| `local_address` | Local IP to connect from (empty = automatic; only without a proxy) |
| `autoconnect` | Connect at start-up |
| `autojoin` | Channels: `"#channel"` or `"#channel key"` |
| `perform` | Commands on connect, before joining channels |
| `monitor` | Watched nicks (MONITOR, or ISON if the server does not support it) |
| `ip_preference` | `any`, `ipv4`, `ipv6` |
| `connect_timeout`, `ping_interval`, `ping_timeout` | Seconds |
| `reconnect`, `reconnect_delay`, `reconnect_max_delay`, `reconnect_max_attempts` | Reconnection (0 attempts = unlimited) |
| `fallback_encoding` | Encoding for lines that are not UTF-8 (default `cp1252`) |
| `request_history` | Ask for `CHATHISTORY` when joining channels if the server supports it |
| `proxy_type` | `none`, `socks5`, `http` |
| `proxy_host`, `proxy_port`, `proxy_username` | Proxy (the password goes to the secure store) |
| `channel_prefs` | Per channel (key in IRC lower case): `mute`, `hide_joinpart` (`null` = global), `favorite`, `flood_protect`, `flood_lines`, `flood_seconds`, `flood_action` (`kick`, `ban`, `kickban`) |
| `fish_targets` | Channels and nicks with a FiSH key (the keys are in the secure store, not here) |
| `bnc_user` | `xbnc` kind: the xBNC user |
| `bnc_network` | `xbnc` kind: the short name of the network in the xBNC panel (one entry per network) |
| `bnc_device` | `xbnc` kind: the device name (empty = `xirc-<computer>`) |
| `bnc_all_networks` | `xbnc` kind, advanced: no network, all of them through one connection (`soju.im/bouncer-networks`) |
| `bnc_panel_url` | `xbnc` kind: address of the web panel |
| `bnc_parent`, `bnc_netid` | Entries created automatically by the all-networks mode (do not edit) |

The server password of an `xbnc` entry is built as `bnc_user/bnc_network@bnc_device:password`, the format of
the xBNC panel (see [XBNC.md](XBNC.md)).

## Identities (`identities[]`)

`id`, `name`, `nick`, `alt_nicks`, `username`, `realname`. They are managed in *Preferences → Identities* and
assigned in *Edit network*.

## Other files

| File | Contents |
|---|---|
| `config/scripts/*.xrc` | Scripts and aliases ([SCRIPTING.md](SCRIPTING.md)) |
| `config/scripts/variables.json` | `%global` variables of the scripts |
| `config/themes/*.json` | Custom themes |
| `config/plugins/` | Plugins ([PLUGINS.md](PLUGINS.md)) |
| `data/history.sqlite3` | History and search |
| `data/known_hosts.json` | Fingerprints of the certificates you trust |
| `data/sts.json` | STS policies remembered |
| `xirc.log` (in the log folder) | Application log, without passwords |

## Environment variables and command-line options

| Option | Effect |
|---|---|
| `XIRC_HOME=dir` or `--portable dir` | Settings in `dir/config`, data and logs in `dir/data` |
| `portable.txt` next to the executable | The Windows portable edition: everything in the `xirc-data` folder next to it (an `XIRC_HOME` or `--portable` given wins) |
| `--debug` | Detailed log in `xirc.log` |
| `--no-keyring` | Do not use the system's store (passwords only in memory) |
| `--no-autoconnect`, `--minimized` | Start without connections / in the tray |
| `--self-test` | Check the installation without opening a window (exit code 0 if everything works) |
| `--tui` | Text interface in the terminal |
| `QT_QPA_PLATFORM` | Qt platform (`xcb`, `wayland`, `offscreen`…) |

## Import and export

*xIRC → Export settings…* writes a JSON file with networks, preferences, aliases and ignore rules (without
passwords or window geometry). *Import…* merges it: networks with the same `id` are replaced, the others are
added. Imported networks carry no passwords.
