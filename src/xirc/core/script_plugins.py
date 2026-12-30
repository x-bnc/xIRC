"""Plugins written in Lua (``.lua``, via lupa) or JavaScript (``.js``, via Qt's QJSEngine).

Both use the same API, permissions and lifecycle as Python plugins (see plugins.py): the
adapters below look like a Python plugin module to PluginHost (``setup(xirc)``, ``teardown()``
and the ``__plugin_*__`` metadata) and translate calls in both directions.

A script declares its metadata in a global table/object called ``plugin``::

    -- Lua                                    // JavaScript
    plugin = {                                var plugin = {
      name = "saludo", version = "1.0",         name: "saludo", version: "1.0",
      description = "Responde a !hola",         description: "Responde a !hola",
      permissions = {"read", "send"},           permissions: ["read", "send"],
    }                                         };
    function setup(xirc) ... end              function setup(xirc) { ... }
    function teardown() ... end               function teardown() { ... }

Isolation: JavaScript runs in a bare ECMAScript engine (no files, network or processes). Lua runs
without the os, io, debug, package, require, dofile, loadfile and load functions, with a memory
limit, cannot reach Python internals (attributes starting with "_" are refused), and every call is
stopped after CALL_LIMIT seconds of CPU time. A JavaScript call cannot be stopped from outside
(PySide keeps the interpreter lock while the engine runs), so an endless loop in a JavaScript plugin
freezes xIRC, exactly as it would in a Python plugin. Python plugins are not isolated.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable
from ..i18n import _

CALL_LIMIT = 3.0              # CPU seconds a Lua call may run before it is stopped
LUA_MEMORY = 64 * 1024 * 1024
LUA_BLOCKED = ("os", "io", "debug", "package", "require", "dofile", "loadfile", "load", "loadstring",
               "collectgarbage", "python")


class ScriptPluginError(Exception):
    pass


def lua_available() -> bool:
    try:
        import lupa  # noqa: F401
        return True
    except ImportError:
        return False


def js_available() -> bool:
    try:
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtQml import QJSEngine  # noqa: F401
        return QCoreApplication.instance() is not None
    except ImportError:
        return False


# ----------------------------------------------------------------------------- Lua
def _attr_filter(obj, name, is_setting):
    if not isinstance(name, str) or name.startswith("_") or is_setting:
        raise AttributeError(_("acceso no permitido desde un plugin Lua"))
    return name


class LuaPluginModule:
    """Looks like a Python plugin module; runs a Lua script."""

    def __init__(self, path: Path):
        try:
            from lupa import LuaError, LuaRuntime
        except ImportError as exc:
            raise ScriptPluginError(_("Los plugins Lua necesitan el paquete «lupa» (pip install lupa)")) from exc
        self.LuaError = LuaError
        try:
            self.lua = LuaRuntime(register_eval=False, register_builtins=False, unpack_returned_tuples=True,
                                  attribute_filter=_attr_filter, max_memory=LUA_MEMORY)
        except TypeError:       # older lupa without max_memory / register_builtins
            self.lua = LuaRuntime(register_eval=False, unpack_returned_tuples=True, attribute_filter=_attr_filter)
        g = self.lua.globals()
        # time guard written in Lua itself (a debug hook): it works while Lua runs, without Python
        self._guard = self.lua.execute("""
            local sethook, clock, pcall, error, unpack = debug.sethook, os.clock, pcall, error, table.unpack
            return function(limit, f, ...)
              local deadline = clock() + limit
              sethook(function()
                if clock() > deadline then sethook(); error("__xirc_timeout__", 2) end
              end, "", 10000)
              local r = table.pack(pcall(f, ...))
              sethook()
              if not r[1] then error(r[2], 0) end
              return unpack(r, 2, r.n)
            end""")
        for name in LUA_BLOCKED:
            g[name] = None
        self.api = None
        g["print"] = lambda *a: self.api and self.api.log(" ".join(str(x) for x in a))
        self.name = path.name
        try:
            chunk = self.lua.compile(path.read_text(encoding="utf-8"))
            self.call(chunk)
        except (self.LuaError, UnicodeDecodeError) as exc:
            raise ScriptPluginError(_('Error en {name}: {exc}').format(name=path.name, exc=exc)) from exc
        meta = g["plugin"]
        self.__plugin_name__ = str(self._get(meta, "name") or path.stem)
        self.__plugin_version__ = str(self._get(meta, "version") or "")
        self.__plugin_description__ = str(self._get(meta, "description") or "")
        perms = self._get(meta, "permissions")
        if perms is not None:
            self.__plugin_permissions__ = [str(v) for v in self.to_py(perms)]
        api = self._get(meta, "api")
        if api is not None:
            self.__plugin_api__ = int(api)
        if g["setup"] is None:
            raise ScriptPluginError(_('{name} no define la función setup(xirc)').format(name=path.name))

    def call(self, fn, *args):
        """Call a Lua function with the CPU time limit."""
        try:
            return self._guard(CALL_LIMIT, fn, *args)
        except self.LuaError as exc:
            if "__xirc_timeout__" in str(exc):
                raise ScriptPluginError(_('{name}: tardó más de {CALL_LIMIT:g} s y se detuvo').format(name=self.name, CALL_LIMIT=CALL_LIMIT)) from exc
            raise

    @staticmethod
    def _get(table, key):
        try:
            return table[key] if table is not None else None
        except (TypeError, KeyError):
            return None

    def to_py(self, value: Any) -> Any:
        from lupa import lua_type
        if lua_type(value) != "table":
            return value
        keys = list(value.keys())
        if keys and all(isinstance(k, int) for k in keys) and sorted(keys) == list(range(1, len(keys) + 1)):
            return [self.to_py(value[k]) for k in sorted(keys)]
        return {str(k): self.to_py(value[k]) for k in keys}

    def to_lua(self, value: Any) -> Any:
        if isinstance(value, dict):
            return self.lua.table_from({k: self.to_lua(v) for k, v in value.items()})
        if isinstance(value, (list, tuple)):
            return self.lua.table_from([self.to_lua(v) for v in value])
        return value

    def setup(self, api) -> None:
        self.api = api
        self.call(self.lua.globals()["setup"], LuaAPI(self, api))

    def teardown(self) -> None:
        fn = self.lua.globals()["teardown"]
        if fn is not None:
            self.call(fn)


class LuaAPI:
    """The ``xirc`` object a Lua plugin receives (call with a dot: xirc.say(...))."""

    def __init__(self, mod: LuaPluginModule, api):
        self._m = mod
        self._a = api
        self.EAT = api.EAT
        self.API_VERSION = api.API_VERSION

    def hook_command(self, name, fn, help=""):
        self._a.hook_command(str(name), lambda ctx, args: self._m.call(fn, ctx, args), str(help or ""))

    def hook_message(self, fn):
        self._a.hook_message(lambda msg: self._m.call(fn, msg))

    def hook_server(self, fn, command=None):
        self._a.hook_server(lambda raw: self._m.call(fn, raw), str(command) if command else None)

    def hook_timer(self, seconds, fn, repeat=True):
        return self._a.hook_timer(float(seconds), lambda: self._m.call(fn), bool(repeat))

    def command(self, network_id, text, buffer=""):
        self._a.command(str(network_id), str(text), str(buffer or ""))

    def say(self, network_id, target, text):
        self._a.say(str(network_id), str(target), str(text))

    def print(self, network_id, buffer, text):
        self._a.print(str(network_id), str(buffer or ""), str(text))

    def networks(self):
        return self._m.to_lua(self._a.networks())

    def channels(self, network_id):
        return self._m.to_lua(self._a.channels(str(network_id)))

    def users(self, network_id, channel):
        return self._m.to_lua(self._a.users(str(network_id), str(channel)))

    def nick(self, network_id):
        return self._a.nick(str(network_id))

    def config(self):
        return self._m.to_lua(self._a.config)

    def save_config(self, table=None):
        if table is not None:
            data = self._m.to_py(table)
            self._a.config.clear()
            if isinstance(data, dict):
                self._a.config.update(data)
        self._a.save_config()

    def log(self, text):
        self._a.log(str(text))


# ----------------------------------------------------------------------------- JavaScript
def _js_classes():
    from PySide6.QtCore import QObject, Slot
    from PySide6.QtQml import QJSValue

    class JsBridge(QObject):
        """The ``xirc`` object a JavaScript plugin receives."""

        def __init__(self, mod: "JsPluginModule", api):
            super().__init__()
            self.m = mod
            self.a = api

        @Slot(str, QJSValue)
        @Slot(str, QJSValue, str)
        def hook_command(self, name, fn, help=""):
            self.a.hook_command(name, lambda ctx, args: self.m.call(fn, self.m.ctx_value(ctx), args), help)

        @Slot(QJSValue)
        def hook_message(self, fn):
            def hook(msg):
                r = self.m.call(fn, self.m.obj(msg.__dict__ if hasattr(msg, "__dict__") else _fields(msg)))
                return self.a.EAT if (r is not None and r.isString() and r.toString() == EAT_TOKEN) else None
            self.a.hook_message(hook)

        @Slot(QJSValue)
        @Slot(QJSValue, str)
        def hook_server(self, fn, command=""):
            self.a.hook_server(lambda raw: self.m.call(fn, self.m.obj(_fields(raw))), command or None)

        @Slot(float, QJSValue, result=int)
        @Slot(float, QJSValue, bool, result=int)
        def hook_timer(self, seconds, fn, repeat=True):
            cancel = self.a.hook_timer(seconds, lambda: self.m.call(fn), repeat)
            self.m.timers.append(cancel)
            return len(self.m.timers) - 1

        @Slot(int)
        def cancel_timer(self, handle):
            if 0 <= handle < len(self.m.timers):
                self.m.timers[handle]()

        @Slot(str, str)
        @Slot(str, str, str)
        def command(self, network_id, text, buffer=""):
            self.a.command(network_id, text, buffer)

        @Slot(str, str, str)
        def say(self, network_id, target, text):
            self.a.say(network_id, target, text)

        @Slot(str, str, str, name="print")
        def print_(self, network_id, buffer, text):
            self.a.print(network_id, buffer, text)

        @Slot(result="QVariant")
        def networks(self):
            return self.a.networks()

        @Slot(str, result="QVariant")
        def channels(self, network_id):
            return self.a.channels(network_id)

        @Slot(str, str, result="QVariant")
        def users(self, network_id, channel):
            return self.a.users(network_id, channel)

        @Slot(str, result=str)
        def nick(self, network_id):
            return self.a.nick(network_id)

        @Slot(result="QVariant")
        def config(self):
            return dict(self.a.config)

        @Slot(QJSValue)
        def save_config(self, value):
            data = value.toVariant()
            if isinstance(data, dict):
                self.a.config.clear()
                self.a.config.update(data)
            self.a.save_config()

        @Slot(str)
        def log(self, text):
            self.a.log(text)

    return JsBridge


EAT_TOKEN = "__xirc_eat__"


def _fields(obj) -> dict:
    import dataclasses
    if dataclasses.is_dataclass(obj):
        return {f.name: getattr(obj, f.name) for f in dataclasses.fields(obj)}
    return {k: v for k, v in vars(obj).items() if not k.startswith("_")}


class JsPluginModule:
    """Looks like a Python plugin module; runs a JavaScript file in its own QJSEngine."""

    def __init__(self, path: Path):
        if not js_available():
            raise ScriptPluginError(_("Los plugins JavaScript necesitan la aplicación gráfica de xIRC"))
        from PySide6.QtQml import QJSEngine
        self.engine = QJSEngine()
        self.timers: list[Callable[[], None]] = []
        self.bridge = None
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ScriptPluginError(_('No se puede leer {name}: {exc}').format(name=path.name, exc=exc)) from exc
        self._check(self._guarded(lambda: self.engine.evaluate(source, str(path))), path.name)
        g = self.engine.globalObject()
        meta = g.property("plugin")
        info = meta.toVariant() if meta.isObject() else {}
        info = info if isinstance(info, dict) else {}
        self.__plugin_name__ = str(info.get("name") or path.stem)
        self.__plugin_version__ = str(info.get("version") or "")
        self.__plugin_description__ = str(info.get("description") or "")
        if info.get("permissions") is not None:
            self.__plugin_permissions__ = [str(p) for p in info["permissions"]]
        if info.get("api") is not None:
            self.__plugin_api__ = int(info["api"])
        if not g.property("setup").isCallable():
            raise ScriptPluginError(_('{name} no define la función setup(xirc)').format(name=path.name))
        self.name = path.name

    @staticmethod
    def _guarded(fn):
        return fn()

    @staticmethod
    def _check(result, where: str):
        if result is not None and result.isError():
            msg = result.toString()
            raise ScriptPluginError(_('Error en {where}: {msg}').format(where=where, msg=msg))
        return result

    def obj(self, data: dict):
        from datetime import datetime
        o = self.engine.newObject()
        for k, v in data.items():
            if isinstance(v, datetime):
                v = v.isoformat()
            elif isinstance(v, (tuple, list)):
                v = self.engine.toScriptValue(list(v))
            elif isinstance(v, dict):
                v = self.engine.toScriptValue(dict(v))
            o.setProperty(k, v if v is not None else "")
        return o

    def ctx_value(self, ctx):
        o = self.obj({"network_id": ctx.network_id, "buffer": ctx.buffer})
        replies = self.engine.newQObject(_Replier(ctx))
        o.setProperty("reply", replies.property("reply"))
        o.setProperty("_r", replies)
        return o

    def call(self, fn, *args):
        return self._check(self._guarded(lambda: fn.call(list(args))), self.name)

    def setup(self, api) -> None:
        cls = _js_classes()
        self.bridge = cls(self, api)
        jsx = self.engine.newQObject(self.bridge)
        jsx.setProperty("EAT", EAT_TOKEN)
        self.engine.globalObject().setProperty("console", self.obj({}))
        console = self.engine.globalObject().property("console")
        console.setProperty("log", jsx.property("log"))
        self.call(self.engine.globalObject().property("setup"), jsx)

    def teardown(self) -> None:
        fn = self.engine.globalObject().property("teardown")
        if fn.isCallable():
            self.call(fn)


def _Replier(ctx):
    from PySide6.QtCore import QObject, Slot

    class R(QObject):
        @Slot(str)
        def reply(self, text):
            ctx.reply(text)
    r = R()
    _keep.append(r)
    if len(_keep) > 256:
        del _keep[:128]
    return r


_keep: list = []      # QObjects handed to JavaScript must outlive the call


def load_module(path: Path):
    if path.suffix == ".lua":
        return LuaPluginModule(path)
    if path.suffix == ".js":
        return JsPluginModule(path)
    raise ScriptPluginError(_('Tipo de plugin no admitido: {suffix}').format(suffix=path.suffix))
