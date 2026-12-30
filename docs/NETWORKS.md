# Connecting to IRC networks

**English** · [Español](es/NETWORKS.md)

This page explains how xIRC connects to an IRC network directly (without xBNC): servers and TLS, the different
ways networks log you in, user modes, and the list of known networks. For xBNC see [XBNC.md](XBNC.md).

## Servers, ports and TLS

Each network has a list of servers (*Edit network → Servers*). xIRC tries them in order and rotates between
them when it reconnects.

- **SSL/TLS** encrypts the connection. The usual port is **6697**. The certificate is **always** verified
  (name and chain); this cannot be turned off.
- A server with a **self-signed** or otherwise unverifiable certificate is not accepted silently: xIRC stops
  and shows the certificate's SHA-256 fingerprint. If you trust it, xIRC pins that exact certificate for that
  server and port and refuses the connection if it ever changes. For a server signed by your own CA, add the CA
  in *Authentication → Extra trusted CA*.
- Without TLS (usually port **6667**) everything travels unencrypted, passwords included; xIRC warns you in the
  server window. Some networks still have no TLS at all (see the table below).
- If a server publishes an **STS** policy, xIRC remembers it and from then on uses TLS for that server even
  if the entry says otherwise.
- **IP protocol**: automatic (IPv6 and IPv4, whichever answers first), IPv4 only or IPv6 only.
- **Local address**: on a computer with several addresses you can choose the one to connect from (*Connection
  → Local address*). It is only used without a proxy.
- **Proxy**: SOCKS5 (the proxy resolves the server name; works with Tor) or HTTP CONNECT. TLS is still end to
  end with the IRC server.

The same can be typed: `/server irc.example.org +6697` (the `+` means TLS) connects to a saved network with
that server, or creates one with your nick, as in mIRC.

## Logging in

*Edit network → Authentication → Method*:

| Method | When to use it | What xIRC sends |
|---|---|---|
| None | No account, or a network without services | — |
| SASL PLAIN | Networks with SASL (Libera.Chat, OFTC, hackint, tilde.chat…). The best option where it exists: you are logged in before entering the network | `AUTHENTICATE PLAIN` during registration |
| SASL EXTERNAL | You registered a client certificate (CertFP) with the network | `AUTHENTICATE EXTERNAL` with the certificate given below |
| NickServ (IDENTIFY) | Networks with NickServ but without SASL | `PRIVMSG NickServ :IDENTIFY [account] password` after connecting |
| Services bot | Networks whose services are a bot with its own command: QuakeNet's **Q**, Undernet's **X**, GameSurge's **AuthServ** | `PRIVMSG <bot> :<message>` after connecting; in the message `{account}` and `{password}` are replaced |
| Undernet Login on Connect | Undernet: logs you in to X while connecting, before anyone can see your IP | The server password `<modes> <account> <password>`, for example `+x! account password` |

Notes:

- *Services bot* has ready-made examples: `Q@CServe.quakenet.org` with `AUTH {account} {password}`,
  `x@channels.undernet.org` with `LOGIN {account} {password}` and `AuthServ@Services.GameSurge.net` with
  `AUTH {account} {password}`. Use the bot's full address (`nick@server`), so nobody can impersonate it.
- In *Undernet Login on Connect*, the **LoC modes** say how to log in: `+x` hides your host, `!` means "do not
  connect if X is not available". `+x!` is the safest choice.
- *Server password* is a separate field, for servers that require `PASS` (private servers, other bouncers).
- With *Disconnect if SASL authentication fails*, xIRC leaves instead of connecting without being logged in.
- Passwords are kept in the system's secure store (GNOME Keyring, KWallet, Windows Credential Manager, macOS
  Keychain), never in the configuration file, and are hidden in logs and in the chat.

## On connect

*Edit network → Connection → On connect*:

- **User modes**: modes set as soon as the connection is ready, for example `+x` (hide your IP on networks
  that support it) or `+iw`.
- **Wait for the login (or the hidden IP) before joining channels**: xIRC holds the automatic joins until
  - the login is confirmed (numeric 900, or the services bot answers), when a login method that runs after
    connecting is chosen (NickServ, services bot), and
  - the network confirms the hidden host (numeric 396), when the user modes ask for `+x`.

  So your real address is not shown in channels, and channels that require an account let you in.
- **Maximum wait for the login**: if the confirmation does not arrive in that time (for example because the
  password is wrong), xIRC says so in the server window and joins the channels anyway. 0 means no wait.
- *Channels and commands* has the channels to join (`#channel key` for channels with a key) and the commands to
  run on connect (one per line, for example `/mode $nick +x`).

## Wrong passwords and bans

If the server rejects the server password (numeric 464) or bans you (465, K-line, G-line…), xIRC stops
reconnecting: retrying would not help and failed attempts can get your address blocked. Fix the settings and
connect again.

## Known networks

*Network list → Known network…* and the first-start assistant offer these networks with their settings already
filled in. The data was checked against each network's own pages in December 2026; networks change, so if a
server stops working, check the network's website.

| Network | Server | Port | TLS | Login | Notes |
|---|---|---|---|---|---|
| Libera.Chat | irc.libera.chat | 6697 | yes | SASL PLAIN | |
| OFTC | irc.oftc.net | 6697 | yes | NickServ | |
| Undernet | irc.undernet.org | 6667 | no | Login on Connect (X) | Undernet's server list offers ports 6660–6669 and 7000 and does not mention TLS. User modes `+x` |
| QuakeNet | irc.quakenet.org | 6667 | no | Q (`AUTH account password`) | QuakeNet has no TLS. User modes `+x` |
| DALnet | irc.dal.net | 6697 | yes | NickServ | |
| Rizon | irc.rizon.net | 6697 | yes | NickServ | |
| EFnet | irc.efnet.org | 6667 | no | — | EFnet lists 6697 for SSL, but its servers have used self-signed certificates: you can switch to 6697 with TLS and confirm the fingerprint |
| IRCnet | irc.ircnet.com | 6667 | no | — | No account services |
| EsperNet | irc.esper.net | 6697 | yes | NickServ | |
| Snoonet | irc.snoonet.org | 6697 | yes | NickServ | |
| hackint | irc.hackint.org | 6697 | yes | SASL PLAIN | |
| GameSurge | irc.gamesurge.net | 6667 | no | AuthServ (`AUTH account password`) | User modes `+x` |
| tilde.chat | irc.tilde.chat | 6697 | yes | SASL PLAIN | |
| IRC-Hispano | irc.irc-hispano.org | 6667 | no | NickServ | |

The login method of a known network is suggested in *Authentication*; it is only used once you choose it and
write your password. Nick registration from the assistant is offered only on networks with NickServ; on the
others (Undernet, QuakeNet, GameSurge) you register on the network's website.

Sources: [Libera.Chat](https://libera.chat/guides/connect), [Undernet servers](https://www.undernet.org/servers.php),
[Undernet Login on Connect](https://undernet.org/loc), [QuakeNet help](https://www.quakenet.org/help),
[DALnet SSL](https://www.dal.net/news/shownews.php?id=67), [EFnet](https://efnet.org/),
[IRCnet servers](https://www.ircnet.com/servers), [EsperNet FAQ](https://esper.net/faq.php),
[GameSurge new users](https://gamesurge.net/newuser/), [RFC 7194 (port 6697)](https://www.rfc-editor.org/rfc/rfc7194).
