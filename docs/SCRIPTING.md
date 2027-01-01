# Scripting in xIRC

**English** · [Español](es/SCRIPTING.md)

xIRC includes a scripting language with aliases, events, variables and identifiers, in the format IRC scripts
have used for years, so existing scripts often work with few changes.
Scripts are edited in **Tools → Script editor** (Alt+R) and applied with *Save and apply*, without restarting.

The files are in the `scripts` folder of the settings (`~/.config/xirc/scripts/` on Linux). Every `.xrc` and
`.mrc` file is loaded. The first one, `aliases.xrc`, has examples.

## Aliases

```
; one-line alias
/j join #$$1
/op mode $chan +o $$1

; alias with a block
alias greet {
  if ($1 == $null) { echo -a Usage: /greet nick | return }
  msg $chan Hello $1 $+ ! Welcome to $chan
}

; alias as an identifier: $sum(2,3) returns 5
alias sum { return $calc($1 + $2) }
```

- They are called like any command: `/greet ana`.
- An alias can have the name of a built-in command and replaces it. To call the original command use `!`:
  `/!join #channel`. Inside the alias itself, its own name always calls the built-in command.
- `alias -l name { … }` marks an alias as local (documentation only for now).

## Events

```
on *:TEXT:!time*:#:{ msg $chan It is $time }
on *:TEXT:*:?:{ echo -a Private message from $nick $+ : $1- }
on *:ACTION:*dances*:#:{ describe $chan dances too }
on *:JOIN:#xirc:{ if ($nick != $me) notice $nick Welcome to $chan }
on *:PART:#:{ echo $chan $nick left }
on *:KICK:#:{ if ($knick == $me) join $chan }
on *:NICK:{ echo -a $nick is now $newnick }
on *:QUIT:{ echo -a $nick quit ($1-) }
on *:INVITE:#:{ echo -a $nick invites you to $chan }
on *:TOPIC:#:{ echo $chan new topic: $1- }
on *:CONNECT:{ join #xirc }
on *:DISCONNECT:{ echo -s disconnected }
on *:START:{ echo -s xIRC has started }
```

Format: `on <level>:<EVENT>:<text>:<target>:<commands>`.

| Part | Values |
|---|---|
| level | `*` (user levels are not used) |
| text | Only in TEXT/ACTION/NOTICE: a pattern with `*` and `?`, case-insensitive; messages are compared without colors |
| target | `#` any channel, `?` private chats, `*` everything, `#channel` or `#a,#b` |

Events do not fire for your own messages. `$1-` holds the text of the message (or the reason in
PART/KICK/QUIT).

## Statements

| Statement | Example |
|---|---|
| `if` / `elseif` / `else` | `if ($1 isnum 1-10) { … } elseif ($1 == x) { … } else { … }` |
| `while` | `while (%i <= 5) { … }` |
| `var` (local) | `var %n = $1, %total = 0` |
| `set` / `unset` (global, saved to disk) | `set %visits 10` · `unset %temp*` |
| `inc` / `dec` | `inc %visits` · `dec %lives 2` |
| `return [value]` | Ends the alias (and returns the value when it is used as an identifier) |
| `halt` | Stops the script |
| `echo [-a|-s|#channel] text` | Shows local text (`-a` active window, `-s` server window) |
| `timer[name] repetitions seconds command` | `timerreminder 3 60 msg #c hello` (0 repetitions = forever); `timerreminder off`; `timers off` |
| `noop` | Evaluates without doing anything |
| any command | `msg`, `notice`, `describe`, `join`, `part`, `mode`, `kick`, `topic`, `raw`… (with or without `/`) |

Statements are separated by line breaks or by ` | `. A leading dot (`.msg`) is accepted for compatibility.

## Conditions

`==` and `!=` (case-insensitive), `===` (case-sensitive), `<` `>` `<=` `>=` (numbers or text), `isin`,
`isincs`, `iswm` (wildcards), `isnum [a-b]`, `isletter`, `ison`, `isop`, `isvoice` and their negations
(`!isin`…), `&&`, `||`, `!` and brackets. A value is false only if it is empty, `0`, `$false` or `$null`.

## Identifiers

| Identifier | Value |
|---|---|
| `$1` … `$N`, `$2-`, `$1-3`, `$0`, `$*` | Parameters (`$0` = how many there are) |
| `$$1` | Like `$1`, but stops the alias if it is missing |
| `$nick`, `$address`, `$fulladdress`, `$host` | Who caused the event |
| `$chan`, `$target`, `$active` | Channel / target / current window |
| `$knick`, `$newnick` | In KICK and NICK |
| `$me`, `$network`, `$server`, `$status`, `$lag` | Your connection |
| `$time`, `$date`, `$ctime`, `$ticks`, `$timestamp`, `$duration(s)` | Date and time |
| `$calc(expr)`, `$int`, `$abs`, `$round(n,d)`, `$sqrt`, `$rand(a,b)` | Numbers |
| `$len`, `$upper`, `$lower`, `$left(t,n)`, `$right(t,n)`, `$mid(t,i,n)`, `$pos(t,s)`, `$str(t,n)` | Text |
| `$replace(t,a,b,…)`, `$remove(t,a,…)`, `$strip(t)` | Replace, remove, remove colors |
| `$gettok(t,n,c)`, `$numtok(t,c)`, `$addtok`, `$deltok`, `$istok`, `$findtok` | Tokens (`c` = ASCII code of the separator, e.g. 32 space, 44 comma, 46 dot) |
| `$iif(cond,yes,no)` | Conditional |
| `$chr(n)`, `$asc(c)` | Characters |
| `$nick(#channel,N)` / `$nick(#channel,0)` | N-th user of the channel / how many there are |
| `$chan(N)` / `$chan(0)` / `$chan(N).topic` | Your channels |
| `$ison(nick,#c)`, `$isop(nick,#c)`, `$isvoice(nick,#c)` | `$true`/`$false` |
| `$var(%x)`, `$isnum(x)`, `$version`, `$null`, `$true`, `$false` | Miscellaneous |
| `$myalias(a,b)` | Calls one of your aliases and uses what it gives with `return` |

`$+` joins what is on both sides: `[ $+ $nick $+ ]` → `[ana]`.

## Limits and safety

- Each event or alias can run up to 200,000 operations; infinite loops are stopped with an error.
- Alias nesting is limited to 40 levels.
- `$calc` only does arithmetic (it never runs code).
- Messages sent by a script go through the same flood control as yours.
- Errors are shown in the corresponding window with the file and the line.

## What is not available

Not available yet: user levels, custom windows (`@window`), dialogs, sockets, `$read`/`write` to files,
hash tables and `goto`. For tasks that need them, use a [Python plugin](PLUGINS.md).

## One-line aliases in Preferences

*Preferences → Aliases* still accepts the simple `name = expansion` format (with `$1`, `$1-`, `$*`, `$nick`,
`$chan`); internally they run on the same engine.
