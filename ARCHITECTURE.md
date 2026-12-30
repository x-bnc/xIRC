# xIRC architecture

**English** · [Español](ARCHITECTURE.es.md)

## Overview

```
┌──────────────────────────── interface thread (Qt) ───────────────────────────────┐
│  MainWindow ─ NetworkTree ─ ChatView ─ UserList ─ InputLine ─ Dialogs            │
│      ▲  events (queued Signal)                           │ orders (call_soon_threadsafe)
└──────┼───────────────────────────────────────────────────┼───────────────────────┘
┌──────┴──────────────────────── network thread (asyncio) ─▼───────────────────────┐
│  Manager ── Session (one per network) ── Connection (TCP/TLS) ── LineReader      │
│     │            │                                                               │
│     │            ├─ NetworkState (users, channels, ISUPPORT)                     │
│     │            ├─ CommandProcessor (/commands, aliases)                        │
│     │            └─ IgnoreList / Highlighter / STSStore                          │
│     ├─ ChatLogger (logs) · HistoryStore · DccManager · PluginHost · ScriptEngine │
└──────────────────────────────────────────────────────────────────────────────────┘
          protocol/ (pure, no I/O): Message, ISupport, CTCP, formatting
          config/  (JSON + the system's password store)
```

## Modules

| Package | Responsibility | Depends on |
|---|---|---|
| `xirc.protocol` | Parsing and building IRC lines, IRCv3 tags, ISUPPORT, casemapping, modes, CTCP, formatting codes. No I/O. | — |
| `xirc.core.transport` | TCP/TLS connection (local address, IP family), line splitting, send control. | protocol |
| `xirc.core.session` | One connection to one network: registration, CAP, SASL, STS, logins (NickServ, services bots, LoC, xBNC), user modes, waiting for the login before joining, state tracking, reconnection, keep-alive, turning traffic into events. | protocol, transport, state |
| `xirc.core.state` | In-memory model of users and channels. | protocol |
| `xirc.core.commands` | User commands and aliases (`/server` like mIRC included). | session |
| `xirc.core.manager` | asyncio thread, the set of sessions, logs, thread-safe API. | core, config, storage |
| `xirc.core.events` | Immutable events emitted by the core. | — |
| `xirc.core.xbnc` | xBNC login format (`user/network@device`) and parsing of the lines the xBNC panel gives. | — |
| `xirc.core.filters` | Ignore rules and highlights. | config |
| `xirc.core.proxy` | SOCKS5 and HTTP CONNECT negotiation. | — |
| `xirc.core.dcc` | DCC transfers and chat (asyncio). | session, events |
| `xirc.core.plugins` | Plugin loading and their API (version, permissions). | session, commands |
| `xirc.core.script_plugins` | Lua (lupa, sandboxed) and JavaScript (QJSEngine) plugins with the same API. | plugins |
| `xirc.core.plugin_catalog` | Plugin catalog: index, sha256, permission checks. | plugins |
| `xirc.core.fish`, `fish_store` | FiSH encryption (Blowfish CBC/ECB, DH1080) and its keys in the secure store. | config |
| `xirc.core.upload_services` | Uploads to HTTP services configured by the user. | filehost |
| `xirc.core.update_keys` | Ed25519 public keys of the releases. | — |
| `xirc.core.mscript` | mIRC-style scripting language (parser, interpreter, events, timers). | commands |
| `xirc.core.certs` | Pinned certificate fingerprints (TOFU). | — |
| `xirc.core.protection` | Per-channel flood protection. | state |
| `xirc.core.updates` | Checking and verified download of updates. | — |
| `xirc.core.filehost` | File upload (`soju.im/FILEHOST`). | — |
| `xirc.storage.history` | SQLite history with FTS5, optional encryption (AES-256-GCM) and paged loading. | — |
| `xirc.i18n` | Translations (JSON catalogs), first-start language. | — |
| `xirc.crash` | Error report. | — |
| `xirc.tui` | Terminal interface (curses). | core |
| `xirc.spell` | Spell checker (pyspellchecker), loaded in the background. | — |
| `xirc.config` | JSON settings, known networks, paths, passwords (keyring). | i18n |
| `xirc.storage.logs` | Plain-text conversation logs (optional). | — |
| `xirc.ui` | Qt interface: window, panels, dialogs, themes, safe HTML rendering. | core (events and Manager only) |

The interface **never** touches the core's internal state: it receives snapshots as events and sends orders to
the `Manager`. Thanks to that the terminal interface (`xirc --tui`) exists too, using the same core unchanged.

### xBNC

A network of kind `xbnc` is one network of an xBNC account, exactly as the xBNC panel describes it: the session
sends `PASS user/network@device:password` and behaves like a normal IRC connection afterwards. It does not ask
for `soju.im/bouncer-networks`, because xBNC turns a login without a network plus that capability into a
control connection. Before registration, any `ERROR` from xBNC is a login problem and stops reconnection.

Only with `bnc_all_networks` (advanced) is the entry a **control connection**: it does not join channels; it
asks for `BOUNCER LISTNETWORKS` and, for each network received, the `Manager` creates a child `NetworkConfig`
(`bnc_parent`, `bnc_netid`) that connects with `BOUNCER BIND`. Children use the parent's password and are not
shown in the network list.

## The path of a message

1. `Connection.read()` delivers bytes → `LineReader` splits them into lines (it tolerates fragments, `\n`,
   `\r\n` and a lone `\r`, and discards lines longer than 8,703 bytes).
2. `decode_line` decodes UTF-8 with a configurable fallback (cp1252 by default).
3. `Message.parse` validates and produces tags, source, command and parameters; malformed lines are discarded
   without stopping the session.
4. `Session._dispatch` handles batches and labels, and calls `_on_<command>`.
5. The handler updates `NetworkState` and emits events (`ChatLine`, `UserListChanged`, …).
6. `Manager._emit` writes the log and the history, and passes the event to the Qt `Bridge`, which delivers it
   on the interface thread (`Qt.QueuedConnection`).
7. `MainWindow` turns the line into escaped HTML (`ui/render.py`) and adds it to the buffer's `QTextDocument`.

## Technical decisions (ADR)

### ADR-1: Python 3 + Qt 6 (PySide6)

Options considered: C++/Qt, Rust (iced, Slint, egui, GTK), Tauri (Rust + web), Electron, Python/Qt.

- **Electron** was ruled out for its memory use.
- **Tauri** renders text well but depends on a different WebView on each system (WebKitGTK on Linux) and means
  maintaining two languages.
- **Rust + iced/Slint** is fast, but rich text selection in long histories and accessibility (screen readers)
  are still limited in those libraries.
- **C++/Qt** gives the best performance, but parsing untrusted network data in C++ needs great care with
  memory.
- **Python + Qt 6** combines a mature rich text widget (selection, search, links, accessibility), a native look
  on Linux/Windows/macOS, memory safety in our own code, standard `asyncio` and `ssl` with correct verification,
  and a small code base that is easy to test. The cost is more memory than a C++ application (about 90 MB idle,
  measured on Linux), acceptable compared with web-based alternatives.

### ADR-2: asyncio core in its own thread

One asyncio task per network, in a thread separate from Qt. The interface is never blocked by the network, and
the core is tested with `pytest-asyncio` against a simulated IRC server without needing Qt.

### ADR-3: immutable events as the only core→UI interface

It avoids race conditions (the UI shares no mutable objects with the network thread except the configuration,
whose changes are atomic attribute assignments).

### ADR-4: TLS always verified

`ssl.create_default_context()` with `CERT_REQUIRED` and host name checking. There is no option to turn it off;
servers with their own certificates are accepted by adding their CA, or by trusting one exact certificate
fingerprint. STARTTLS is not implemented: IRCv3 deprecated it in favor of STS, which is implemented.

### ADR-5: passwords outside the configuration file

`keyring` (the system's store) is used. If there is no store, passwords live only in memory and the user is
warned. There is no home-made encryption with a key on disk, because it would add no real security.

### ADR-6: HTML generated only by xIRC

All received text is escaped with `html.escape`; links are generated only for allowed schemes (`http`, `https`,
`ftp`, `irc`, `ircs`) and internal anchors (`xnick:`, `xchan:`). `QTextBrowser` never opens links by itself;
`MainWindow._link_clicked` handles them.

### ADR-7: plain-text logs with escaping

One line per event with tab-separated fields and `\t`, `\n`, `\r` escaped, so that a message cannot forge log
lines. File names are sanitized to prevent directory traversal.

### ADR-8: history in SQLite

The message history is stored in SQLite (WAL, one connection per thread) with an FTS5 index (`unicode61`,
without accents). `msgid` is unique, so what the bouncer sends again is not duplicated. Text logs are still
available for whoever wants them, but they are no longer the source for search or for the history shown when a
window opens.

### ADR-9: the interface in the user's language, the code in one source language

Interface texts are written once, in Spanish, inside `_()` (or `N_()` when they are defined at import time), and
translated through JSON catalogs; texts with values use named placeholders so that translators see whole
sentences. The core's messages (errors, server notices) are translated the same way, so the English interface
has no Spanish left. The first start follows the system language.

## Performance

Measurements in [docs/PERFORMANCE.md](docs/PERFORMANCE.md).

- User-list updates are grouped (50 ms) and delayed until the end of `NAMES`.
- Each buffer has its own `QTextDocument` with a block limit (`max_scrollback`); switching windows does not
  redraw the history.
- `LIST` is delivered in batches of 250 channels.
- Outgoing messages go through a token bucket to avoid being kicked for flooding.

## Tests

`tests/fake_server.py` implements a programmable IRC server (CAP, SASL, NAMES, echo-message, TLS, byte-by-byte
fragmentation, and an xBNC login emulation). There are unit tests of the protocol, integration tests of the real
session against the simulated server (valid, untrusted and wrong-name TLS, STS, SASL correct/failed/required,
services logins, Login on Connect, reconnection, servers without IRCv3, UTF-8, batched and malformed messages,
nick and privilege changes, xBNC logins and errors) and tests of the interface in `offscreen` mode.
`tests/fake_proxy.py` simulates SOCKS5/HTTP proxies, and the DCC tests transfer real files over local sockets
(active, passive, resume and chat).
