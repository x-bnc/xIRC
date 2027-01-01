<p align="center">
  <img src="docs/branding/logo-light.png" alt="xIRC" width="420">
</p>

<p align="center"><b>The IRC client of <a href="https://xbnc.org">xBNC</a>.</b> Modern, cross-platform and open source.</p>

<p align="center">Author: <b>y2k</b></p>

<p align="center"><a href="https://irc.xbnc.org"><b>irc.xbnc.org</b></a> · <a href="https://irc.xbnc.org/wiki/">Wiki</a> · <b>English</b> · <a href="README.es.md">Español</a></p>

---

**xIRC** is a desktop IRC client for Linux, Windows and macOS. It works with any IRC network, and it is
made to get the most out of **[xBNC](https://xbnc.org)**, the bouncer that keeps your connections open and stores
your history: xIRC connects to xBNC exactly the way the xBNC panel shows (one connection per network, with the
login in the server password), the history arrives without duplicates, and what you read on one device is
marked as read on the others.

![xIRC with the Charcoal theme](docs/images/xirc-dark.png)

## Highlights

- **xBNC integration**: paste the line that the xBNC panel gives you (`/server bnc.example.com +6697
  alice/ExampleNet@xirc:PASSWORD`) and xIRC fills everything in; one entry per network; one read
  position per device; shared read markers (`draft/read-marker`); history with `draft/chathistory` (only
  what you missed); an xBNC menu (`*status`, add networks, web panel); self-signed certificates accepted safely
  by fingerprint; a refused login stops reconnecting so that xBNC does not block your IP; *My xBNC → Status…*
  shows each account as the panel sees it.
- **Connects the way each network expects**: SASL PLAIN/EXTERNAL, NickServ, services bots such as QuakeNet's
  Q or GameSurge's AuthServ, Undernet's Login on Connect, user modes on connect (`+x`), and channels joined only
  once the login or the hidden host is confirmed. A list of known networks with checked servers, ports and TLS.
- **Scripting**: aliases with blocks, `if/elseif/else`, `while`, variables, more than 60 identifiers
  (`$nick`, `$chan`, `$calc`, `$gettok`…), `on TEXT/JOIN/CONNECT…` events, timers and an editor (Alt+R).
- **History and search**: everything in SQLite with full-text search that ignores case and accents, filters by
  network, channel, nick and dates, and export to TXT/JSON.
- **Modern messaging**: compact grouped messages by default (a roomier style with profile pictures from IRCv3
  metadata, and a classic one, in Preferences), IRCv3 replies and reactions, "is typing…", grouped joins and
  parts, a new-messages line, link and image previews (on click, for privacy), emoji with a picker and
  `:shortcodes:`.
- **Productivity**: command palette (Ctrl+P), detachable windows, history search (Ctrl+Shift+F), configurable
  shortcuts, identities, favorites, URL grabber, watched users, `/server host +port` to connect in one line, networks that fold in
  the list (one badge counts their unread messages), a mentions view (Ctrl+Shift+H), Preferences with a search
  box, and importing your networks from another IRC client.
- **For operators**: channel panel (modes, topic, bans/exceptions/invites), kick reasons, confirmation of mass
  actions and per-channel flood protection.
- **Encryption**: end-to-end messages with FiSH (compatible with the FiSH of other IRC clients and xBNC's `*crypt`) and an
  encrypted history on your computer. See [docs/ENCRYPTION.md](docs/ENCRYPTION.md).
- **Security**: TLS always verified, STS, SASL, passwords in the system's store, a lock with a password,
  updates verified with SHA-256 and an Ed25519 signature, plugins with declared permissions.
- **Personalization**: Charcoal theme (green and black, the default), Light, High contrast, Solarized, Dracula,
  Nord, Gruvbox and the original Midnight, Paper and Amber; a theme editor with import/export; compact mode,
  interface scaling and a tray icon in color, white or black.
- **Plugins** in Python, Lua and JavaScript, with a catalog inside the app.
- **Accessible**: WCAG AA contrast in every theme, visible focus, screen readers, Arabic/Hebrew/CJK text.
- **More**: DCC (files and chat), SOCKS5/HTTP proxies, a local source address, video previews, uploads to your
  own services, spell checking, an interface in English, Spanish, French, German, Portuguese and Italian (more
  languages can be added), terminal mode (`xirc --tui`), a portable mode and a portable Windows edition, and
  *Help → Report a problem…*, which prepares a GitHub issue without your personal data.

The full list is in [CHANGELOG.md](CHANGELOG.md).

## Screenshots

| Start page | Joining a channel |
|---|---|
| ![Start page](docs/images/xirc-home.png) | ![Join a channel](docs/images/xirc-join.png) |

| Charcoal (dark) | Light |
|---|---|
| ![Charcoal](docs/images/xirc-dark.png) | ![Light](docs/images/xirc-light.png) |

| Classic style | Adding your xBNC |
|---|---|
| ![Classic](docs/images/xirc-classic.png) | ![xBNC](docs/images/xirc-wizard.png) |

| Script editor | Preferences |
|---|---|
| ![Scripts](docs/images/xirc-scripts.png) | ![Preferences](docs/images/xirc-preferences.png) |

## Installation

**Ubuntu / Debian / Fedora / Arch / macOS**

```sh
unzip xirc-<version>.zip && cd xirc-<version>
./install.sh
```

This adds **xIRC to the applications menu and an icon on the desktop** (double-click to open). On macOS it
creates `~/Applications/xIRC.app`. You do not need the terminal again.

**Windows**

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

It creates shortcuts with the xIRC icon in the Start menu and on the desktop.

`.deb`, `.rpm`, Arch, Flatpak, Snap packages, the Windows installer and the `.dmg`: [INSTALL.md](INSTALL.md).

## First start

An assistant opens. Later, the start page offers the same choices (*Connect to an IRC network* and *Use my
xBNC*); it appears whenever no conversation is open, and the logo or *xIRC → Home* (Alt+Home) brings it back:

1. **With your xBNC**: in the xBNC panel, open *Networks → your network → Connect your IRC client* and copy
   the `/server` line (for example `/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD`). Paste it in
   *Panel line*, press **Fill in**, write your password and press **Connect**. Write several networks
   (`ExampleNet, SecondNet`) to get one entry for each. Details in [docs/XBNC.md](docs/XBNC.md).
2. **Straight to an IRC network**: choose a network from the list (Libera.Chat, OFTC, Undernet, QuakeNet,
   DALnet, Rizon, EFnet, IRCnet, EsperNet, Snoonet, hackint, GameSurge, tilde.chat, IRC-Hispano) or *Other
   network* to type its address, then your nick and channels. If you already have an account, xIRC uses the login that network expects (SASL, NickServ, Q, X…);
   on networks with NickServ it can also register your nick.

Once connected, if you have not joined a channel yet, a line above the writing field offers **Join a channel**
(Ctrl+J) and **See the channel list**.

## Requirements

- Python 3.10 or later (tested with 3.10 and 3.13).
- Dependencies installed automatically: PySide6-Essentials (Qt 6), platformdirs, keyring, pyspellchecker,
  cryptography and lupa.
- Linux: X11 or Wayland and, to keep passwords, GNOME Keyring or KWallet.

## Command line

```sh
xirc                              # opens the application
xirc ircs://irc.example.org/#xirc # opens an IRC link
xirc --tui                        # text interface in the terminal
xirc --portable ./data            # settings and history in ./data
xirc --debug | --minimized | --no-autoconnect | --version
xirc --self-test                  # checks the installation without opening a window
```

## Documentation

Every document is available in English and in Spanish ([Español](README.es.md)).

| | |
|---|---|
| [docs/XBNC.md](docs/XBNC.md) | xIRC with xBNC |
| [docs/NETWORKS.md](docs/NETWORKS.md) | Connecting to IRC networks: logins, TLS, known networks |
| [docs/SCRIPTING.md](docs/SCRIPTING.md) | Scripting language |
| [docs/ENCRYPTION.md](docs/ENCRYPTION.md) | FiSH and history encryption |
| [docs/COMMANDS.md](docs/COMMANDS.md) | Commands |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Options |
| [docs/PLUGINS.md](docs/PLUGINS.md) | Plugins in Python, Lua and JavaScript |
| [docs/PROTOCOL.md](docs/PROTOCOL.md) | IRC, IRCv3 and DCC |
| [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md) | Accessibility |
| [docs/TRANSLATING.md](docs/TRANSLATING.md) | Translating xIRC |
| [docs/PERFORMANCE.md](docs/PERFORMANCE.md) | Measured performance |
| [docs/DEVELOPER_GUIDE.md](docs/DEVELOPER_GUIDE.md) | Developer guide |
| [docs/MANUAL_TESTS.md](docs/MANUAL_TESTS.md) | Manual tests before a release |
| [docs/WEBSITE.md](docs/WEBSITE.md) | The website irc.xbnc.org and its wiki |
| [ARCHITECTURE.md](ARCHITECTURE.md) · [SECURITY.md](SECURITY.md) · [FAQ.md](FAQ.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [INSTALL.md](INSTALL.md) | |

## Links

- xIRC: <https://irc.xbnc.org> · xIRC wiki: <https://irc.xbnc.org/wiki/> (this documentation, made into a
  website; see [docs/WEBSITE.md](docs/WEBSITE.md))
- xBNC: <https://xbnc.org> · xBNC wiki: <https://xbnc.org/wiki/> · xBNC source: <https://github.com/x-bnc/xbnc>

## Author and license

© 2026 Luis P. (y2k) · Free software under GPL-3.0-or-later ([LICENSE](LICENSE))

You may use, study, modify and share xIRC under the terms of the GNU General Public License, version 3 or later,
which require every copy and every modified version to keep this copyright notice and the same license.
Contributions are welcome ([CONTRIBUTING.md](CONTRIBUTING.md)).

xBNC is distributed under its own license (Apache 2.0).
