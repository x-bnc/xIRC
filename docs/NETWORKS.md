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
that server, or creates one with your nick.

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

*Network list → Known network…* and the connection assistant offer these 75 networks, in alphabetical order, with
their settings already filled in. The best known ones (Libera.Chat, OFTC, Undernet, QuakeNet, DALnet, Rizon, EFnet,
IRCnet, EsperNet, Snoonet, hackint, GameSurge, tilde.chat and IRC-Hispano) were checked against each network's
own pages in December 2026; the others come from a widely used list of IRC networks, with TLS where that list
turns it on. Networks change: if a server stops working, check the network's website. Where a network still
sends text in an older encoding, xIRC reads it with the one given in *Notes*.

| Network | Server | Port | TLS | Login | Notes |
|---|---|---|---|---|---|
| 2600net | irc.2600.net | 6667 | no | — |  |
| AfterNET | irc.afternet.org | 6697 | yes | SASL PLAIN |  |
| Aitvaras | irc.data.lt | 6668 | yes | — | More servers: irc.omicron.lt, irc.vub.lt |
| Anthrochat | irc.anthrochat.net | 6697 | yes | — |  |
| ARCNet | arcnet-irc.org | 6667 | no | — |  |
| AustNet | irc.austnet.org | 6667 | no | — |  |
| AzzurraNet | irc.azzurra.org | 6667 | no | — |  |
| Canternet | irc.canternet.org | 6697 | yes | SASL PLAIN |  |
| Chat4all | irc.chat4all.org | 6697 | yes | — |  |
| ChatJunkies | irc.chatjunkies.org | 6667 | no | — |  |
| chatpat | irc.unibg.net | 6667 | no | NickServ | Text in Cyrillic (Windows-1251). More servers: irc.chatpat.bg |
| ChatSpike | irc.chatspike.net | 6667 | no | SASL PLAIN |  |
| DaIRC | irc.dairc.net | 6667 | no | — |  |
| DALnet | irc.dal.net | 6697 | yes | NickServ |  |
| Dark-Tou-Net | irc.d-t-net.de | 6667 | no | — |  |
| DarkMyst | irc.darkmyst.org | 6697 | yes | SASL PLAIN |  |
| darkscience | irc.darkscience.net | 6697 | yes | SASL PLAIN | More servers: irc.drk.sc, irc.darkscience.ws |
| DigitalIRC | irc.digitalirc.org | 6697 | yes | SASL PLAIN |  |
| DosersNET | irc.dosers.net | 6697 | yes | SASL PLAIN |  |
| EFnet | irc.efnet.org | 6667 | no | — | EFnet lists 6697 for SSL, but its servers have used self-signed certificates: you can switch to 6697 with TLS and confirm the fingerprint |
| EnterTheGame | irc.enterthegame.com | 6667 | no | — |  |
| EntropyNet | irc.entropynet.net | 6697 | yes | SASL PLAIN |  |
| EsperNet | irc.esper.net | 6697 | yes | NickServ |  |
| EUIrc | irc.euirc.net | 6667 | no | — |  |
| EuropNet | irc.europnet.org | 6667 | no | — |  |
| FDFNet | irc.fdfnet.net | 6667 | no | — |  |
| GameSurge | irc.gamesurge.net | 6667 | no | AuthServ (`AUTH account password`) | User modes `+x` |
| GeekShed | irc.geekshed.net | 6697 | yes | — |  |
| German-Elite | irc.german-elite.net | 6667 | no | — | Text in Western European (Windows-1252) |
| GIMPNet | irc.gimp.org | 6667 | no | — | More servers: irc.gnome.org |
| GlobalGamers | irc.globalgamers.net | 6660 | yes | — |  |
| hackint | irc.hackint.org | 6697 | yes | SASL PLAIN |  |
| Hashmark | irc.hashmark.net | 6667 | no | — |  |
| ICQ-Chat | irc.icq-chat.com | 6697 | yes | SASL PLAIN |  |
| Interlinked | irc.interlinked.me | 6697 | yes | SASL PLAIN |  |
| IRC-Hispano | irc.irc-hispano.org | 6667 | no | NickServ |  |
| Irc-Nerds | irc.irc-nerds.net | 6697 | yes | SASL PLAIN |  |
| IRC4Fun | irc.irc4fun.net | 6697 | yes | SASL PLAIN |  |
| IRCnet | irc.ircnet.com | 6667 | no | — | No account services |
| IRCtoo | irc.irctoo.net | 6667 | no | — |  |
| Keyboard-Failure | irc.kbfail.net | 6667 | no | — |  |
| Libera.Chat | irc.libera.chat | 6697 | yes | SASL PLAIN |  |
| LibertaCasa | irc.liberta.casa | 6697 | yes | SASL PLAIN |  |
| LibraIRC | irc.librairc.net | 6667 | no | — |  |
| LinkNet | irc.link-net.org | 7000 | yes | — |  |
| MindForge | irc.mindforge.org | 6667 | no | SASL PLAIN |  |
| MIXXnet | irc.mixxnet.net | 6667 | no | — |  |
| Oceanius | irc.oceanius.com | 6667 | no | SASL PLAIN |  |
| OFTC | irc.oftc.net | 6697 | yes | NickServ |  |
| OtherNet | irc.othernet.org | 6667 | no | — |  |
| OzOrg | irc.oz.org | 6667 | no | — |  |
| PIK | irc.krstarica.com | 6667 | no | — |  |
| pirc.pl | irc.pirc.pl | 6697 | yes | — |  |
| PTNet | irc.ptnet.org | 6667 | no | — | More servers: uevora.ptnet.org, claranet.ptnet.org, sonaquela.ptnet.org, uc.ptnet.org, ipg.ptnet.org |
| QuakeNet | irc.quakenet.org | 6667 | no | Q (`AUTH account password`) | QuakeNet has no TLS. User modes `+x` |
| Rizon | irc.rizon.net | 6697 | yes | NickServ |  |
| RusNet | irc.tomsk.net | 6667 | no | — | Text in Cyrillic (KOI8-R). More servers: irc.run.net, irc.ru, irc.lucky.net |
| Serenity-IRC | irc.serenity-irc.net | 6667 | no | — |  |
| SimosNap | irc.simosnap.com | 6697 | yes | SASL PLAIN |  |
| SlashNET | irc.slashnet.org | 6667 | no | — |  |
| Snoonet | irc.snoonet.org | 6697 | yes | NickServ |  |
| Sohbet.Net | irc.sohbet.net | 6667 | no | — | Text in Turkish (Windows-1254) |
| SorceryNet | irc.sorcery.net | 6667 | no | SASL PLAIN |  |
| SpotChat | irc.spotchat.org | 6697 | yes | SASL PLAIN |  |
| Station51 | irc.station51.net | 6667 | no | — |  |
| StormBit | irc.stormbit.net | 6697 | yes | SASL PLAIN |  |
| SwiftIRC | irc.swiftirc.net | 6667 | no | — |  |
| synIRC | irc.synirc.net | 6667 | no | — |  |
| TechNet | irc.technet.chat | 6697 | yes | SASL PLAIN |  |
| Techtronix | irc.techtronix.net | 6697 | yes | SASL PLAIN |  |
| tilde.chat | irc.tilde.chat | 6697 | yes | SASL PLAIN |  |
| TripSit | irc.tripsit.me | 6697 | yes | SASL PLAIN | More servers: newirc.tripsit.me, coconut.tripsit.me, innsbruck.tripsit.me |
| TURLINet | irc.servx.org | 6697 | yes | — | More servers: i.valware.uk |
| Undernet | irc.undernet.org | 6667 | no | Login on Connect (X) | Undernet's server list offers ports 6660–6669 and 7000 and does not mention TLS. User modes `+x` |
| Xertion | irc.xertion.org | 6697 | yes | SASL PLAIN |  |

The login method of a known network is suggested in *Authentication*; it is only used once you choose it and
write your password. Nick registration from the assistant is offered only on networks with NickServ; on the
others (Undernet, QuakeNet, GameSurge) you register on the network's website.

Sources: [Libera.Chat](https://libera.chat/guides/connect), [Undernet servers](https://www.undernet.org/servers.php),
[Undernet Login on Connect](https://undernet.org/loc), [QuakeNet help](https://www.quakenet.org/help),
[DALnet SSL](https://www.dal.net/news/shownews.php?id=67), [EFnet](https://efnet.org/),
[IRCnet servers](https://www.ircnet.com/servers), [EsperNet FAQ](https://esper.net/faq.php),
[GameSurge new users](https://gamesurge.net/newuser/), [RFC 7194 (port 6697)](https://www.rfc-editor.org/rfc/rfc7194).
