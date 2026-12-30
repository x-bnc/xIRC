# xIRC command reference

**English** · [Español](es/COMMANDS.md)

Generated with `python scripts/gen_command_docs.py` from the code.

Type commands in the input box. Text that does not start with `/` is sent as a message to the current window. To send a message that starts with `/`, type `//text`.

Commands that xIRC does not know are sent to the server as they are (for example `/stats u`).

| Command | Usage | Description | Needs a connection |
|---|---|---|---|
| `/alias` | `/alias [name [expansion]]` | Creates or lists aliases ($1 $2 $1- $* $nick $chan) | no |
| `/ame` | `/ame action` | Sends an action to every channel of the network | yes |
| `/amsg` | `/amsg text` | Sends a message to every channel of the network | yes |
| `/away` | `/away [reason]` | Marks you as away | yes |
| `/back` | `/back` | Removes the away status | yes |
| `/ban` | `/ban [#channel] nick\|mask` | Bans a user (by host if it is known) | yes |
| `/banlist` | `/banlist [#channel]` | Shows the channel's ban list | yes |
| `/clear` | `/clear` | Clears the current window | no |
| `/close` | `/close` | Closes the current window | no |
| `/cs` | `/cs text` | Talks to ChanServ | yes |
| `/ctcp` | `/ctcp nick COMMAND [args]` | Sends a CTCP request | yes |
| `/cycle` | `/cycle [#channel]` | Leaves and joins the channel again | yes |
| `/dcc` | `/dcc send nick file \| chat nick \| get nick \| reject nick \| close n \| list` | File transfers and direct chat (DCC) | no |
| `/dehop` | `/dehop nick [nick…]` | Removes half-op (-h) | yes |
| `/delkey` | `/delkey [#channel\|nick]` | Turns off FiSH encryption and deletes the key | no |
| `/deop` | `/deop nick [nick…]` | Removes operator (-o) | yes |
| `/devoice` | `/devoice nick [nick…]` | Removes voice (-v) | yes |
| `/disconnect` | `/disconnect` | Disconnects from the current network | no |
| `/echo` | `/echo text` | Shows text locally (useful in aliases) | no |
| `/help` | `/help [command]` | Shows the help of the commands | no |
| `/history` | `/history [n]` | Asks the server for recent history (draft/chathistory) | yes |
| `/hop` | `/hop nick [nick…]` | Gives half-op (+h) | yes |
| `/hs` | `/hs text` | Talks to HostServ | yes |
| `/ignore` | `/ignore [mask [types]]` | Ignores a user (types: all msg notice ctcp invite joinpart) | no |
| `/invite` | `/invite nick [#channel]` | Invites a user to a channel | yes |
| `/join` | `/join #channel[,#other] [key[,key]]` | Joins one or more channels | yes |
| `/key` | `/key [#channel\|nick]` | Shows whether a conversation is FiSH-encrypted (and the key fingerprint) | no |
| `/keyx` | `/keyx [nick] [ecb]` | Exchanges a FiSH key with a nick (DH1080); CBC by default | yes |
| `/kick` | `/kick [#channel] nick [reason]` | Kicks a user from the channel | yes |
| `/kickban` | `/kickban [#channel] nick [reason]` | Bans and kicks a user | yes |
| `/lagcheck` | `/lagcheck` | Measures the latency to the server | yes |
| `/list` | `/list [filter]` | Opens the server's channel list | yes |
| `/load` | `/load name\|path.py` | Loads a Python plugin | no |
| `/me` | `/me action` | Sends an action (CTCP ACTION) | no |
| `/mode` | `/mode [target] modes [args]` | Shows or changes modes | yes |
| `/monitor` | `/monitor +nick \| -nick \| list \| clear` | Watches when users connect (MONITOR) | yes |
| `/ms` | `/ms text` | Talks to MemoServ | yes |
| `/msg` | `/msg target[,target2] text` | Sends a message to one or more recipients | yes |
| `/names` | `/names [#channel]` | Lists the users of a channel | yes |
| `/nick` | `/nick new_nick` | Changes your nick | yes |
| `/notice` | `/notice target text` | Sends a NOTICE | yes |
| `/ns` | `/ns text` | Talks to NickServ | yes |
| `/op` | `/op nick [nick…]` | Gives operator (+o) | yes |
| `/part` | `/part [#channel] [reason]` | Leaves a channel | yes |
| `/ping` | `/ping nick` | Measures the latency to a user (CTCP PING) | yes |
| `/plugins` | `/plugins` | Lists the loaded and available plugins | no |
| `/query` | `/query nick [text]` | Opens a private conversation | yes |
| `/quit` | `/quit [message]` | Disconnects from the network | no |
| `/raw` | `/raw LINE` | Sends a line to the server as it is | yes |
| `/reconnect` | `/reconnect` | Reconnects the current network | no |
| `/reload` | `/reload name` | Reloads a plugin | no |
| `/script` | `/script reload \| list \| vars` | Manages the mIRC-style scripts (Alt+R opens the editor) | no |
| `/server` | `/server [-m] [server [+]port [password]]` | Without arguments it reconnects the current network. With a server it connects as in mIRC: + before the port turns on TLS, and a password user/network@device:password enters that xBNC network | no |
| `/setkey` | `/setkey [#channel\|nick] [cbc:\|ecb:]key` | Turns on FiSH encryption with a shared key (CBC if no mode is given) | no |
| `/topic` | `/topic [#channel] [new topic]` | Shows or changes the channel topic | yes |
| `/umode` | `/umode modes` | Changes your user modes | yes |
| `/unalias` | `/unalias name` | Removes an alias | no |
| `/unban` | `/unban [#channel] mask` | Removes a ban | yes |
| `/unignore` | `/unignore mask` | Stops ignoring | no |
| `/unload` | `/unload name` | Unloads a plugin | no |
| `/version` | `/version nick` | Asks which client a user uses (CTCP VERSION) | yes |
| `/voice` | `/voice nick [nick…]` | Gives voice (+v) | yes |
| `/who` | `/who mask\|#channel` | WHO query | yes |
| `/whois` | `/whois nick` | Information about a user | yes |
| `/whowas` | `/whowas nick` | Information about a user who has already left | yes |

## Built-in alternative names

| Alternative | Same as |
|---|---|
| `/connect` | `/server` |
| `/exit` | `/quit` |
| `/j` | `/join` |
| `/kb` | `/kickban` |
| `/leave` | `/part` |
| `/msgs` | `/msg` |
| `/quote` | `/raw` |
| `/w` | `/whois` |

## Predefined user aliases

Change them in *Preferences → Aliases* or with `/alias` and `/unalias`.

| Alias | Expansion |
|---|---|
| `/j` | `/join $*` |
| `/q` | `/query $*` |
| `/slap` | `/me slaps $1 around a bit with a large trout` |
| `/wi` | `/whois $1` |

### Variables in aliases

| Variable | Meaning |
|---|---|
| `$1` … `$9` | The n-th argument |
| `$2-` | From argument 2 to the end |
| `$*` | All the arguments |
| `$nick` | Your current nick |
| `$chan` | Current channel or private chat |

An alias can run several commands separated by a line break (in Preferences it is written as `\n`). Aliases can be nested up to 5 levels.

## Connecting with `/server`, as in mIRC

| Line | What it does |
|---|---|
| `/server` | Reconnects the current network |
| `/server irc.example.org +6697` | Connects with TLS (the `+` before the port) to a saved network with that server, or creates one with your nick |
| `/server irc.example.org 6667` | Connects without encryption (no `+`) |
| `/server bnc.example.com +6697 alice/ExampleNet@xirc:PASSWORD` | Enters the *ExampleNet* network of the xBNC account *alice* as the device *xirc* — the line the xBNC panel gives you |
| `/server host +6697 password` | Any other server password (PASS) |

The password is kept in the system's secure store, never in the configuration file.

## Ignore types (`/ignore mask types`)

`all`, `msg`, `notice`, `ctcp`, `invite`, `joinpart`. The mask accepts `*` and `?` (`nick!user@host`). If you give only the nick of someone xIRC has seen, it ignores their host (`*!*@host`).

## Keyboard shortcuts in the input box

| Key | Action |
|---|---|
| Tab | Complete a nick, channel or command (repeat to cycle) |
| ↑ / ↓ | History of what you typed |
| Ctrl+B / Ctrl+I / Ctrl+U | Bold / italic / underline |
| Ctrl+K | IRC color code (add the number, e.g. `04`) |
| Ctrl+O | Remove formatting |
| Alt+1 … Alt+9 | Go to window n |
