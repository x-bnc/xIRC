# Protocol support

**English** · [Español](es/PROTOCOL.md)

Base: RFC 1459, RFC 2812 and the "Modern IRC" document (<https://modern.ircdocs.horse>), on which the IRCv3
specifications build (<https://ircv3.net/irc/>).

## Connection registration

```
C: CAP LS 302
C: PASS <password>              (only if there is one: server password, xBNC login or Undernet LoC)
C: NICK <nick>
C: USER <ident> 0 * :<real name>
S: CAP * LS * :...              (may arrive in several lines)
S: CAP * LS :...
C: CAP REQ :<wanted capabilities ∩ offered>
S: CAP <nick> ACK :...
C: AUTHENTICATE PLAIN|EXTERNAL  (if SASL is configured and the server offers it)
S: AUTHENTICATE +
C: AUTHENTICATE <base64 in chunks of 400>  (or "+" for EXTERNAL)
S: 900 / 903                     (or 902/904/905/906 → error)
C: CAP END                       (not sent to a server that never answered CAP LS: ircu, e.g. ExampleNet)
S: 001 … 005 … 376/422
C: METADATA * SUB avatar         (with draft/metadata-2: profile pictures; and SET avatar with yours)
C: MODE <nick> <user modes>      (if configured, e.g. +x)
C: NickServ IDENTIFY / services bot login (if configured)
C: "perform" commands
   … wait for the login (900 or the bot's answer) and/or the hidden host (396), at most login_wait_timeout s
C: JOIN of the channels → MONITOR +
```

The hidden host is awaited only when a login is configured: on Undernet, QuakeNet and GameSurge `+x` hides the
address of logged-in users only, so without a login there is nothing to wait for. A server without IRCv3
registers the client without answering `CAP LS`; xIRC then sends no `CAP END` (it would only get
`421 CAP Unknown command`) and says so in the server introduction. Everything the server sends until a moment
after the channels are joined (the numerics, the MOTD and its notices, such as Undernet's) is one block that
the chat folds into a single line.

- If the server does not understand `CAP` (it answers 421 or ignores it), registration goes on normally when 001
  arrives.
- `CAP END` is sent once every `REQ` has been answered and SASL has finished.
- Nick taken or invalid during registration (432/433/436/437): the alternative nicks are tried, then the nick
  with three digits.
- If `sts` is announced on an unencrypted connection with `port=`, xIRC closes and reconnects with TLS to that
  port. On TLS connections it stores the policy (`duration`) in `sts.json`.

### What goes in `PASS`

| Entry | `PASS` |
|---|---|
| Normal network with a server password | The password as it is |
| xBNC network | `user/network@device:password` — the format of the xBNC panel ([XBNC.md](XBNC.md)) |
| xBNC, all networks (advanced) | `user@device:password`; the per-network connections add `BOUNCER BIND <id>` before `CAP END` |
| Undernet Login on Connect | `<modes> <account> <password>`, e.g. `+x! account password` ([NETWORKS.md](NETWORKS.md)) |

A password with spaces (LoC) or that starts with `:` is sent as the trailing parameter (`PASS :…`), so it
arrives whole. The line is never written to logs.

### When registration is refused

- Numeric 464 (wrong password) or 465 (banned) before 001, and `ERROR` with K/G/Z-line or "banned": automatic
  reconnection stops.
- With an xBNC entry, any `ERROR` before 001 stops reconnection too: xBNC only closes the link at that point
  for login problems (wrong password, unknown network, account blocked…), and it blocks addresses after
  repeated failures. Its explanation is shown in the server window.

## IRCv3 capabilities

| Capability | Use in xIRC |
|---|---|
| `message-tags` | All tags are parsed; tags (`label`) are sent where useful |
| `server-time` | Real time of the message (important for history) |
| `account-tag`, `account-notify`, `extended-join` | Account of each user (user list tooltip) |
| `away-notify` | Away users in italics/dimmed |
| `chghost`, `setname` | Host and real-name updates |
| `multi-prefix` | All the privileges of each user |
| `userhost-in-names` | Host of each user from NAMES (bans by host) |
| `batch` | Groups replies; needed for history and labeled-response |
| `labeled-response` | Replies and errors of a command are shown in the window where it was typed |
| `echo-message` | Your messages are shown as the server confirms them (no local echo) |
| `invite-notify` | Notices of invitations in the channel |
| `cap-notify` | Capabilities added/removed live (CAP NEW/DEL) |
| `sasl` | PLAIN and EXTERNAL, checking the mechanisms announced |
| `sts` | See above |
| `draft/chathistory`, `chathistory` | On join: `AFTER` from the last stored message, or `LATEST` the first time; on connect: `TARGETS` to open private chats with new messages; `/history n`. Duplicates are removed by `msgid` |
| `draft/event-playback` | The history includes joins, parts, nicks, topics and modes |
| `draft/read-marker` | `MARKREAD` when a window is read, and when other devices send it |
| `draft/metadata-2` | Profile pictures: the `avatar` key of the IRCv3 registry (`METADATA`, 760/761/766/774). Shown only with *Show profile pictures* on, only https pictures (up to 512 KB and 2048 px), and the column appears only on networks that share them; yours is published with `METADATA * SET avatar` |
| `soju.im/bouncer-networks`, `-notify` | `BOUNCER LISTNETWORKS/BIND/ADDNETWORK`; requested **only** by an xBNC entry in the all-networks mode and its per-network connections ([XBNC.md](XBNC.md)) |
| `+typing` (client tag) | "Is typing" (`TAGMSG`, at most one every 3 s; `done` when sending or emptying) |
| `+draft/reply`, `+draft/react` | Replies and reactions to a `msgid` |
| `SOJU.IM/FILEHOST` (ISUPPORT) | File upload over HTTPS with your account |
| `MONITOR` (ISUPPORT) | Notices when watched nicks connect or disconnect |
| `FAIL`/`WARN`/`NOTE` | Standard replies shown as error/notice |

Client tags (`+typing`, `+draft/reply`, `+draft/react`) are only sent if the server announces `message-tags`.
If it does not, the reply and react buttons do not appear.

## Certificates

The certificate is always verified (chain and host name, TLS 1.2 or later). If it cannot be verified, xIRC
stops the connection and shows its SHA-256 fingerprint. If the user trusts it, it is saved in
`known_hosts.json` and the next connections to that server and port accept **only** a certificate with that
exact fingerprint (without checking the chain). A certificate change blocks the connection with a warning.

## ISUPPORT (005)

`PREFIX`, `CHANTYPES`, `CHANMODES`, `CASEMAPPING` (`rfc1459`, `strict-rfc1459`, `ascii`), `NETWORK`, `MODES`,
`NICKLEN`, `TARGMAX`, `STATUSMSG`, `MONITOR`, `CHATHISTORY` are interpreted, including withdrawals (`-TOKEN`)
and escaped values (`\x20`).

## Messages and CTCP

- Long messages are split so that they never exceed 512 bytes counting the prefix the server will add
  (`:nick!user@host`), preferably at spaces and without cutting UTF-8 characters.
- Supported CTCP: `ACTION`, `VERSION`, `PING`, `TIME`, `CLIENTINFO`, `SOURCE`. At most 4 replies every 10
  seconds. Unknown CTCPs are shown but not answered.
- IRC text formatting: `\x02` bold, `\x03` color (0–98, 99 = default), `\x04` hexadecimal color, `\x0f` reset,
  `\x11` monospace, `\x16` reverse, `\x1d` italic, `\x1e` strikethrough, `\x1f` underline.
- Encoding: UTF-8; invalid lines are decoded with the network's fallback encoding.
- End of line: CRLF; a lone CR or LF also ends the line (as servers do), so a CR can never stay inside a
  message.
- Bidirectional text: every non-ASCII message is isolated with FSI/PDI (Unicode) when shown, so messages in
  Arabic or Hebrew keep their direction; those characters are never copied or sent.

## FiSH encryption

- Sending: `PRIVMSG target :+OK *<base64(8-byte IV + Blowfish-CBC)>` (CBC) or `+OK <FiSH base64>` (ECB), text
  padded with zeros to 8-byte blocks; `/me` encrypts the text inside `\x01ACTION …\x01`. Messages are split
  before encrypting so they fit in 512 bytes.
- Receiving: `+OK ` and `mcps `, CBC if the text starts with `*`; also in `TOPIC` and in numeric 332.
- DH1080: `NOTICE nick :DH1080_INIT <public key> CBC` → `NOTICE nick :DH1080_FINISH <public key> CBC`
  (`DH1080_INIT_CBC` is accepted too). Safe 1080-bit prime, generator 2; the other side's public key is checked
  to be in the subgroup. Key = FiSH base64 (no padding) of the SHA-256 of the secret.
- Usage and limits: [ENCRYPTION.md](ENCRYPTION.md).

## Keeping the connection alive

- `PING` is answered at once.
- If nothing arrives for `ping_interval` seconds, a `PING` is sent; without an answer within `ping_timeout`
  seconds the connection is considered lost and xIRC reconnects.
- Reconnection waits `reconnect_delay × 2^n` (with ±20 % random variation) up to `reconnect_max_delay`. After
  reconnecting the open channels are joined again (with their key).
- Several servers in an entry are tried in order and rotated on each reconnection.

## Watching users

With `MONITOR` in ISUPPORT, `MONITOR +/-/L/C` and numerics 730–734 are used. Without `MONITOR`, xIRC sends
`ISON` with the network's list every 60 seconds and reports changes (numeric 303).

## Proxies and local address

- **SOCKS5** (RFC 1928, authentication RFC 1929): the server name is sent (ATYP 3) so the proxy resolves it;
  there are no local DNS queries.
- **HTTP CONNECT** with `Proxy-Authorization: Basic` if there is a user.
- After the tunnel, TLS is negotiated directly with the IRC server and verified exactly as without a proxy.
- Without a proxy, a **local address** can be set; the IP family of the connection follows it.

## DCC

| CTCP message | Use |
|---|---|
| `DCC SEND <file> <ip> <port> <size>` | Active offer: the receiver connects |
| `DCC SEND <file> <ip> 0 <size> <token>` | Passive offer: the receiver listens and answers with its IP/port and the same token |
| `DCC RESUME <file> <port> <position> [token]` / `DCC ACCEPT …` | Resuming a partial download |
| `DCC CHAT chat <ip> <port> [token]` | Direct chat (active or passive) |

- IPv4 is encoded as an integer; IPv6 as text. File names with spaces are quoted.
- While receiving, 4-byte acknowledgments are sent (total position received, modulo 2³²).
- At most 20 pending offers; connection waits of 180 s.

## Numerics

All 130 numerics of the Modern IRC document are covered, and `tests/test_numerics.py` sends each one, with the
parameters the document gives, through the session: none may fail, none may vanish without a trace, and errors
are shown as errors.

- **Server introduction** (002–004, LUSERS 250–255/265/266, MOTD 372/375/376/422): one block that the chat folds
  into a single line (*Preferences → Server introduction*: folded, full or hidden). 001 stays visible. MOTD lines,
  server help (704–706) and lines that look like ASCII art are drawn in a fixed-width font with every space kept.
- **Replies with their own wording**: 010 (another server suggested), 263 (try again), 329 (channel creation
  time), 336 (pending invitation), 391 (server time), 696 (invalid mode parameter), 900/901 (account logged in
  and out), 903/907 (SASL done or already done), 908 (SASL mechanisms).
- **Errors** (4xx, 5xx, 691, 696, 723; 902/904–906 outside SASL too) go to the window of the channel or private
  conversation they are about when it is open (for example 482 in `#channel`), otherwise to the window where the
  command was typed (with `labeled-response`, to the exact one). 422 (no MOTD) is not an error.
- The rest (STATS, ADMIN, INFO, LINKS, VERSION, TIME…) is shown in the server window, or in the channel's when
  it names one you are in.

## CTCP VERSION

Nothing in the reply is written by hand: xIRC's version comes from the package, and the system is read when
the reply is built (on Linux the distribution from `/etc/os-release` and the kernel from the system; on Windows
its version and build, so Windows 11 is not called 10; on macOS its version; and the architecture). It says
nothing that identifies you (no host or user name).

- **Straight to a server**: `xIRC v<version> · <system> - https://irc.xbnc.org`, for example
  `xIRC v<version> · Ubuntu 24.04 (Linux 6.8, x86_64) - https://irc.xbnc.org` or
  `xIRC v<version> · Windows 11 (build 26100, x86_64) - https://irc.xbnc.org`.
- **Through xBNC**: xBNC's version and address instead of xIRC's:
  `xIRC v<version> · Ubuntu 24.04 (Linux 6.8, x86_64) via xBNC 1.1.12 - https://xbnc.org`. xIRC knows it is behind
  xBNC from the entry (an xBNC entry) or from xBNC's own messages (`*status!xbnc@…`), so an entry added by hand
  is recognized too; xBNC's version and address are the ones xBNC announces when xIRC attaches
  (`xBNC v1.1.12 - https://xbnc.org`), so nothing about xBNC is written into xIRC.
- **xBNC 1.1.12** answers VERSION itself while its *CTCP replies* module is on (the default), and xIRC never
  sees the request. To have the reply above, turn that module off for the network in the xBNC panel (xBNC then
  no longer answers PING and TIME while no client is connected, nor stops CTCP floods).

*Preferences → Advanced* turns off the system part (`ctcp_version_system`) or the reply itself
(`ctcp_version_reply`).
