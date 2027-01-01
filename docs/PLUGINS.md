# Plugins (Python, Lua and JavaScript)

**English** · [Español](es/PLUGINS.md)

xIRC can be extended with plugins written in **Python 3**, **Lua** or **JavaScript**. All three use the same
API and the same permissions, and are managed the same way. For simple aliases and events, see also the
[scripting language](SCRIPTING.md).

> **Security:** a Python plugin runs with your own permissions: it can read your files and your conversations
> and send messages on your behalf. Lua and JavaScript plugins cannot reach files, processes or the network
> (only what the API and their permissions give them). Only install plugins from sources you trust.

## Where they go

| System | Plugin folder |
|---|---|
| Linux | `~/.config/xirc/plugins/` |
| Windows | `%LOCALAPPDATA%\xirc\plugins\` |
| macOS | `~/Library/Application Support/xirc/plugins/` |
| Portable mode | `<folder>/config/plugins/` |

The `.py`, `.lua` and `.js` files of that folder are loaded at start-up (this can be turned off in
*Preferences → Advanced*). Files that start with `_` are ignored. They are also managed from *Tools → Plugins*
(Ctrl+Shift+X), where you can install a file or from the catalog, and load, unload and reload.

Commands: `/plugins`, `/load name|path`, `/unload name`, `/reload name`.

## Minimal structure

```python
__plugin_name__ = "Hello"
__plugin_version__ = "1.0"
__plugin_description__ = "Says hello"
__plugin_api__ = 1                       # API version it needs (optional, default 1)
__plugin_permissions__ = ["commands"]    # permissions it uses (optional, default all)

def setup(xirc):
    xirc.hook_command("hello", lambda ctx, args: ctx.reply(f"Hello, {args or 'world'}!"), help="/hello [name]")

def teardown():          # optional: called when the plugin is unloaded
    pass
```

## API version and permissions

xIRC offers **API 1**. If a plugin declares a higher `__plugin_api__`, it is not loaded and the reason is
shown.

If a plugin declares `__plugin_permissions__`, it can only use the functions of those permissions (the others
raise a clear error), and the plugins window shows the list. If it does not declare them, it has all of them
(compatibility).

| Permission | Allows |
|---|---|
| `read` | `hook_message` |
| `send` | `command`, `say` |
| `commands` | `hook_command` |
| `server` | `hook_server` |
| `timers` | `hook_timer` |

`print`, `networks`, `channels`, `users`, `nick`, `config` and `log` need no permission. Permissions help you
know what a plugin does, but they **are not a sandbox**: Python code still has your user permissions.

Do you only want aliases or to react to events? The [scripting language](SCRIPTING.md) is simpler.

## API (`xirc`, the object that `setup` receives)

### Hooks

| Method | Description |
|---|---|
| `hook_command(name, callback(ctx, args), help="")` | Creates `/name`. `ctx.network_id`, `ctx.buffer` (current channel/nick) and `ctx.reply(text)` (shows local text). It cannot replace built-in commands. |
| `hook_message(callback(msg))` | Called with every line about to be shown. Return `xirc.EAT` to hide it (it is not logged to disk either). |
| `hook_server(callback(raw), command=None)` | Every line received from the server (or only those of `command`, e.g. `"PRIVMSG"`). Observation only. |
| `hook_timer(seconds, callback, repeat=True)` | A timer. Returns a function that cancels it. It is canceled automatically when the plugin is unloaded. |

`msg` (`PluginMessage`): `network`, `network_id`, `buffer`, `kind` (`privmsg`, `action`, `notice`, `join`,
`part`, `quit`, `kick`, `nick`, `mode`, `topic`, `info`, `error`…), `nick`, `text`, `self_msg`, `highlight`,
`time`.

`raw` (`RawMessage`): `network`, `network_id`, `command`, `params` (tuple), `source`, `nick`, `tags`.

### Actions

| Method | Description |
|---|---|
| `command(network_id, "/text", buffer="")` | Runs a command as if you typed it in that window |
| `say(network_id, target, text)` | Sends a message |
| `print(network_id, buffer, text)` | Shows a local line |

### Information and data

| Method | Returns |
|---|---|
| `networks()` | list of `{"id", "name", "connected", "nick"}` |
| `channels(network_id)` | names of the channels you are in |
| `users(network_id, channel)` | list of `{"nick", "prefixes", "away", "account", "host"}` |
| `nick(network_id)` | your nick |
| `config` / `save_config()` | persistent dictionary (JSON in `plugins/data/<plugin>.json`) |
| `log(text)` | writes to the diagnostic log |

## Lua plugins

Lua 5.4/5.5 (the `lupa` package, included). The metadata goes in the global `plugin` table; the API is called
with a dot (`xirc.say(...)`). Lists and dictionaries arrive as Lua tables.

```lua
plugin = { name = "dice", version = "1.0", description = "Rolls a die",
           permissions = {"commands", "read", "send"} }

function setup(xirc)
  xirc.hook_command("dice", function(ctx, args)
    ctx.reply("🎲 " .. math.random(1, tonumber(args) or 6))
  end, "/dice [sides]")
  xirc.hook_message(function(msg)
    if msg.text == "!hello" then xirc.say(msg.network_id, msg.buffer, "Hello, " .. msg.nick .. "!") end
    -- return xirc.EAT to hide the line
  end)
end

function teardown() end
```

- No `os`, `io`, `debug`, `package`, `require`, `load`, `dofile`, `loadfile`, and no access to Python's
  internals.
- Each call is stopped if it uses more than 3 seconds of CPU, and memory is limited to 64 MB.
- `xirc.config()` returns a copy of the saved data; `xirc.save_config(table)` saves it.
- `print(...)` writes to the xIRC log.

## JavaScript plugins

ECMAScript of Qt's engine (QJSEngine), without access to files, the network or processes.

```js
var plugin = { name: "counter", version: "1.0", description: "Counts messages", permissions: ["commands", "read"] };

function setup(xirc) {
  var n = 0;
  xirc.hook_message(function (msg) { if (msg.kind === "privmsg") n++; });
  xirc.hook_command("counter", function (ctx, args) { ctx.reply(n + " messages"); }, "How many messages");
}
```

- `msg.time` arrives as ISO 8601 text. Return `xirc.EAT` from `hook_message` to hide a line.
- `xirc.hook_timer(seconds, function, repeat)` returns a number; `xirc.cancel_timer(n)` cancels it.
- `console.log(...)` writes to the xIRC log.
- **An infinite loop in JavaScript blocks xIRC** (the engine cannot be interrupted from outside while it
  runs): as with Python, keep functions short.

## Catalog

*Plugins → Catalog…* shows the plugins published in the configured catalog (*Preferences → Advanced → Plugin
catalog*; by default `https://raw.githubusercontent.com/x-bnc/xirc-plugins/main/index.json`). The language and
the permissions are shown before installing. xIRC only installs a file if:

- it is downloaded over HTTPS and is smaller than 1 MB;
- its sha256 matches the catalog's;
- it declares exactly the permissions the catalog shows.

### Updates

The catalog lives on GitHub, so plugins update from there too. A few seconds after xIRC starts (and with *Tools →
Check for updates…*) it looks for newer versions of the plugins you installed from the catalog:

- a new version that asks for **no new permission** is installed and reloaded by itself, with the same checks
  as above; the status bar says which plugins were updated. Turn it off in *Preferences → Advanced → Update the
  catalog plugins by themselves at start*;
- a new version that **asks for more permissions** is never installed by itself: the status bar tells you, and
  in *Plugins → Catalog…* its state is *Update available*. **Update all** shows what each plugin will be able to
  do before updating.

The `plugins-catalog/` folder of the source code is a catalog ready to publish, and `scripts/build_catalog.py`
generates its `index.json`. The index format is in
[`src/xirc/core/plugin_catalog.py`](../src/xirc/core/plugin_catalog.py).

## Rules

- Everything runs on the network thread: do not block (no `time.sleep`, no long downloads). Use `hook_timer`.
- Exceptions are caught and shown as errors; they do not close xIRC.
- Texts that are sent cannot contain line breaks (they are refused, as in commands).

## Included examples

In [`examples/plugins/`](../examples/plugins) (their messages are in Spanish; they are short and easy to adapt):

- `estadisticas.py` — `/top`: most active nicks of the channel.
- `respuesta_ausente.py` — `/ausente <message>`: automatic reply to private messages.
- `ocultar_bots.py` — `/bots add|del nick`: hides the messages of some nicks.
- `dados.lua` — `/dados [sides]` and `!dados` in channels (Lua).
- `contador.js` — `/contador`: messages per channel (JavaScript).

To try them: copy them to the plugin folder and type `/load estadisticas`.
