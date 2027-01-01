# Plugins (Python, Lua y JavaScript)

[English](../PLUGINS.md) · **Español**

xIRC puede ampliarse con plugins escritos en **Python 3**, **Lua** o **JavaScript**. Los tres usan la misma
API, los mismos permisos y se gestionan igual. Para alias y eventos sencillos, mira también el
[lenguaje de scripts](SCRIPTING.md).

> **Seguridad:** un plugin de Python se ejecuta con tus mismos permisos: puede leer tus archivos, tus
> conversaciones y enviar mensajes en tu nombre. Los de Lua y JavaScript no pueden acceder a archivos, procesos
> ni a la red (solo a lo que les da la API y sus permisos). Instala solo plugins de fuentes en las que confíes.

## Dónde van

| Sistema | Carpeta de plugins |
|---|---|
| Linux | `~/.config/xirc/plugins/` |
| Windows | `%LOCALAPPDATA%\xirc\plugins\` |
| macOS | `~/Library/Application Support/xirc/plugins/` |
| Modo portátil | `<carpeta>/config/plugins/` |

Los archivos `.py`, `.lua` y `.js` de esa carpeta se cargan al iniciar (se puede desactivar en
*Preferencias → Avanzado*). Los que empiezan por `_` se ignoran. También se gestionan desde *Herramientas → Plugins*
(Ctrl+Shift+X), donde puedes instalar un archivo o desde el catálogo, cargar, descargar y recargar.

Comandos: `/plugins`, `/load nombre|ruta`, `/unload nombre`, `/reload nombre`.

## Estructura mínima

```python
__plugin_name__ = "Hola"
__plugin_version__ = "1.0"
__plugin_description__ = "Saluda"
__plugin_api__ = 1                       # versión de la API que necesita (opcional, por defecto 1)
__plugin_permissions__ = ["commands"]    # permisos que usa (opcional, por defecto todos)

def setup(xirc):
    xirc.hook_command("hola", lambda ctx, args: ctx.reply(f"¡Hola, {args or 'mundo'}!"), help="/hola [nombre]")

def teardown():          # opcional: se llama al descargar el plugin
    pass
```

## Versión de la API y permisos

xIRC ofrece la **API 1**. Si un plugin declara `__plugin_api__` mayor, no se carga y se explica por qué.

Si un plugin declara `__plugin_permissions__`, solo puede usar las funciones de esos permisos (las demás lanzan
un error claro), y la ventana de plugins muestra la lista. Si no lo declara, tiene todos (compatibilidad).

| Permiso | Permite |
|---|---|
| `read` | `hook_message` |
| `send` | `command`, `say` |
| `commands` | `hook_command` |
| `server` | `hook_server` |
| `timers` | `hook_timer` |

`print`, `networks`, `channels`, `users`, `nick`, `config` y `log` no necesitan permiso. Los permisos ayudan a
saber qué hace un plugin, pero **no son un aislamiento**: el código Python sigue teniendo tus permisos de usuario.

¿Solo quieres alias o reaccionar a eventos? El [lenguaje de scripts](SCRIPTING.md) es más sencillo.

## API (`xirc`, el objeto que recibe `setup`)

### Ganchos

| Método | Descripción |
|---|---|
| `hook_command(nombre, callback(ctx, args), help="")` | Crea `/nombre`. `ctx.network_id`, `ctx.buffer` (canal/nick actual) y `ctx.reply(texto)` (muestra un texto local). No puede sustituir comandos integrados. |
| `hook_message(callback(msg))` | Se llama con cada línea que se va a mostrar. Devuelve `xirc.EAT` para ocultarla (tampoco se registra en disco). |
| `hook_server(callback(raw), command=None)` | Cada línea recibida del servidor (o solo las de `command`, p. ej. `"PRIVMSG"`). Solo observación. |
| `hook_timer(segundos, callback, repeat=True)` | Temporizador. Devuelve una función para cancelarlo. Se cancela solo al descargar el plugin. |

`msg` (`PluginMessage`): `network`, `network_id`, `buffer`, `kind` (`privmsg`, `action`, `notice`, `join`,
`part`, `quit`, `kick`, `nick`, `mode`, `topic`, `info`, `error`…), `nick`, `text`, `self_msg`, `highlight`, `time`.

`raw` (`RawMessage`): `network`, `network_id`, `command`, `params` (tupla), `source`, `nick`, `tags`.

### Acciones

| Método | Descripción |
|---|---|
| `command(network_id, "/texto", buffer="")` | Ejecuta un comando como si lo escribieras en esa ventana |
| `say(network_id, destino, texto)` | Envía un mensaje |
| `print(network_id, buffer, texto)` | Muestra una línea local |

### Información y datos

| Método | Devuelve |
|---|---|
| `networks()` | lista de `{"id", "name", "connected", "nick"}` |
| `channels(network_id)` | nombres de los canales en los que estás |
| `users(network_id, canal)` | lista de `{"nick", "prefixes", "away", "account", "host"}` |
| `nick(network_id)` | tu nick |
| `config` / `save_config()` | diccionario persistente (JSON en `plugins/data/<plugin>.json`) |
| `log(texto)` | escribe en el registro de diagnóstico |

## Plugins en Lua

Lua 5.4/5.5 (paquete `lupa`, incluido). Los metadatos van en la tabla global `plugin`; la API se llama con
punto (`xirc.say(...)`). Las listas y diccionarios llegan como tablas Lua.

```lua
plugin = { name = "dados", version = "1.0", description = "Tira un dado",
           permissions = {"commands", "read", "send"} }

function setup(xirc)
  xirc.hook_command("dados", function(ctx, args)
    ctx.reply("🎲 " .. math.random(1, tonumber(args) or 6))
  end, "/dados [caras]")
  xirc.hook_message(function(msg)
    if msg.text == "!hola" then xirc.say(msg.network_id, msg.buffer, "¡Hola, " .. msg.nick .. "!") end
    -- devuelve xirc.EAT para ocultar la línea
  end)
end

function teardown() end
```

- Sin `os`, `io`, `debug`, `package`, `require`, `load`, `dofile`, `loadfile` ni acceso al interior de Python.
- Cada llamada se detiene si pasa de 3 segundos de CPU, y la memoria está limitada a 64 MB.
- `xirc.config()` devuelve una copia de los datos guardados; `xirc.save_config(tabla)` los guarda.
- `print(...)` escribe en el registro de xIRC.

## Plugins en JavaScript

ECMAScript del motor de Qt (QJSEngine), sin acceso a archivos, red ni procesos.

```js
var plugin = { name: "contador", version: "1.0", description: "Cuenta mensajes", permissions: ["commands", "read"] };

function setup(xirc) {
  var n = 0;
  xirc.hook_message(function (msg) { if (msg.kind === "privmsg") n++; });
  xirc.hook_command("contador", function (ctx, args) { ctx.reply(n + " mensajes"); }, "Cuántos mensajes");
}
```

- `msg.time` llega como texto ISO 8601. Devuelve `xirc.EAT` desde `hook_message` para ocultar una línea.
- `xirc.hook_timer(segundos, función, repetir)` devuelve un número; `xirc.cancel_timer(n)` lo cancela.
- `console.log(...)` escribe en el registro de xIRC.
- **Un bucle infinito en JavaScript bloquea xIRC** (el motor no se puede interrumpir desde fuera mientras
  ejecuta): igual que en Python, mantén las funciones cortas.

## Catálogo

*Plugins → Catálogo…* muestra los plugins publicados en el catálogo configurado (*Preferencias → Avanzado →
Catálogo de plugins*; por defecto `https://raw.githubusercontent.com/x-bnc/xirc-plugins/main/index.json`).
Antes de instalar se muestran el lenguaje y los permisos. xIRC solo instala un archivo si:

- se descarga por HTTPS y mide menos de 1 MB;
- su sha256 coincide con el del catálogo;
- declara exactamente los permisos que muestra el catálogo.

### Actualizaciones

El catálogo está en GitHub, así que los plugins también se actualizan desde ahí. Unos segundos después de abrir
xIRC (y con *Herramientas → Buscar actualizaciones…*), xIRC busca versiones nuevas de los plugins que instalaste
desde el catálogo:

- una versión nueva que **no pide permisos nuevos** se instala y se recarga sola, con las mismas comprobaciones de
  arriba; la barra de estado dice qué plugins se han actualizado. Se desactiva en *Preferencias → Avanzado →
  Actualizar solos los plugins del catálogo al iniciar*;
- una versión nueva que **pide más permisos** nunca se instala sola: la barra de estado te avisa y, en
  *Plugins → Catálogo…*, su estado es *Actualización disponible*. **Actualizar todos** muestra qué podrá hacer
  cada plugin antes de actualizar.

La carpeta `plugins-catalog/` del código fuente es un catálogo listo para publicar, y
`scripts/build_catalog.py` genera su `index.json`. Formato del índice en
[`src/xirc/core/plugin_catalog.py`](../../src/xirc/core/plugin_catalog.py).

## Reglas

- Todo se ejecuta en el hilo de red: no bloquees (nada de `time.sleep` ni descargas largas). Usa `hook_timer`.
- Las excepciones se capturan y se muestran como error; no cierran xIRC.
- Los textos enviados no pueden contener saltos de línea (se rechazan, igual que en los comandos).

## Ejemplos incluidos

En [`examples/plugins/`](../../examples/plugins):

- `estadisticas.py` — `/top`: nicks más activos del canal.
- `respuesta_ausente.py` — `/ausente <mensaje>`: respuesta automática a los privados.
- `ocultar_bots.py` — `/bots add|del nick`: oculta los mensajes de ciertos nicks.
- `dados.lua` — `/dados [caras]` y `!dados` en los canales (Lua).
- `contador.js` — `/contador`: mensajes por canal (JavaScript).

Para probarlos: cópialos a la carpeta de plugins y escribe `/load estadisticas`.
