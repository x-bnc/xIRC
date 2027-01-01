# Frequently asked questions

**English** · [Español](FAQ.es.md)

**How do I connect xIRC to my xBNC?**
In the xBNC panel open *Networks → your network → Connect your IRC client* and copy the `/server` line (for example
`/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD`). In xIRC, *xBNC → My xBNC → Paste lines…*: paste it
(or one line per connection, as many as you have) with your password and press *Add*. Or simply type that `/server` line with
your password in any xIRC window. Details in [docs/XBNC.md](docs/XBNC.md).

**xBNC says "Say which network to use in the server password".**
Your account has several networks and the entry does not say which one. Edit the network and write it in
*Network* (the short name in the panel). One connection is one network: for two networks, two entries.

**xIRC stopped reconnecting to my xBNC.**
xBNC refused the login (wrong password, unknown network…) and xIRC stops so that xBNC does not block your address
after repeated failures. The reason is in the server window. Fix it and connect again.

**How do I open xIRC without the terminal?**
After `./install.sh` you have xIRC in the applications menu and an icon on the desktop (double-click). On
GNOME, if the desktop icon does not open: right-click → *Allow Launching*.

**How do I update xIRC?**
xIRC tells you when there is a new release; press **Install now**. It downloads the package of your system
(Windows installer or portable edition, macOS app, `.deb`, Linux executable or `install.sh`), checks its SHA-256 and
the maintainers' signature, and installs it. Your settings and history are kept. Plugins from the catalog update
themselves too, unless a new version asks for new permissions. Details in [INSTALL.md](INSTALL.md).

**How do I connect to a network?**
On the start page (the logo, or *xIRC → Home*), press *Connect to an IRC network*: choose a network from the
list, or *Other network* to type its address, write your nick and press *Connect*. Your saved networks are also
on the start page and in *xIRC → Network list* (Ctrl+S), each with its *Connect* button. *Known network…* adds a network
with checked settings (the list is in [Networks](docs/NETWORKS.md)). For any other network press *Add* and
give the server and port (TLS is usually 6697), or type `/server irc.example.org +6697`.

**How do I register my nick and log in automatically?**
Register the nick with the network's services (on most networks: `/msg NickServ REGISTER password email`). Then
edit the network → *Authentication* → *SASL PLAIN*, and write your account and password. SASL identifies you
before you join channels, so it is better than NickServ IDENTIFY. See [docs/NETWORKS.md](docs/NETWORKS.md).

**How do I log in on Undernet (X) or QuakeNet (Q)?**
Undernet: *Authentication → Undernet Login on Connect*, with your X account, password and the modes `+x!`
(it logs you in and hides your IP before anyone can see it). QuakeNet: *Services bot*, choose *QuakeNet — Q* in
*Examples…*, and write your account and password; with the user mode `+x`, xIRC waits for the hidden host
before joining channels.

**Where are my passwords kept?**
In the system's store (GNOME Keyring/KWallet, Windows Credential Manager, macOS Keychain). Never in
`config.json`. If your system has no store, xIRC warns you and only remembers them for the session.

**The server uses a self-signed certificate and xIRC does not connect. Can I turn verification off?**
No, but you do not need to: xIRC shows you the certificate's SHA-256 fingerprint. Compare it with the server's
(on xBNC: `sudo xbncd info`) and press *Trust this certificate*. From then on only that exact certificate is
accepted. You can also add the CA in *Edit network → Authentication → Extra trusted CA*.

**Why does xIRC connect to Undernet or QuakeNet without encryption?**
Those networks do not offer TLS. xIRC warns you in the server window; with Undernet's Login on Connect your
password still goes only to the server, and your IP is hidden.

**Why is there no STARTTLS?**
IRCv3 deprecated it because an attacker can prevent the upgrade to TLS. xIRC uses direct TLS and STS.

**How do I hide joins and parts in one channel?**
Right-click the channel in the left panel → *Hide joins/parts*. For every channel: *Preferences → Conversation*.

**How do I mute notifications for a channel?**
Right-click the channel → *Mute notifications*.

**How do I create my own command?**
`/alias greeting /me waves at $1` and then `/greeting pepe`. For aliases with blocks, conditions and events, open the
script editor (Alt+R). See [docs/SCRIPTING.md](docs/SCRIPTING.md).

**How do I ignore someone?**
`/ignore nick` (or with a mask and types: `/ignore *!*@host.example msg ctcp`). List them with `/ignore` and
remove them with `/unignore`.

**Can I use xIRC from a USB stick?**
Yes. On Windows, the portable edition (`xIRC-<version>-windows-portable.zip`) runs without installing and keeps
everything in the `xirc-data` folder next to it. On any system, `xirc --portable folder` keeps the settings and
logs in that folder.

**I use another IRC client. Do I have to type my networks again?**
No: *xIRC → Import from another IRC client…* reads its network list (`servlist.conf` or `servers.ini`) and brings
the networks you check, with their servers, nicks, autojoin channels and logins (passwords go to the system's
keychain), plus its one-line aliases. Networks you already have in xIRC are marked and left alone.

**Where are the messages that mention me?**
*Tools → Mentions* (Ctrl+Shift+H), or click the mentions count in the status bar: every message that mentions
you, from every network; a double click takes you to it.

**Where is my history? How do I find an old message?**
Everything is stored in `history.sqlite3` (data folder). *Tools → Search history* (Ctrl+Shift+F) searches every
network and exports the results. If you also want text files, turn on *Keep text logs* in Preferences (*Help →
Open logs folder*).

**How do I send a file?**
Right-click the nick → *Send file (DCC)…*, drop the file on the private window or use `/dcc send nick path`.
The progress appears in *Tools → DCC transfers* (Ctrl+Shift+D).

**DCC transfers do not connect.**
If you are behind a router, turn on *Preferences → DCC → Passive DCC*, or forward a port range on the router, put
it in *Minimum/maximum port* and give your public IP. At least one of the two sides must be able to receive
connections.

**Can I use xIRC with Tor or a proxy?**
Yes: *Edit network → Connection and proxy*, type SOCKS5, `127.0.0.1` port `9050` for Tor. The proxy resolves
the server name.

**Can I write scripts?**
Yes, of two kinds: scripts in xIRC's scripting language ([docs/SCRIPTING.md](docs/SCRIPTING.md)) and plugins in Python, Lua and
JavaScript ([docs/PLUGINS.md](docs/PLUGINS.md)).

**I prefer the classic look, one line per message with the time and a terminal font.**
*Preferences → Appearance → Message style → Classic*. The chat already uses the monospaced font by default.

**The text is too small (or too big). Can I change the font?**
*Preferences → Appearance*: *Chat size* (messages, server lines and the MOTD, 12 pt by default), *Interface
size* (menus and lists) and *Interface scale* (everything). For another font, untick *Use the system font* and
choose any installed font; *Header of grouped messages* changes the `[ nick ] - 13:19` line.

**How do I change the colors or the theme?**
*View → Theme*, or *View → Themes* (Ctrl+Shift+Y) to create your own and export it.

**How do I change the language?**
*Preferences → Appearance → Interface language* (English, Spanish, French, German, Portuguese or Italian),
then restart xIRC. On the first start xIRC uses the
system language.

**Are messages encrypted end to end?**
If you want: with FiSH (`/setkey #channel key` or `/keyx nick`), compatible with the FiSH of
other IRC clients and xBNC's `*crypt`. Read first what it protects and what it does not in [docs/ENCRYPTION.md](docs/ENCRYPTION.md).

**Can I protect the history stored on my computer?**
Yes: turn on the lock with a password and *Encrypt the history* in *Preferences → Security*.

**How do I see old messages of a channel?**
Scroll to the top of the conversation: xIRC loads earlier messages from your computer's history, 200 at a time.
To find something specific use Ctrl+Shift+F.

**Does it work with Arabic, Hebrew, Chinese or Japanese?**
Yes. Right-to-left messages keep their direction and punctuation, and the spell checker does not mark scripts
without a dictionary as errors.

**How do I remove the red underline from a word?**
Right-click it → *Add to the dictionary*. The spell checker is turned off or changes language in *Preferences →
Spelling*.

**How do I report a bug?**
Start with `xirc --debug`, reproduce the problem and attach the `xirc.log` file (passwords are already hidden).
Location: `~/.local/state/xirc/log/` on Linux, or the data folder in portable mode.
