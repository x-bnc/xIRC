# Changelog

**English** · [Español](CHANGELOG.es.md)

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [1.0.0] — 2026-12-23

First stable release of xIRC, the IRC client of [xBNC](https://xbnc.org).

### Highlights
- Made for xBNC: paste the lines of your panel and every network appears, with shared history and read markers.
- Modern IRC on any network: IRCv3, SASL and the usual services, always-verified TLS and every Modern IRC numeric.
- Comfortable every day: compact grouped messages, a mentions view, full-text history search, a command palette.
- Yours to shape: mIRC-style scripting, plugins in Python, Lua and JavaScript, 10 themes and 6 languages.
- Secure and private by default: passwords in the system's keychain, an optional lock and encrypted history, FiSH.

### Visual identity
- Official logos for light and dark backgrounds, application icon in every size (PNG, ICO, ICNS).
- **Charcoal** theme by default: charcoal black with xIRC green as the primary color. **Light** theme with dark
  green.
- Theme gallery (Charcoal, Light, High contrast, Solarized, Dracula, Nord, Gruvbox and three originals:
  Midnight, Paper and Amber), visual editor, import and export as JSON. Compact mode and interface scaling.
- A modern interface in every theme: areas separated by shades instead of borders, rounded controls, own icons,
  a clean header, a channel bar with its name and topic, an input box with built-in buttons, a network panel
  with headers per network and unread counters, a user list grouped by rank, thin scroll bars.
- The compact message style is the default: messages grouped by person with little space between them under a
  `[ nick ] - 13:19` header, the text aligned with the nick. The whole chat — messages, server lines and the
  MOTD — uses one font, the system's monospaced one, at one readable size (12 pt). The roomier modern style, the
  classic one, the header format, the font and the sizes are in Preferences.

### xBNC
- Connects exactly as the xBNC panel says: one entry per network and the server password
  `user/network@device:password` (the same line mIRC uses, e.g.
  `/server bnc.example.com +6697 alice/ExampleNet@xirc:password`).
- xBNC form (first-start assistant, *My xBNC* and Network list): paste the panel's line and the server,
  port, TLS, user, network and device are filled in; several networks create one entry each; a preview of the
  server password and of the equivalent mIRC line.
- *xBNC → My xBNC* (Ctrl+Shift+B): every xBNC connection grouped by account (a user on a server) — several
  servers, users and networks —; paste many `/server` lines at once, each one checked first; one password per
  account; entries never share a name.
- If xBNC refuses the login, its explanation is shown in the server window and xIRC stops reconnecting (xBNC
  blocks addresses after repeated failures).
- Optional advanced mode "all my networks in a single connection" (`soju.im/bouncer-networks` and `-notify`); a
  normal entry no longer asks for that capability, which xBNC turns into a control connection.
- `draft/read-marker` (read markers across devices), `draft/chathistory` with `AFTER`/`TARGETS`,
  `draft/event-playback`, duplicates removed by `msgid`.
- xBNC menu (`*status`, add a network — which also creates its xIRC entry —, fetch history, web panel, wiki).
  The web panel is found by itself on the server (HTTPS on 443, 8443 or the IRC port, answering
  `/api/v1/health`) and remembered; if it is not found, its address is asked for.
- Self-signed certificates accepted by SHA-256 fingerprint (TOFU) and pinned.
- *My xBNC → Status…* shows each account as the xBNC panel sees it — version, uptime and, per network, its
  state, nick, channels, connected devices and last error — read with a read-only API token kept in the
  system's keychain.
- Everything xBNC goes through *My xBNC* (the separate "Paste xBNC connections…" menu item is gone).

### Connecting to IRC networks
- Login methods: SASL PLAIN/EXTERNAL, NickServ, services bots (the usual ones ready to choose, or any other with
  its address and message) and Login on Connect.
- User modes on connect (e.g. `+x`) and an optional wait for the login or the hidden host before joining
  channels, with a time limit.
- A list of known networks with checked settings ([Networks](docs/NETWORKS.md)), with TLS only where the
  certificate is valid.
- `/server host [+]port [password]` as in mIRC: connects to a saved network or creates a new one.
- Local source address; a wrong server password (464) and bans (465) stop reconnection.
- Every numeric of the Modern IRC document (modern.ircdocs.horse) handled and tested one by one; errors go to the
  window of the channel or conversation they are about.
- CTCP VERSION answers `xIRC 1.0.0 · Ubuntu 24.04 (Linux 6.8, x86_64) - https://irc.xbnc.org`, with the system
  and its version read from the computer and nothing that identifies you; through xBNC, xBNC's version and
  address instead: `… via xBNC 1.1.12 - https://xbnc.org`.

### Conversation
- Compact and modern styles with grouped messages; classic style. Profile pictures (IRCv3 metadata, the registered `avatar`
  key), off by default and shown only on networks that share them; yours is published there.
- Replies (`+draft/reply`) and reactions (`+draft/react`), "is typing…" (`+typing`).
- Consecutive joins and parts grouped into one line; a "new messages" line.
- The server's introduction (details, user counts and MOTD) folded into one line you click to open; MOTDs drawn
  with figlet, server help and other ASCII art shown in a fixed-width font with their spaces kept.
- `/help` grouped by what each command is for, in aligned columns.
- Networks fold in the network panel (their arrow, a double click, ←/→ or *View → Fold all networks*); a
  folded network shows one badge with its unread messages, and the list remembers it.
- Lists, trees and tables keep room between rows on every desktop; *My xBNC* fits small screens.
- Previews of links, images and videos (a thumbnail with a play button that opens the video in your player or
  browser): off, on click, or automatic only for people you know.
- Emoji picker, `:shortcodes:` and emoji completion; IRC color picker.
- File upload with `soju.im/FILEHOST` when the server offers it, and to configurable HTTPS services.
- Right-to-left text (Arabic, Hebrew) and CJK shown correctly; the spell checker does not mark scripts without
  a dictionary.

### History and search
- History in SQLite with full-text search (FTS5, accent-insensitive), filters and export.
- Windows show the last stored lines when they open and load earlier ones when you scroll to the top, 200 at a
  time, up to the first stored message. Text logs are optional.

### Productivity and operators
- Command palette (Ctrl+P), detachable windows, F6 to move between panels.
- *Tools → Mentions* (Ctrl+Shift+H) lists every message that mentions you; the mentions count in the status bar
  opens it too.
- *xIRC → Import from HexChat or mIRC…*: networks, servers, nicks, autojoin channels and logins from
  HexChat's `servlist.conf` or mIRC's `servers.ini`, and mIRC's one-line aliases; passwords go to the keychain.
- Preferences grouped in four sections, with a search box that finds any option (it ignores accents and case).
- The status bar counts the users of the channel; the warning about an unencrypted connection appears once per
  network and session.
- Identities reusable across networks.
- Operator panel: modes, topic and ban/exception/invite lists; kick reasons; confirmation of mass actions;
  per-channel flood protection.

### Scripting and plugins
- mIRC-style scripting language: aliases, events, `if/while`, persistent variables, timers and more than 60
  identifiers; editor with highlighting (Alt+R); `/script`.
- Plugins in Python, Lua and JavaScript with the same versioned API and declared permissions; Lua and JavaScript
  without access to files or the network. Five example plugins.
- Plugin catalog inside the app with sha256 and permission checks; a catalog ready to publish.

### Security and maintenance
- xIRC lock with a password (scrypt) and optional encrypted history on disk (AES-256-GCM).
- End-to-end message encryption with FiSH (CBC/ECB and DH1080), compatible with mIRC, HexChat, WeeChat, irssi and
  xBNC's `*crypt`: `/setkey`, `/delkey`, `/key`, `/keyx`.
- Update check (stable/beta) on GitHub with release notes; installation verified with SHA256SUMS and an Ed25519
  signature; *Help → What's new in this version*, also shown once after an update.
- WCAG 2.1 AA contrast in every theme (custom ones too) and keyboard focus always visible.
- A reviewable error report (without messages or passwords) that can be copied or sent as an issue.
- *Help → Report a problem…* opens a GitHub issue already filled in with the version and the system, with your
  addresses, servers and e-mails replaced; nothing is sent until you post it.

### Foundations
- Own IRC engine (RFC 1459/2812 + IRCv3: CAP 302, SASL PLAIN/EXTERNAL, STS, message-tags, server-time, batch,
  labeled-response, echo-message, MONITOR/ISON, …), verified TLS, IPv4/IPv6, SOCKS5/HTTP proxies, automatic
  reconnection.
- DCC (active/passive files with resume, and chat), URL grabber, watched users, spell checker, notifications,
  favorites, ignore rules, 65 commands.
- Interface in English, Spanish, French, German, Brazilian Portuguese and Italian, including the core's messages
  (errors, notices, command help) and Qt's own buttons; the first start uses the system language; a text missing
  in a translation shows in English; ready for more languages (Weblate/JSON).
- Complete documentation in English (main) and Spanish.
- Terminal mode `xirc --tui`.

### Distribution
- `install.sh` creates a menu entry, a **desktop icon** and, on macOS, `~/Applications/xIRC.app`;
  `install.ps1` creates shortcuts with the icon.
- `install.sh` and `install.ps1` show a progress bar instead of pip's output (kept in `install.log`, shown if a
  step fails); `install.ps1` now stops when pip fails.
- A tray icon of its own (the mark alone, filling the space next to the clock) at every size desktops ask for,
  in color or in one color for light or dark bars.
- A Windows portable edition (`xIRC-1.0.0-windows-portable.zip`): it runs without installing and keeps its
  settings, history and logs next to it.
- `./uninstall.sh --purge`, `uninstall.ps1 -Purge`, the Windows uninstaller and `xirc --purge` also delete your
  settings, history, logs and saved passwords, after asking.
- `.deb`, `.rpm`, Arch, Flatpak, Snap packages, an Inno Setup installer, a `.dmg`, winget and Homebrew manifests,
  and a signed APT repository.
- Artifact signing (GPG, Ed25519 for the updater); Windows Authenticode and Apple signing and notarization are
  ready in `release.yml` and turn on by themselves when the certificates are added as GitHub secrets. GitHub
  Actions for tests
  on Linux, Windows and macOS, tests against seven real IRC servers, fuzzing and a load test.
- Releases are built only by GitHub: tests, security checks (`pip-audit`, `bandit`, `gitleaks`), each package
  installed and started with `xirc --self-test` on its own system, GitHub-signed build provenance, a draft that
  `xirc-admin` verifies and signs before publishing it.
- `xirc --self-test`: checks an installed copy without opening a window.

### Website
- <https://irc.xbnc.org>: a landing page in six languages and a wiki at `/wiki` in English and Spanish, with
  screenshots in each language, a preview of every theme, dark and light themes, adapted to mobiles and computers, with search, structured data, a sitemap and a strict
  Content-Security-Policy. The wiki is this documentation: `scripts/build_site.py` builds it, and the
  `website.yml` workflow publishes it on the server when a release is published (docs/WEBSITE.md).
- *Help → xIRC Wiki* and *Help → xIRC website* open it in the interface language.

### Notes
- STARTTLS is deliberately not implemented (deprecated in IRCv3; STS is used).
- FiSH is the encryption IRC clients understand; its limits (Blowfish, no forward secrecy, unauthenticated
  DH1080) are explained in docs/ENCRYPTION.md.
- An infinite loop in a JavaScript or Python plugin blocks xIRC; Lua plugins are stopped automatically.
- Performance (docs/PERFORMANCE.md): events reach the window in slices of at most 30 ms, so a long burst (a
  bouncer replaying hours of history on six networks) never freezes it — 30,000 messages with pauses under
  0.1 s.
- Fixed: the xBNC login used the order `user@device/network` and, without a network, the all-networks mode; it
  now follows the panel's format, with one entry per network.
- Fixed: some predefined networks used TLS on port 6697 although they do not offer it (or not with a valid
  certificate), so they could not be reached.
- Fixed: menus with rounded corners that could show opaque corners on some desktops, the theme submenu with only
  two themes, clipped "…" buttons, Spanish interface texts with the English language, and forms cut off at the
  bottom.
- Fixed: `requirements.txt` pinned versions that would not install with Python 3.10 (Ubuntu 22.04).
- Fixed: the signing script computed the SHA-256 sums before signing the Windows and macOS executables.

[1.0.0]: #100--2026-12-23
