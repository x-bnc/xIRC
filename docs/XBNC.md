# xIRC with xBNC

**English** · [Español](es/XBNC.md)

[xBNC](https://xbnc.org) is an IRC bouncer: it stays connected to your networks day and night, keeps the
history and lets you read it from any device. xIRC is its desktop client.

## How xIRC connects to xBNC

xIRC connects exactly like the xBNC panel tells any client to (*Networks → your network → Connect your IRC
client*), and exactly like the `/server` line the panel gives you:

```
/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD
```

| Part | Meaning |
|---|---|
| `bnc.example.com` | Your xBNC server (domain or IP) |
| `+6697` | The IRC port with SSL/TLS shown by your panel. The `+` means TLS. Common values: 6697 (separate ports), 8443 (panel and IRC on one port) or any port your administrator chose |
| `alice` | Your xBNC user (the same as in the web panel) |
| `/ExampleNet` | The network: its short name in the panel |
| `@xirc` | The device. Each device (`@laptop`, `@phone`, `@work`) has its own pending history. xIRC uses `xirc-<computer>` if you leave it empty |
| `YOUR_PASSWORD` | The password of the panel |

So the **server password** that xIRC sends (`PASS`) is `user/network@device:password`. Each connection is one
network: for two networks you have two entries (`alice/ExampleNet@…` and `alice/SecondNet@…`). xBNC also
accepts the order `user@device/network`, but xIRC uses the panel's order.

## Adding your xBNC

### From the panel line (recommended)

1. In the xBNC panel open *Networks → your network → Connect your IRC client* and copy the `/server` line.
2. In xIRC press *Use my xBNC* on the start page (the **My xBNC** tab), or *xBNC → My xBNC… → Add…* or
   *Network list → Add xBNC…*.
3. Paste the line in **Panel line** and press **Fill in**. Server, port, TLS, user, network and device are
   filled in. If the line still says `YOUR_PASSWORD`, the password box stays empty: write your password there
   (the pasted line is cleared so that no password stays visible).
4. To add more networks of the same account, write them in **Networks** separated by commas
   (`ExampleNet, SecondNet, ThirdNet`): xIRC creates one entry for each, all with the same password.
5. Under **More options**, **It will connect as** shows the server password and the `/server` line before you save,
   and **Copy the /server line** copies it, to set up another program with the same details.

You can also paste just the server password (`alice/ExampleNet@xirc:password`) or `server:port` followed by it.

### Typing `/server`

In any window:

```
/server bnc.example.com +6697 alice/ExampleNet@xirc:your-password
```

xIRC creates the entry *ExampleNet (xBNC)* with your current nick (or reuses it if it already exists), keeps the
password in the system's secure store and connects. See [COMMANDS.md](COMMANDS.md#connecting-with-server).

The password is taken as an xBNC login only when it has the xBNC form (`user/network`, optionally with
`@device`); anything else, such as `user:password`, is sent as an ordinary server password. A login without a
network is refused with a message asking for it: `/server` never connects all the networks of an account by
itself (that is the explicit option described in
[All your networks in a single connection](#all-your-networks-in-a-single-connection-advanced)).

### By hand

*Network list → Add*, then *Connection type: Network through xBNC (bouncer)*. Fill in the xBNC user, password,
network and device, and put the server and port in *Servers*. The **Panel line** box and the **It will connect
as** preview are there too.

## Fields

| Field | What to write |
|---|---|
| xBNC server | Your domain or IP (`sudo xbncd info` on the server shows it) |
| Port / SSL/TLS | The IRC port with SSL from your panel. Without SSL (6667) xBNC only accepts connections from your local network |
| User and password | The same as in the web panel |
| Networks | The short name of each network in the panel (for example `ExampleNet`) |
| Device | A name for this computer; each device has its own read position and pending history |
| Your nick | The nick xIRC shows for you until xBNC sends the real one |
| Web panel | Optional: the address that *xBNC → Open the web panel* opens. Empty: xIRC finds it (below) |

Passwords are kept in the system's secure store, never in files, and are never shown in the chat or in logs.

## When xBNC refuses the login

xBNC explains the problem in the server window, and xIRC **stops reconnecting** (xBNC blocks an address after
several failed logins, and a client that keeps retrying a wrong password counts too). The usual messages:

| Message from xBNC | What to do |
|---|---|
| `Wrong user or password (user "…")` | Use the same user and password as in the panel |
| `There is no network called "…" in your account. Your networks: …` | Use one of the names listed (the short name in the panel) |
| `Say which network to use in the server password…` | Your account has several networks: write the network in the entry |
| `"YOUR_PASSWORD" is the example…` | Write your password instead of the example text |
| `Closing link: this port uses SSL/TLS…` | Tick SSL/TLS for that server |
| `Closing link: this port only accepts connections from the local network…` | Use the port with SSL from outside your network |
| `Too many failed logins from your address…` | Fix the password and wait, or ask an administrator to unblock the address |

After fixing it, connect again (*Conversation → Connect*).

## Self-signed certificates

If xBNC was installed with an IP address, its certificate is self-signed. xIRC never turns certificate checks
off: it shows the certificate's **SHA-256 fingerprint**. Compare it with the one on the server
(`sudo xbncd info` or the panel) and, if it matches, press *Trust this certificate*. From then on xIRC accepts
exactly that certificate for that server and port, and refuses to connect if it changes. You can forget the
fingerprint in *Edit network → Authentication*.

From inside your own network the domain's certificate does not match the local IP: connect with the domain, or
trust the certificate's fingerprint the same way.

## Logins to the IRC networks (X, Q, NickServ…)

With xBNC, the login to each IRC network (SASL, Undernet's X, QuakeNet's Q, NickServ, hiding your IP with
`+x`) is done by xBNC itself, configured in its panel. Nothing is needed in xIRC's *Authentication* tab.

## Several servers, users and networks: My xBNC

Each xBNC connection is one line of the panel, `/server host +port user/network@device:password`: one user on one
server, one network, from one device. You can have as many as you need — several xBNC servers, several users and
several networks on each — and *xBNC → My xBNC…* (Ctrl+Shift+B) shows them all:

- Grouped by **account**: a user on a server. Its connections are the networks of that user, and they share its
  password (the one of the panel). **Password…** changes it once for all of them.
- **Paste lines…**: paste one line per connection, as many as you
  have, mixing servers and users. Every row is checked before anything is added — a server, a network and the
  password are needed — and the rows with errors are shown first. A line for a connection that already exists
  (same server, user and network) updates it (port, TLS, device and password) instead of adding another one.
- **Add…**: the form above, for one account and its networks.
- **Connect**, **Disconnect**, **Edit…**, **Another network…** (the same account, another network
  of it), **Delete** (only the xIRC entry; your xBNC does not change), **Status…** and **Web panel**.

Each entry is named after its network, `ExampleNet (xBNC)`. When two servers have a network with the same name, the
second one is named after its server, `ExampleNet (bnc.example.org)`, so that no two entries look the same. In the
network panel xBNC entries show their name with a small **xBNC** badge instead of the `(xBNC)` suffix.

The **device** is this computer: xBNC keeps where each device stopped reading. It is not a login of its own and
has no password; xIRC uses the computer's name unless you write another one.

### The status of an account

**Status…** shows the selected account as your xBNC sees it, without opening the browser: the version of xBNC,
how long it has been running, how many of its networks are connected and, for each network, its state, the nick,
the channels, how many devices are connected and its last error.

It reads the panel with a **read-only API token**: in the xBNC panel open *Your account → API tokens*, create
one with the `read` scope and paste it in *API token*. xIRC keeps it in the system's password store, one per
account, and it can only read: it cannot change anything in your xBNC. The panel's address is the one xIRC found
(or you typed) for *Web panel*; it must be `https://`, and its certificate is verified like any other — a
self-signed one is accepted only if you trusted it for that server. **Refresh** reads it again.

## All your networks in a single connection (advanced)

Clients with `soju.im/bouncer-networks` can show all the networks of the account through one login. xIRC can
do it too: tick *All my networks in a single connection (advanced)* instead of writing networks. Then xIRC:

1. opens a control connection without a network and asks for the list (`BOUNCER LISTNETWORKS`);
2. opens one connection per network, bound with `BOUNCER BIND` before registration ends;
3. adds or removes networks in the left panel when they change on xBNC (`soju.im/bouncer-networks-notify`).

Only in this mode does xIRC ask the server for `soju.im/bouncer-networks`; a normal entry never asks for it,
because a login without a network plus that capability is a control connection for xBNC.

## History without duplicates

- When joining a channel, xIRC asks with `CHATHISTORY AFTER` only for the messages after the last one it has
  (or `LATEST` the first time).
- On connect it asks with `CHATHISTORY TARGETS` which private chats have new messages, and opens them.
- With `draft/event-playback` it also gets joins, parts, nick changes, topics and modes.
- Each message with a `msgid` is stored once in the local history (SQLite), even if xBNC sends it again.
- *xBNC → Fetch history for this window…* asks for more messages (or use `/history 200`).

## Read in one place, read everywhere

With `draft/read-marker`, when you read a window xIRC sends `MARKREAD` with the time of the last message. If
you read it on another device (for example in Goguma or in the web panel), xBNC tells xIRC and the unread
counter goes back to zero.

## The xBNC menu

| Option | What it does |
|---|---|
| Connection status | `/msg *status status` |
| My networks | `/msg *status networks` |
| Connected clients | `/msg *status clients` |
| *status help | `/msg *status help` |
| Add a network… | Creates a network on your xBNC (`*status addnetwork`, or `BOUNCER ADDNETWORK` in the all-networks mode) and adds its xIRC entry |
| Fetch history for this window… | `CHATHISTORY`, or `*status playbuffer` |
| Open the web panel | Opens the panel in the browser. The first time, if its address is empty, xIRC looks for it on your xBNC server: HTTPS on port 443, on 8443 (the panel's own port) and on the IRC port, and keeps the first one that answers like an xBNC panel (`/api/v1/health`), with its certificate verified. If none does, it asks you for the address and remembers it |
| xBNC wiki | <https://xbnc.org/wiki/> |
| My xBNC… (Ctrl+Shift+B) | All your xBNC connections grouped by account ([My xBNC](#several-servers-users-and-networks-my-xbnc)) |

The replies of `*status` appear in their own private window.

## File uploads

If the server announces an upload service (`soju.im/FILEHOST`), the 📎 button appears next to the input box: it
uploads the file with your account and pastes the link in the message. If your server does not announce it,
the button does not appear (you can use DCC).

## Older xIRC 1.0.0 builds

Earlier builds of 1.0.0 sent the login as `user@device/network` and, with the network empty, used the
all-networks mode. Now an entry needs its network: when you connect an older entry without one, xIRC says so in
the server window; write the network in *Edit network → General → xBNC*, or tick the all-networks option to keep
the old behavior.
