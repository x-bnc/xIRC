"""Plugin system (Python, plus Lua and JavaScript through script_plugins.py).

A plugin is a ``.py`` file in the user's plugins folder that defines::

    __plugin_name__ = "ejemplo"
    __plugin_version__ = "1.0"
    __plugin_description__ = "Qué hace"

    def setup(xirc):          # obligatorio: recibe un PluginAPI
        ...
    def teardown():           # opcional
        ...

Plugins run with the same permissions as xIRC: only install plugins you trust.
Every callback runs on the network thread; exceptions are caught and reported.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from ..protocol.message import Message
from . import events as ev

if TYPE_CHECKING:  # pragma: no cover
    from .manager import Manager
    from .session import Session

log = logging.getLogger(__name__)

EAT = object()  # return this from a message hook to hide the line
PLUGIN_SUFFIXES = (".py", ".lua", ".js")
API_VERSION = 1
PERMISSIONS = {
    "read": "leer los mensajes que se muestran",
    "send": "enviar mensajes y ejecutar comandos en tu nombre",
    "commands": "crear comandos nuevos",
    "server": "ver todo el tráfico del servidor",
    "timers": "ejecutar tareas periódicas",
}


class PluginError(Exception):
    pass


@dataclass(frozen=True)
class PluginMessage:
    """What message hooks receive."""
    network: str          # network name
    network_id: str
    buffer: str           # channel / nick / "" for the server buffer
    kind: str             # privmsg, action, notice, join, part, quit, kick, nick, mode, topic, ...
    nick: str
    text: str
    self_msg: bool
    highlight: bool
    time: datetime


@dataclass(frozen=True)
class RawMessage:
    network: str
    network_id: str
    command: str
    params: tuple[str, ...]
    source: str
    nick: str
    tags: dict


class PluginAPI:
    """The object passed to ``setup(xirc)``. Every method is safe to call from callbacks."""

    EAT = EAT

    API_VERSION = API_VERSION

    def __init__(self, host: "PluginHost", plugin: "LoadedPlugin"):
        self._host = host
        self._plugin = plugin

    def _need(self, perm: str) -> None:
        if perm not in self._plugin.permissions:
            raise PluginError(f"El plugin {self._plugin.name} no declaró el permiso «{perm}» "
                              f"({PERMISSIONS[perm]}) en __plugin_permissions__")

    # -- hooks ---------------------------------------------------------
    def hook_command(self, name: str, callback: Callable[[Any, str], None], help: str = "") -> None:
        """Register /name. callback(ctx, args) where ctx has .network_id, .buffer, .reply(text)."""
        self._need("commands")
        name = name.lower().lstrip("/")
        if not name or not name.replace("_", "").replace("-", "").isalnum():
            raise PluginError(f"Nombre de comando no válido: {name!r}")
        from .commands import COMMANDS
        if name in COMMANDS:
            raise PluginError(f"/{name} ya es un comando integrado")
        owner = self._host.commands.get(name)
        if owner and owner[0] is not self._plugin:
            raise PluginError(f"/{name} ya lo registró el plugin {owner[0].name}")
        self._host.commands[name] = (self._plugin, callback, help)
        self._plugin.commands.add(name)

    def hook_message(self, callback: Callable[[PluginMessage], Any]) -> None:
        """callback(msg) for every displayed line; return xirc.EAT to hide it."""
        self._need("read")
        self._plugin.message_hooks.append(callback)

    def hook_server(self, callback: Callable[[RawMessage], None], command: str | None = None) -> None:
        """callback(raw) for every line received from a server (or only *command*)."""
        self._need("server")
        self._plugin.raw_hooks.append((command.upper() if command else None, callback))

    def hook_timer(self, seconds: float, callback: Callable[[], Any], repeat: bool = True) -> Callable[[], None]:
        """Run callback every *seconds* (or once). Returns a function that cancels the timer."""
        self._need("timers")
        if seconds < 0.1:
            raise PluginError("El intervalo mínimo es 0,1 s")
        loop = asyncio.get_running_loop()
        state: dict[str, Any] = {}

        def fire():
            self._host._safe(self._plugin, callback)
            if repeat and not state.get("cancelled"):
                state["handle"] = loop.call_later(seconds, fire)

        state["handle"] = loop.call_later(seconds, fire)

        def cancel():
            state["cancelled"] = True
            state["handle"].cancel()
        self._plugin.timers.append(cancel)
        return cancel

    # -- actions -------------------------------------------------------
    def command(self, network_id: str, text: str, buffer: str = "") -> None:
        """Run *text* as if typed in *buffer* ("" = server window), e.g. "/join #chan"."""
        self._need("send")
        s = self._host.manager.sessions.get(network_id)
        if s is None:
            raise PluginError("Red desconocida o nunca conectada")
        from .commands import run_line
        run_line(self._host.manager.commands, s, s.buffer_key(buffer), text)

    def say(self, network_id: str, target: str, text: str) -> None:
        self._need("send")
        s = self._host.manager.sessions.get(network_id)
        if s is None or not s.connected:
            raise PluginError("La red no está conectada")
        s.say(target, text)

    def print(self, network_id: str, buffer: str, text: str) -> None:
        """Show a local line (not sent to the server)."""
        s = self._host.manager.sessions.get(network_id)
        key = s.buffer_key(buffer) if s else buffer.lower()
        self._host.manager._emit(ev.ChatLine(network_id, key, "info", text, datetime.now(timezone.utc)))

    # -- information ---------------------------------------------------
    def networks(self) -> list[dict]:
        out = []
        for n in self._host.manager.config.networks:
            s = self._host.manager.sessions.get(n.id)
            out.append({"id": n.id, "name": n.name, "connected": bool(s and s.connected),
                        "nick": s.state.nick if s and s.connected else n.nick})
        return out

    def channels(self, network_id: str) -> list[str]:
        s = self._host.manager.sessions.get(network_id)
        return [c.name for c in s.state.channels.values()] if s else []

    def users(self, network_id: str, channel: str) -> list[dict]:
        s = self._host.manager.sessions.get(network_id)
        ch = s.state.channel(channel) if s else None
        if not ch:
            return []
        return [{"nick": u.nick, "prefixes": u.prefixes, "away": u.away, "account": u.account,
                 "host": u.host} for u in s.state.user_entries(ch)]

    def nick(self, network_id: str) -> str:
        s = self._host.manager.sessions.get(network_id)
        return s.state.nick if s else ""

    # -- storage -------------------------------------------------------
    @property
    def config(self) -> dict:
        """A dict persisted as JSON for this plugin. Call save_config() after changing it."""
        return self._plugin.data

    def save_config(self) -> None:
        self._host.save_data(self._plugin)

    def log(self, text: str) -> None:
        log.info("[plugin %s] %s", self._plugin.name, text)


@dataclass
class LoadedPlugin:
    name: str
    path: Path
    module: Any
    version: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        self.title = self.name
        self.permissions: set[str] = set(PERMISSIONS)
        self.declared = False
        self.commands: set[str] = set()
        self.message_hooks: list[Callable] = []
        self.raw_hooks: list[tuple[str | None, Callable]] = []
        self.timers: list[Callable[[], None]] = []
        self.data: dict = {}
        self.errors = 0
        self.language = "Python"


class PluginHost:
    def __init__(self, manager: "Manager", directory: Path | None):
        self.manager = manager
        self.directory = directory
        self.plugins: dict[str, LoadedPlugin] = {}
        self.commands: dict[str, tuple[LoadedPlugin, Callable, str]] = {}

    # ------------------------------------------------------------ loading
    def available(self) -> list[Path]:
        if not self.directory or not self.directory.is_dir():
            return []
        return sorted(p for ext in PLUGIN_SUFFIXES for p in self.directory.glob(f"*{ext}")
                      if not p.name.startswith("_"))

    def resolve(self, name_or_path: str) -> Path:
        p = Path(name_or_path).expanduser()
        candidates = [p] if p.suffix in PLUGIN_SUFFIXES else [p.with_suffix(s) for s in PLUGIN_SUFFIXES]
        for c in candidates:
            if not c.is_absolute() and self.directory and (self.directory / c.name).exists():
                return self.directory / c.name
            if c.exists():
                return c
        p = candidates[0]
        if not p.exists():
            raise PluginError(f"No se encuentra el plugin {name_or_path}")
        return p

    def load(self, name_or_path: str) -> LoadedPlugin:
        path = self.resolve(name_or_path)
        name = path.stem
        if name in self.plugins:
            raise PluginError(f"El plugin {name} ya está cargado (usa /reload {name})")
        mod_name = f"xirc_plugin_{name}"
        if path.suffix in (".lua", ".js"):
            from .script_plugins import ScriptPluginError, load_module
            try:
                module = load_module(path)
            except ScriptPluginError as exc:
                raise PluginError(str(exc)) from exc
            except Exception as exc:
                raise PluginError(f"Error al cargar {path.name}: {exc}") from exc
        else:
            spec = importlib.util.spec_from_file_location(mod_name, path)
            if spec is None or spec.loader is None:
                raise PluginError(f"No se puede cargar {path}")
            module = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(module)
            except Exception as exc:
                raise PluginError(f"Error al cargar {path.name}: {exc}\n{traceback.format_exc(limit=3)}") from exc
        if not callable(getattr(module, "setup", None)):
            raise PluginError(f"{path.name} no define la función setup(xirc)")
        plugin = LoadedPlugin(name, path, module, str(getattr(module, "__plugin_version__", "")),
                              str(getattr(module, "__plugin_description__", "")))
        plugin.title = str(getattr(module, "__plugin_name__", name))
        api_needed = getattr(module, "__plugin_api__", API_VERSION)
        if not isinstance(api_needed, int) or api_needed > API_VERSION:
            raise PluginError(f"{path.name} necesita la API de plugins {api_needed}; xIRC ofrece la {API_VERSION}")
        perms = getattr(module, "__plugin_permissions__", None)
        if perms is not None:
            unknown = set(perms) - set(PERMISSIONS)
            if unknown:
                raise PluginError(f"{path.name} pide permisos desconocidos: {', '.join(sorted(unknown))}")
            plugin.permissions = set(perms)
            plugin.declared = True
        plugin.data = self._load_data(name)
        api = PluginAPI(self, plugin)
        try:
            module.setup(api)
        except Exception as exc:
            self._cleanup(plugin)
            raise PluginError(f"Error en setup() de {name}: {exc}") from exc
        if path.suffix == ".py":
            sys.modules[mod_name] = module
        plugin.language = {".py": "Python", ".lua": "Lua", ".js": "JavaScript"}[path.suffix]
        self.plugins[name] = plugin
        log.info("Plugin cargado: %s %s", name, plugin.version)
        return plugin

    def unload(self, name: str) -> None:
        plugin = self.plugins.pop(name, None)
        if plugin is None:
            raise PluginError(f"El plugin {name} no está cargado")
        teardown = getattr(plugin.module, "teardown", None)
        if callable(teardown):
            self._safe(plugin, teardown)
        self._cleanup(plugin)
        sys.modules.pop(f"xirc_plugin_{name}", None)

    def reload(self, name: str) -> LoadedPlugin:
        plugin = self.plugins.get(name)
        if plugin is None:
            raise PluginError(f"El plugin {name} no está cargado")
        path = plugin.path
        self.unload(name)
        return self.load(str(path))

    def _cleanup(self, plugin: LoadedPlugin) -> None:
        for cancel in plugin.timers:
            cancel()
        for cmd in plugin.commands:
            if self.commands.get(cmd, (None,))[0] is plugin:
                del self.commands[cmd]

    def autoload(self) -> list[str]:
        errors = []
        for p in self.available():
            try:
                self.load(str(p))
            except PluginError as exc:
                errors.append(str(exc).splitlines()[0])
        return errors

    # ------------------------------------------------------------ data
    def _data_path(self, name: str) -> Path | None:
        return self.directory / "data" / f"{name}.json" if self.directory else None

    def _load_data(self, name: str) -> dict:
        p = self._data_path(name)
        if p and p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                return d if isinstance(d, dict) else {}
            except (OSError, json.JSONDecodeError):
                return {}
        return {}

    def save_data(self, plugin: LoadedPlugin) -> None:
        p = self._data_path(plugin.name)
        if p:
            from ..config.settings import write_json_atomic
            write_json_atomic(p, plugin.data)

    # ------------------------------------------------------------ dispatch
    def _safe(self, plugin: LoadedPlugin, fn: Callable, *args) -> Any:
        try:
            return fn(*args)
        except Exception as exc:
            plugin.errors += 1
            log.exception("Error en el plugin %s", plugin.name)
            self.manager._emit(ev.CoreError("", f"Error en el plugin {plugin.name}: {exc}"))
            return None

    def run_command(self, session: "Session", key: str, name: str, args: str) -> bool:
        entry = self.commands.get(name)
        if not entry:
            return False
        plugin, cb, _help = entry

        class Ctx:
            network_id = session.id
            buffer = session.queries.get(key) or (session.state.channels[key].name
                                                  if key in session.state.channels else "")

            @staticmethod
            def reply(text: str) -> None:
                session._info(key, text)
        self._safe(plugin, cb, Ctx, args)
        return True

    def filter_line(self, event: ev.ChatLine) -> bool:
        """Run message hooks; returns False if a plugin ate the line."""
        if not any(p.message_hooks for p in self.plugins.values()):
            return True
        net = self.manager.config.network(event.network_id)
        msg = PluginMessage(net.name if net else "", event.network_id,
                            self.manager.buffer_name(event.network_id, event.key) if event.key else "",
                            event.kind, event.nick, event.text, event.self_msg, event.highlight, event.time)
        keep = True
        for p in list(self.plugins.values()):
            for hook in list(p.message_hooks):
                if self._safe(p, hook, msg) is EAT:
                    keep = False
        return keep

    def on_raw(self, session: "Session", m: Message) -> None:
        if not any(p.raw_hooks for p in self.plugins.values()):
            return
        raw = RawMessage(session.config.name, session.id, m.command, tuple(m.params), m.source or "",
                         m.nick or "", dict(m.tags))
        for p in list(self.plugins.values()):
            for cmd, hook in list(p.raw_hooks):
                if cmd is None or cmd == m.command:
                    self._safe(p, hook, raw)

    def shutdown(self) -> None:
        for name in list(self.plugins):
            try:
                self.unload(name)
            except PluginError:
                pass
