"""Owns every network session and runs them on a dedicated asyncio thread.

The UI talks to the manager through thread-safe methods and receives
:mod:`events` through a sink callback.
"""
from __future__ import annotations

import asyncio
import logging
import threading
from concurrent.futures import Future
from pathlib import Path
from typing import Callable

from ..config.secrets import SecretStore
from ..config.settings import Config, ConfigStore, NetworkConfig, Preferences
from ..storage.logs import ChatLogger, LogEntry
from . import events as ev
from .commands import CommandProcessor, run_line
from .dcc import DccManager
from .plugins import PluginHost
from .filters import IgnoreList
from .session import ACTIVE, Session
from .sts import STSStore
from ..i18n import _

log = logging.getLogger(__name__)

LOGGED_KINDS = {"privmsg", "action", "notice", "join", "part", "quit", "kick", "nick", "mode", "topic", "invite"}


class Manager:
    def __init__(self, config: Config, store: ConfigStore | None, secrets: SecretStore,
                 sink: Callable[[ev.Event], None], log_dir: Path | None, sts_path: Path | None,
                 plugin_dir: Path | None = None, data_dir: Path | None = None, script_dir: Path | None = None):
        self.config = config
        self.store = store
        self.secrets = secrets
        self.sink = sink
        self.ignores = IgnoreList(config.ignores)
        self.sts = STSStore(sts_path)
        self.chatlog = ChatLogger(log_dir or Path("."), enabled=bool(log_dir) and config.preferences.logging_enabled)
        from ..storage.history import HistoryStore
        from .certs import KnownHosts
        self.history = HistoryStore(data_dir / "history.sqlite3" if data_dir else None)
        from .fish_store import FishKeyStore
        self.fish = FishKeyStore(config, secrets, self.save_config)
        self.known_hosts = KnownHosts(data_dir / "known_hosts.json" if data_dir else None)
        self.commands = CommandProcessor(self)
        from .protection import FloodProtection
        self.protection = FloodProtection(self)
        from .mscript import ScriptEngine
        self.scripts = ScriptEngine(self, script_dir)
        if script_dir is not None:
            self.scripts.ensure_default()
        self.scripts.reload(self.config.aliases)
        self.dcc = DccManager(self)
        self.plugins = PluginHost(self, plugin_dir)
        self.sessions: dict[str, Session] = {}
        self._names: dict[tuple[str, str], str] = {}
        self._save_lock = threading.Lock()
        self.loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()

    @property
    def prefs(self) -> Preferences:
        return self.config.preferences

    # ------------------------------------------------------------ thread
    def start(self) -> None:
        self._thread = threading.Thread(target=self._thread_main, name="xirc-core", daemon=True)
        self._thread.start()
        self._ready.wait(10)

    def _thread_main(self) -> None:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.set_exception_handler(self._loop_exception)
        if self.prefs.plugins_autoload and self.plugins.directory:
            self.loop.call_soon(self._autoload_plugins)
        self.loop.call_soon(self._scripts_started)
        self._ready.set()
        try:
            self.loop.run_forever()
        finally:
            self.loop.close()

    def _scripts_started(self) -> None:
        for err in self.scripts.errors:
            self._emit(ev.CoreError("", f"Script: {err}"))
        for h in [h for h in self.scripts.events if h.event == "START"]:
            self.scripts.fire("START", None, "", {})

    def reload_scripts(self) -> None:
        def _do() -> None:
            errors = self.scripts.reload(self.config.aliases)
            for err in errors:
                self._emit(ev.CoreError("", f"Script: {err}"))
            self.sink(ev.UiAction("", "scripts_reloaded", "", str(len(errors))))
        self.call(_do)

    def _autoload_plugins(self) -> None:
        for err in self.plugins.autoload():
            self._emit(ev.CoreError("", err))

    @staticmethod
    def _loop_exception(loop, context) -> None:
        log.error("Error en el bucle de red: %s", context.get("message"), exc_info=context.get("exception"))

    def _in_loop(self) -> bool:
        try:
            return asyncio.get_running_loop() is self.loop
        except RuntimeError:
            return False

    def call(self, fn: Callable, *args) -> None:
        """Run *fn* on the network thread (or directly if already there)."""
        if self.loop is None:
            raise RuntimeError(_("El núcleo no está iniciado"))
        if self._in_loop():
            fn(*args)
        else:
            self.loop.call_soon_threadsafe(self._safe_call, fn, *args)

    @staticmethod
    def _safe_call(fn: Callable, *args) -> None:
        try:
            fn(*args)
        except Exception:
            log.exception("Error ejecutando %s", getattr(fn, "__name__", fn))

    def submit(self, coro) -> Future:
        assert self.loop is not None
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def shutdown(self, quit_message: str | None = None, timeout: float = 5.0) -> None:
        if self.loop is None:
            return
        async def _all() -> None:
            self.dcc.shutdown()
            self.plugins.shutdown()
            self.scripts.shutdown()
            await asyncio.gather(*(s.disconnect(quit_message) for s in self.sessions.values()
                                   if s._task and not s._task.done()), return_exceptions=True)
            pending = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            for t in pending:
                t.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        try:
            self.submit(_all()).result(timeout)
        except Exception as exc:
            log.warning("Cierre de sesiones incompleto: %s", exc)
        self.chatlog.close()
        self.loop.call_soon_threadsafe(self.loop.stop)
        if self._thread:
            self._thread.join(timeout)
        self.history.close()

    # ------------------------------------------------------------ events
    def _emit(self, event: ev.Event) -> None:
        if isinstance(event, ev.BufferOpened):
            self._names[(event.network_id, event.key)] = event.buffer
        elif isinstance(event, ev.BufferRenamed):
            self._names[(event.network_id, event.new_key)] = event.new_name
        if isinstance(event, ev.ChatLine) and not self.plugins.filter_line(event):
            return
        if isinstance(event, ev.BouncerNetwork):
            self._on_bouncer_network(event)
        if isinstance(event, ev.ChatLine):
            try:
                self.protection.on_line(event)
            except Exception:
                log.exception("Error en la protección anti-flood")
        if isinstance(event, ev.ConnectionStateChanged) and event.state in (ev.ConnState.CONNECTED,
                                                                            ev.ConnState.DISCONNECTED):
            s = self.sessions.get(event.network_id)
            if s is not None and self.scripts.events:
                self.scripts.fire("CONNECT" if event.state == ev.ConnState.CONNECTED else "DISCONNECT", s, "",
                                  {"chan": ""})
        if isinstance(event, ev.ChatLine) and event.key != ACTIVE and not event.key.startswith("="):
            net = self.config.network(event.network_id)
            if net is not None and self.history.enabled:
                name = self._names.get((event.network_id, event.key), event.key) if event.key else ""
                inserted = self.history.add(event.network_id, net.name, event.key, name, event.time, event.kind,
                                            event.nick, event.text, event.self_msg, event.highlight, event.msgid)
                if event.history and event.msgid and not inserted:
                    return  # already stored and shown earlier: avoid duplicates on replay
        if isinstance(event, ev.ChatLine) and event.key != ACTIVE and not event.history \
                and event.kind in LOGGED_KINDS and self.chatlog.enabled \
                and not self.history.encrypted:
            net = self.config.network(event.network_id)
            name = self._names.get((event.network_id, event.key), event.key)
            if net:
                self.chatlog.write(net.name, name, LogEntry(event.time, event.kind, event.nick, event.text))
        try:
            self.sink(event)
        except Exception:
            log.exception("Error entregando evento %s", type(event).__name__)

    # ----------------------------------------------------------- sessions
    def _session(self, network_id: str) -> Session | None:
        s = self.sessions.get(network_id)
        if s is None:
            cfg = self.config.network(network_id)
            if cfg is None:
                return None
            s = Session(cfg, emit=self._emit, prefs=self.prefs, ignores=self.ignores, sts=self.sts,
                        secret_lookup=self.secrets.get,
                        command_runner=lambda sess, key, line: run_line(self.commands, sess, key, line))
            s.dcc_handler = self.dcc.handle_ctcp
            s.fish = self.fish
            s.identities = self.config.identities
            s.known_hosts = self.known_hosts
            s.history_lookup = lambda target, nid=network_id, sess=s: self.history.last_time(nid, sess.buffer_key(target))
            s.last_seen_lookup = lambda nid=network_id: self.history.last_time(nid)
            s.raw_hooks.append(self.plugins.on_raw)
            s.raw_hooks.append(self.scripts.on_raw)
            self.sessions[network_id] = s
        return s

    def connect(self, network_id: str) -> None:
        def _do() -> None:
            cfg = self.config.network(network_id)
            if cfg is None:
                return
            try:
                cfg.validate()
            except ValueError as exc:
                self._emit(ev.CoreError(network_id, _('Configuración de red no válida: {exc}').format(exc=exc)))
                return
            s = self._session(network_id)
            if s is None:
                return
            s.config = cfg
            if s._task and not s._task.done():
                s.reconnect_now()
                return
            s.start()
        self.call(_do)

    def disconnect(self, network_id: str, message: str | None = None) -> None:
        def _do() -> None:
            ids = [network_id] + [n.id for n in self.config.networks if n.bnc_parent == network_id]
            for nid in ids:
                s = self.sessions.get(nid)
                if s and s._task and not s._task.done():
                    asyncio.get_running_loop().create_task(s.disconnect(message))
        self.call(_do)

    def reconnect(self, network_id: str) -> None:
        def _do() -> None:
            s = self.sessions.get(network_id)
            if s and s._task and not s._task.done():
                async def _r() -> None:
                    await s.disconnect(_("Reconectando"))
                    self.connect(network_id)
                asyncio.get_running_loop().create_task(_r())
            else:
                self.connect(network_id)
        self.call(_do)

    def execute(self, network_id: str, key: str, text: str) -> None:
        def _do() -> None:
            s = self._session(network_id)
            if s:
                run_line(self.commands, s, key, text)
        self.call(_do)

    def close_buffer(self, network_id: str, key: str) -> None:
        def _do() -> None:
            if key.startswith("="):
                t = self.dcc.chat_for(network_id, key[1:])
                if t:
                    self.dcc.cancel(t.id)
                self._emit(ev.BufferClosed(network_id, key))
                return
            s = self.sessions.get(network_id)
            if s:
                s.close_buffer(key)
            else:
                self._emit(ev.BufferClosed(network_id, key))
        self.call(_do)

    def open_query(self, network_id: str, nick: str) -> None:
        self.call(lambda: self._session(network_id) and self._session(network_id).open_query(nick, True))

    def remove_network(self, network_id: str) -> None:
        def _do() -> None:
            s = self.sessions.pop(network_id, None)
            if s and s._task and not s._task.done():
                asyncio.get_running_loop().create_task(s.disconnect(None))
        self.call(_do)
        self.secrets.delete_network(network_id)

    # ------------------------------------------------------------- config
    def save_config(self) -> None:
        if self.store is None:
            return
        with self._save_lock:
            try:
                self.store.save(self.config)
            except OSError as exc:
                log.error("No se pudo guardar la configuración: %s", exc)
                self._emit(ev.CoreError("", _('No se pudo guardar la configuración: {exc}').format(exc=exc)))

    def apply_preferences(self) -> None:
        """Called after the preferences object was edited in place."""
        self.chatlog.enabled = self.prefs.logging_enabled and self.chatlog.root != Path(".")
        self.save_config()
        if self.loop is not None and self.prefs.avatar_url != getattr(self, "_published_avatar", None):
            self._published_avatar = self.prefs.avatar_url
            self.call(lambda: [s.publish_avatar() for s in list(self.sessions.values())])

    def network_name(self, network_id: str) -> str:
        n = self.config.network(network_id)
        return n.name if n else network_id

    def buffer_name(self, network_id: str, key: str) -> str:
        return self._names.get((network_id, key), key)

    def update_network(self, cfg: NetworkConfig) -> None:
        def _do() -> None:
            s = self.sessions.get(cfg.id)
            if s:
                s.config = cfg
        self.call(_do)

    # --------------------------------------------------------------- DCC
    def dcc_call(self, method: str, *args) -> None:
        """Run a DccManager method on the network thread, reporting errors to the UI."""
        from .dcc import DccError

        def _do() -> None:
            try:
                getattr(self.dcc, method)(*args)
            except (DccError, OSError) as exc:
                self._emit(ev.CoreError("", f"DCC: {exc}"))
        self.call(_do)

    # ------------------------------------------------------------ plugins
    def plugin_call(self, method: str, *args) -> None:
        from .plugins import PluginError

        def _do() -> None:
            try:
                getattr(self.plugins, method)(*args)
            except PluginError as exc:
                self._emit(ev.CoreError("", str(exc).splitlines()[0]))
            self._emit(ev.UiAction("", "plugins_changed"))
        self.call(_do)

    # -------------------------------------------------------------- xBNC
    def _on_bouncer_network(self, e: ev.BouncerNetwork) -> None:
        """Keep one child network entry per xBNC network (soju.im/bouncer-networks)."""
        import copy
        parent = self.config.network(e.network_id)
        if parent is None:
            return
        child = next((n for n in self.config.networks if n.bnc_parent == parent.id and n.bnc_netid == e.netid), None)
        if e.attrs is None:
            if child is not None:
                self.disconnect(child.id, None)
                self.config.networks = [n for n in self.config.networks if n.id != child.id]
                self.save_config()
                self.sink(ev.UiAction(child.id, "network_removed"))
            return
        name = e.attrs.get("name") or e.attrs.get("host") or e.netid
        if child is None:
            child = copy.deepcopy(parent)
            import uuid
            child.id = uuid.uuid4().hex[:12]
            child.bnc_parent, child.bnc_netid = parent.id, e.netid
            child.bnc_network = ""
            child.autoconnect = False
            child.autojoin, child.perform = [], []
            child.channel_prefs = {}
            child.name = f"{name}"
            self.config.networks.append(child)
            self.save_config()
        elif child.name != name:
            child.name = name
            self.save_config()
        self.sink(ev.UiAction(child.id, "network_renamed"))
        s = self.sessions.get(child.id)
        if s is None or s._task is None or s._task.done():
            self.connect(child.id)

    # ------------------------------------------------------------- xBNC: several servers, users and networks
    def unique_network_name(self, base: str, host: str = "", exclude: str = "") -> str:
        """*base*, or a variant that no other entry uses ("ExampleNet (xBNC)" twice → "ExampleNet (bnc.b.org)")."""
        taken = {n.name.lower() for n in self.config.networks if n.id != exclude}
        if base.lower() not in taken:
            return base
        if host:
            net = base.rsplit(" (", 1)[0]
            alt = f"{net} ({host})"
            if alt.lower() not in taken:
                return alt
            base = alt
        i = 2
        while f"{base} {i}".lower() in taken:
            i += 1
        return f"{base} {i}"

    def xbnc_accounts(self) -> list[tuple[tuple[str, str], list]]:
        """The xBNC entries grouped by account (server + user), in the order of the network list."""
        from . import xbnc
        groups: dict[tuple[str, str], list] = {}
        for n in self.config.networks:
            if n.kind != "xbnc" or not n.servers:
                continue
            groups.setdefault(xbnc.account_key(n.servers[0].host, n.bnc_user), []).append(n)
        return list(groups.items())

    def add_xbnc_connections(self, lines, nick: str = "") -> tuple[list, list]:
        """Entries for parsed panel lines (:func:`xbnc.parse_connect_lines`): an existing entry with the same server,
        user and network is updated (port, TLS, device, password); the others are created. Returns
        ``(created, updated)``."""
        from ..config.settings import NetworkConfig, ServerEntry, valid_nick
        from . import xbnc
        base = self.config.networks[0] if self.config.networks else NetworkConfig()
        created, updated = [], []
        for line in lines:
            key = xbnc.account_key(line.host, line.user)
            match = next((n for n in self.config.networks if n.kind == "xbnc" and n.servers
                          and xbnc.account_key(n.servers[0].host, n.bnc_user) == key
                          and n.bnc_network.lower() == line.network.lower()), None)
            if match is None:
                wanted = nick or base.nick or line.user
                match = NetworkConfig(name=self.unique_network_name(f"{line.network} (xBNC)", line.host),
                                      kind="xbnc", bnc_user=line.user, bnc_network=line.network,
                                      bnc_device=line.device, autoconnect=True,
                                      nick=wanted if valid_nick(wanted) else "xirc_user",
                                      alt_nicks=list(base.alt_nicks), username=base.username, realname=base.realname)
                match.servers = [ServerEntry(line.host, line.port, bool(line.tls))]
                match.validate()
                self.config.networks.append(match)
                created.append(match)
            else:
                match.servers[0].port, match.servers[0].tls = line.port, bool(line.tls)
                match.bnc_device = line.device
                updated.append(match)
            self.secrets.set(match.id, "server_password", line.password)
            match.has_server_password = True
        self.save_config()
        for n in created + updated:
            self.sink(ev.UiAction(n.id, "network_renamed"))
        return created, updated

    def set_xbnc_account_password(self, host: str, user: str, password: str) -> list:
        """The password of an xBNC user is the same for all its networks: change it in every entry of the account."""
        from . import xbnc
        key = xbnc.account_key(host, user)
        changed = [n for n in self.config.networks if n.kind == "xbnc" and n.servers
                   and xbnc.account_key(n.servers[0].host, n.bnc_user) == key]
        for n in changed:
            self.secrets.set(n.id, "server_password", password)
            n.has_server_password = True
        self.save_config()
        return changed

    def server_command(self, host: str, port: int, tls: bool, password: str, bnc) -> str:
        """``/server host [+]port [password]`` as in mIRC: reuse a matching network or create one, then connect.

        *bnc* is an :class:`xirc.core.xbnc.XbncLine` when the password is an xBNC login. Returns the network id.
        """
        from ..config.settings import NetworkConfig, ServerEntry
        host = host.strip()
        match = None
        for n in self.config.networks:
            if not n.servers or n.servers[0].host.lower() != host.lower() or n.servers[0].port != port:
                continue
            if bnc is not None and not (n.kind == "xbnc" and n.bnc_user == bnc.user
                                        and n.bnc_network.lower() == bnc.network.lower()):
                continue
            match = n
            break
        base = self.config.networks[0] if self.config.networks else NetworkConfig()
        if match is None:
            if bnc is not None:
                match = NetworkConfig(name=self.unique_network_name(f"{bnc.network} (xBNC)", host), kind="xbnc",
                                      bnc_user=bnc.user, bnc_network=bnc.network, bnc_device=bnc.device)
            else:
                match = NetworkConfig(name=self.unique_network_name(host))
            match.servers = [ServerEntry(host, port, tls)]
            match.nick, match.alt_nicks, match.username, match.realname = \
                base.nick, list(base.alt_nicks), base.username, base.realname
            match.validate()
            self.config.networks.append(match)
        else:
            match.servers[0].tls = tls
        if password:
            self.secrets.set(match.id, "server_password", password)
            match.has_server_password = True
        self.save_config()
        self.sink(ev.UiAction(match.id, "network_renamed"))
        self.connect(match.id)
        return match.id

    def trust_certificate(self, network_id: str, host: str, port: int, fp: str) -> None:
        self.known_hosts.trust(host, port, fp)
        self.connect(network_id)

    def forget_certificate(self, host: str, port: int) -> bool:
        return self.known_hosts.forget(host, port)

    def session_call(self, network_id: str, method: str, *args, **kwargs) -> None:
        """Call a Session method on the network thread, ignoring disconnected sessions."""
        def _do() -> None:
            s = self.sessions.get(network_id)
            if s is not None and s.connected:
                try:
                    getattr(s, method)(*args, **kwargs)
                except Exception as exc:
                    self._emit(ev.CoreError(network_id, str(exc)))
        self.call(_do)
