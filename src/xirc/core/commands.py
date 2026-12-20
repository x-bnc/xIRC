"""User command processing ("/join", "/msg", aliases, ...)."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

from ..config.settings import Config, valid_nick
from ..protocol.message import ProtocolError
from . import events as ev
from .filters import IGNORE_TYPES
from .session import ACTIVE, SERVER, Session
from .transport import TransportError

if TYPE_CHECKING:  # pragma: no cover
    from .manager import Manager

log = logging.getLogger(__name__)


class CommandError(Exception):
    pass


@dataclass(frozen=True)
class CommandInfo:
    name: str
    usage: str
    help: str
    needs_connection: bool = True


COMMANDS: dict[str, CommandInfo] = {}
ALIASES_BUILTIN = {"leave": "part", "j": "join", "quote": "raw", "kb": "kickban", "connect": "server",
                   "exit": "quit", "msgs": "msg", "w": "whois"}


def command(name: str, usage: str, help_text: str, needs_connection: bool = True):
    def deco(fn: Callable) -> Callable:
        COMMANDS[name] = CommandInfo(name, usage, help_text, needs_connection)
        fn._xirc_command = name  # type: ignore[attr-defined]
        return fn
    return deco


def _clean(text: str) -> str:
    if any(c in text for c in "\r\n\0"):
        raise CommandError("El texto contiene caracteres de control no permitidos (CR, LF o NUL)")
    return text


def expand_alias(body: str, args: str, nick: str, channel: str) -> list[str]:
    words = args.split()
    out_lines = []
    for line in body.split("\n"):
        res = []
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "$" and i + 1 < len(line):
                nxt = line[i + 1]
                if nxt == "*":
                    res.append(args)
                    i += 2
                    continue
                if nxt.isdigit():
                    n = int(nxt)
                    if i + 2 < len(line) and line[i + 2] == "-":
                        res.append(" ".join(words[n - 1:]) if n >= 1 else args)
                        i += 3
                    else:
                        res.append(words[n - 1] if 1 <= n <= len(words) else "")
                        i += 2
                    continue
                if line.startswith("$nick", i):
                    res.append(nick)
                    i += 5
                    continue
                if line.startswith("$chan", i):
                    res.append(channel)
                    i += 5
                    continue
            res.append(ch)
            i += 1
        if "".join(res).strip():
            out_lines.append("".join(res))
    return out_lines


class CommandProcessor:
    def __init__(self, manager: "Manager"):
        self.manager = manager
        self._handlers: dict[str, Callable] = {}
        for attr in dir(self):
            fn = getattr(self, attr)
            name = getattr(fn, "_xirc_command", None)
            if name:
                self._handlers[name] = fn

    @property
    def config(self) -> Config:
        return self.manager.config

    # ------------------------------------------------------------ entry
    def execute(self, session: Session, key: str, text: str, _depth: int = 0, _from_script: bool = False) -> None:
        """Run a line typed by the user in buffer *key* of *session*."""
        if _depth > 5:
            raise CommandError("Demasiados alias anidados")
        if not text:
            return
        if not text.startswith("/") or text.startswith("//"):
            body = text[1:] if text.startswith("//") else text
            self._say(session, key, body)
            return
        name, _, args = text[1:].partition(" ")
        name = name.lower()
        if not name:
            raise CommandError("Comando vacío")
        engine = getattr(self.manager, "scripts", None)
        if engine is not None and not _from_script and engine.has_alias(name):
            from .mscript import ScriptError
            try:
                engine.run_alias(session, key, name, args.strip())
            except ScriptError as exc:
                raise CommandError(f"Error en el alias /{name}: {exc}") from exc
            return
        if engine is not None and name.startswith("!"):
            name = name[1:]
        alias = None if engine is not None else self.config.aliases.get(name)
        if alias and name not in COMMANDS:
            for line in expand_alias(alias, args, session.state.nick, self._target_name(session, key)):
                self.execute(session, key, line, _depth + 1)
            return
        name = ALIASES_BUILTIN.get(name, name)
        info = COMMANDS.get(name)
        plugins = getattr(self.manager, "plugins", None)
        if info is None and plugins is not None and plugins.run_command(session, key, name, args.strip()):
            return
        if info is None:
            # unknown commands go to the server, like most clients do
            self._need(session)
            session.send_raw(_clean(text[1:]))
            return
        if info.needs_connection:
            self._need(session)
        self._handlers[name](session, key, args.strip(), args)

    # ------------------------------------------------------------ helpers
    def _need(self, session: Session) -> None:
        if not session.connected:
            raise CommandError("No estás conectado a esta red (usa /server para conectar)")

    def _target_name(self, session: Session, key: str) -> str:
        if key in session.state.channels:
            return session.state.channels[key].name
        if key in session.queries:
            return session.queries[key]
        return ""

    def _channel_or_arg(self, session: Session, key: str, args: list[str]) -> tuple[str, list[str]]:
        if args and session.is_channel(args[0]):
            return args[0], args[1:]
        name = self._target_name(session, key)
        if not name or not session.is_channel(name):
            raise CommandError("Indica un canal o usa el comando dentro de uno")
        return name, args

    def _say(self, session: Session, key: str, text: str) -> None:
        if key.startswith("="):
            self._dcc_chat_send(session, key, _clean(text))
            return
        target = self._target_name(session, key)
        if not target:
            raise CommandError("Esta ventana no es un canal ni una conversación privada; usa /msg o /raw")
        self._need(session)
        session.say(target, _clean(text), origin=key)

    def _info(self, session: Session, key: str, text: str, kind: str = "info") -> None:
        session._info(key or SERVER, text, kind=kind)

    # ============================================================ commands
    @command("help", "/help [comando]", "Muestra la ayuda de los comandos", needs_connection=False)
    def c_help(self, s: Session, key: str, args: str, raw: str) -> None:
        if args:
            name = ALIASES_BUILTIN.get(args.lstrip("/").lower(), args.lstrip("/").lower())
            info = COMMANDS.get(name)
            if info:
                self._info(s, key, f"{info.usage} — {info.help}")
            elif getattr(self.manager, "scripts", None) is not None and self.manager.scripts.has_alias(name):
                a = self.manager.scripts.aliases[name]
                self._info(s, key, f"/{name} es un alias de script ({a.source}:{a.line})")
            elif name in self.config.aliases:
                self._info(s, key, f"/{name} es un alias de: {self.config.aliases[name]}")
            elif getattr(self.manager, "plugins", None) is not None and name in self.manager.plugins.commands:
                owner, _cb, help_text = self.manager.plugins.commands[name]
                self._info(s, key, f"/{name} (plugin {owner.name}) — {help_text or 'sin ayuda'}")
            else:
                self._info(s, key, f"Comando desconocido: {args}", "error")
            return
        self._info(s, key, "Comandos disponibles (usa /help <comando> para más detalle):")
        names = sorted(COMMANDS)
        for i in range(0, len(names), 10):
            self._info(s, key, "  " + "  ".join("/" + n for n in names[i:i + 10]))
        engine = getattr(self.manager, "scripts", None)
        alias_names = sorted(engine.aliases) if engine is not None else sorted(self.config.aliases)
        if alias_names:
            self._info(s, key, "Alias: " + "  ".join("/" + a for a in alias_names))
        plugins = getattr(self.manager, "plugins", None)
        if plugins is not None and plugins.commands:
            self._info(s, key, "De plugins: " + "  ".join("/" + c for c in sorted(plugins.commands)))

    @command("join", "/join #canal[,#otro] [clave[,clave]]", "Entra en uno o varios canales")
    def c_join(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = args.split()
        if not parts:
            raise CommandError("Uso: /join #canal [clave]")
        chans = [c if s.is_channel(c) else "#" + c for c in _clean(parts[0]).split(",") if c]
        keys = _clean(parts[1]).split(",") if len(parts) > 1 else []
        s.join(chans, keys)

    @command("part", "/part [#canal] [motivo]", "Sale de un canal")
    def c_part(self, s: Session, key: str, args: str, raw: str) -> None:
        words = args.split(" ", 1) if args else []
        if words and s.is_channel(words[0]):
            chan, reason = words[0], (words[1] if len(words) > 1 else "")
        else:
            chan, _ = self._channel_or_arg(s, key, [])
            reason = args
        reason = _clean(reason or self.manager.prefs.part_message)
        s.send("PART", chan, *([reason] if reason else []))

    @command("cycle", "/cycle [#canal]", "Sale y vuelve a entrar en el canal")
    def c_cycle(self, s: Session, key: str, args: str, raw: str) -> None:
        chan, _ = self._channel_or_arg(s, key, args.split())
        ch = s.state.channel(chan)
        s.send("PART", chan)
        s.join([chan], [ch.key] if ch and ch.key else [], focus=False)

    @command("msg", "/msg destino[,destino2] texto", "Envía un mensaje a uno o varios destinatarios")
    def c_msg(self, s: Session, key: str, args: str, raw: str) -> None:
        target, _, text = args.partition(" ")
        if not target or not text:
            raise CommandError("Uso: /msg destino texto")
        targets = [t for t in _clean(target).split(",") if t]
        for t in targets:
            if any(c in t for c in " \x07"):
                raise CommandError("Destino no válido")
        # One PRIVMSG per target: always within TARGMAX and lets us echo per buffer.
        for t in targets:
            s.say(t, _clean(text), origin=key)

    @command("query", "/query nick [texto]", "Abre una conversación privada")
    def c_query(self, s: Session, key: str, args: str, raw: str) -> None:
        nick, _, text = args.partition(" ")
        if not nick or s.is_channel(nick):
            raise CommandError("Uso: /query nick [texto]")
        _clean(nick)
        s.open_query(nick, focus=True)
        if text:
            s.say(nick, _clean(text))

    @command("notice", "/notice destino texto", "Envía un NOTICE")
    def c_notice(self, s: Session, key: str, args: str, raw: str) -> None:
        target, _, text = args.partition(" ")
        if not target or not text:
            raise CommandError("Uso: /notice destino texto")
        s.say(_clean(target), _clean(text), notice=True, origin=key)

    def _dcc_chat_send(self, s: Session, key: str, text: str) -> None:
        from .dcc import DccError
        try:
            self.manager.dcc.chat_send(s.id, key[1:], text)
        except DccError as exc:
            raise CommandError(str(exc)) from exc

    @command("me", "/me acción", "Envía una acción (CTCP ACTION)", needs_connection=False)
    def c_me(self, s: Session, key: str, args: str, raw: str) -> None:
        if key.startswith("="):
            from ..protocol import ctcp as _ctcp
            self._dcc_chat_send(s, key, _ctcp.action(_clean(raw.lstrip())))
            return
        self._need(s)
        target = self._target_name(s, key)
        if not target:
            raise CommandError("/me solo funciona en canales y privados")
        s.say(target, _clean(raw.lstrip()), action=True, origin=key)

    @command("amsg", "/amsg texto", "Envía un mensaje a todos los canales de la red")
    def c_amsg(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError("Uso: /amsg texto")
        for ch in list(s.state.channels.values()):
            s.say(ch.name, _clean(args))

    @command("ame", "/ame acción", "Envía una acción a todos los canales de la red")
    def c_ame(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError("Uso: /ame acción")
        for ch in list(s.state.channels.values()):
            s.say(ch.name, _clean(args), action=True)

    @command("ctcp", "/ctcp nick COMANDO [args]", "Envía una petición CTCP")
    def c_ctcp(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = args.split(" ", 2)
        if len(parts) < 2:
            raise CommandError("Uso: /ctcp nick COMANDO [args]")
        arg = parts[2] if len(parts) > 2 else ""
        if parts[1].upper() == "PING" and not arg:
            arg = str(int(time.time() * 1000))
        s.send_ctcp(_clean(parts[0]), _clean(parts[1]), _clean(arg))

    @command("ping", "/ping nick", "Mide la latencia con un usuario (CTCP PING)")
    def c_ping(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError("Uso: /ping nick")
        s.send_ctcp(_clean(args.split()[0]), "PING", str(int(time.time() * 1000)))

    @command("version", "/version nick", "Pregunta qué cliente usa un usuario (CTCP VERSION)")
    def c_version(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError("Uso: /version nick")
        s.send_ctcp(_clean(args.split()[0]), "VERSION")

    @command("nick", "/nick nuevo_nick", "Cambia tu nick")
    def c_nick(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args or not valid_nick(args.split()[0]):
            raise CommandError("Uso: /nick nuevo_nick (nick válido)")
        s.send("NICK", args.split()[0])

    # ------------------------------------------------------------ FiSH
    def _fish(self):
        store = getattr(self.manager, "fish", None)
        if store is None:
            raise CommandError("El cifrado FiSH no está disponible")
        return store

    def _fish_target(self, s: Session, key: str, args: list[str]) -> tuple[str, list[str]]:
        if args and (s.is_channel(args[0]) or (len(args) > 1 and not args[0].lower().startswith(("cbc:", "ecb:")))):
            return args[0], args[1:]
        target = self._target_name(s, key)
        if not target:
            raise CommandError("Indica el canal o el nick, o usa el comando en su ventana")
        return target, args

    @command("setkey", "/setkey [#canal|nick] [cbc:|ecb:]clave",
             "Activa el cifrado FiSH con una clave compartida (CBC si no indicas el modo)", needs_connection=False)
    def c_setkey(self, s: Session, key: str, args: str, raw: str) -> None:
        from . import fish
        parts = raw.split()
        target, rest = self._fish_target(s, key, parts)
        if not rest:
            raise CommandError("Uso: /setkey [#canal|nick] [cbc:|ecb:]clave")
        value = " ".join(rest)
        try:
            persisted = self._fish().set(s.id, target, value)
            k, mode = fish.parse_key(value)
        except fish.FishError as exc:
            raise CommandError(str(exc)) from exc
        s._info(key, f"🔒 Cifrado FiSH activado para {target} ({mode.upper()}). Huella: {fish.fingerprint(k)}. "
                     "Quien quiera leerte necesita la misma clave.")
        if not persisted:
            s._info(key, "⚠ No hay almacén de contraseñas del sistema: la clave solo dura hasta que cierres xIRC.",
                    kind="error")

    @command("delkey", "/delkey [#canal|nick]", "Desactiva el cifrado FiSH y borra la clave", needs_connection=False)
    def c_delkey(self, s: Session, key: str, args: str, raw: str) -> None:
        target, _r = self._fish_target(s, key, raw.split()[:1])
        removed = self._fish().delete(s.id, target)
        s._info(key, f"Cifrado FiSH desactivado para {target}" if removed else f"{target} no tenía clave FiSH")

    @command("key", "/key [#canal|nick]", "Muestra si una conversación está cifrada con FiSH (y la huella de la clave)",
             needs_connection=False)
    def c_key(self, s: Session, key: str, args: str, raw: str) -> None:
        from . import fish
        parts = raw.split()
        if not parts and not self._target_name(s, key):
            targets = self._fish().targets(s.id)
            s._info(key, "Conversaciones cifradas: " + (", ".join(targets) if targets else "ninguna"))
            return
        target, _r = self._fish_target(s, key, parts[:1])
        fk = self._fish().get(s.id, target)
        s._info(key, f"🔒 {target}: cifrado FiSH {fk[1].upper()}, huella {fish.fingerprint(fk[0])}" if fk
                else f"{target}: sin cifrar")

    @command("keyx", "/keyx [nick] [ecb]", "Intercambia una clave FiSH con un nick (DH1080); CBC por defecto")
    def c_keyx(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = raw.split()
        nick = parts[0] if parts and parts[0].lower() != "ecb" else self._target_name(s, key)
        if not nick or s.is_channel(nick):
            raise CommandError("Uso: /keyx nick (solo en privado)")
        try:
            s.keyx(nick, cbc="ecb" not in [p.lower() for p in parts])
        except TransportError as exc:
            raise CommandError(str(exc)) from exc

    @command("topic", "/topic [#canal] [nuevo tema]", "Muestra o cambia el tema del canal")
    def c_topic(self, s: Session, key: str, args: str, raw: str) -> None:
        words = args.split(" ", 1) if args else []
        if words and s.is_channel(words[0]):
            chan, text = words[0], (words[1] if len(words) > 1 else None)
        else:
            chan, _ = self._channel_or_arg(s, key, [])
            text = args or None
        if text is None:
            s.send("TOPIC", chan, origin=key)
        else:
            s.send("TOPIC", chan, _clean(text), origin=key)

    @command("mode", "/mode [destino] modos [args]", "Consulta o cambia modos")
    def c_mode(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = _clean(args).split()
        if not parts:
            chan, _ = self._channel_or_arg(s, key, [])
            s.send("MODE", chan, origin=key)
            return
        if parts[0][0] in "+-":
            chan, _ = self._channel_or_arg(s, key, [])
            parts.insert(0, chan)
        s.send("MODE", *parts, origin=key)

    @command("umode", "/umode modos", "Cambia tus modos de usuario")
    def c_umode(self, s: Session, key: str, args: str, raw: str) -> None:
        s.send("MODE", s.state.nick, *_clean(args).split(), origin=key)

    def _prefix_mode(self, s: Session, key: str, args: str, mode: str, adding: bool) -> None:
        parts = _clean(args).split()
        chan, nicks = self._channel_or_arg(s, key, parts)
        if not nicks:
            raise CommandError("Indica al menos un nick")
        if mode not in s.state.isupport.prefix_modes:
            raise CommandError(f"El servidor no admite el modo +{mode}")
        per = max(1, s.state.isupport.modes_per_line)
        for i in range(0, len(nicks), per):
            group = nicks[i:i + per]
            s.send("MODE", chan, ("+" if adding else "-") + mode * len(group), *group, origin=key)

    @command("op", "/op nick [nick…]", "Da operador (+o)")
    def c_op(self, s, key, args, raw): self._prefix_mode(s, key, args, "o", True)

    @command("deop", "/deop nick [nick…]", "Quita operador (-o)")
    def c_deop(self, s, key, args, raw): self._prefix_mode(s, key, args, "o", False)

    @command("voice", "/voice nick [nick…]", "Da voz (+v)")
    def c_voice(self, s, key, args, raw): self._prefix_mode(s, key, args, "v", True)

    @command("devoice", "/devoice nick [nick…]", "Quita voz (-v)")
    def c_devoice(self, s, key, args, raw): self._prefix_mode(s, key, args, "v", False)

    @command("hop", "/hop nick [nick…]", "Da half-op (+h)")
    def c_hop(self, s, key, args, raw): self._prefix_mode(s, key, args, "h", True)

    @command("dehop", "/dehop nick [nick…]", "Quita half-op (-h)")
    def c_dehop(self, s, key, args, raw): self._prefix_mode(s, key, args, "h", False)

    @command("kick", "/kick [#canal] nick [motivo]", "Expulsa a un usuario del canal")
    def c_kick(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = _clean(args).split(" ")
        chan, rest = self._channel_or_arg(s, key, parts)
        if not rest or not rest[0]:
            raise CommandError("Uso: /kick [#canal] nick [motivo]")
        nick, reason = rest[0], " ".join(rest[1:])
        s.send("KICK", chan, nick, *([reason] if reason else []), origin=key)

    def _ban_mask(self, s: Session, who: str) -> str:
        if any(c in who for c in "!@*"):
            return who
        u = s.state.users.get(s.state.fold(who))
        if u and u.host:
            return f"*!*@{u.host}"
        return f"{who}!*@*"

    @command("ban", "/ban [#canal] nick|máscara", "Banea a un usuario (por host si se conoce)")
    def c_ban(self, s: Session, key: str, args: str, raw: str) -> None:
        chan, rest = self._channel_or_arg(s, key, _clean(args).split())
        if not rest:
            raise CommandError("Uso: /ban [#canal] nick|máscara")
        for who in rest:
            s.send("MODE", chan, "+b", self._ban_mask(s, who), origin=key)

    @command("unban", "/unban [#canal] máscara", "Quita un ban")
    def c_unban(self, s: Session, key: str, args: str, raw: str) -> None:
        chan, rest = self._channel_or_arg(s, key, _clean(args).split())
        if not rest:
            raise CommandError("Uso: /unban [#canal] máscara")
        for mask in rest:
            s.send("MODE", chan, "-b", mask, origin=key)

    @command("kickban", "/kickban [#canal] nick [motivo]", "Banea y expulsa a un usuario")
    def c_kickban(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = _clean(args).split(" ")
        chan, rest = self._channel_or_arg(s, key, parts)
        if not rest or not rest[0]:
            raise CommandError("Uso: /kickban [#canal] nick [motivo]")
        s.send("MODE", chan, "+b", self._ban_mask(s, rest[0]), origin=key)
        s.send("KICK", chan, rest[0], *([" ".join(rest[1:])] if rest[1:] else []), origin=key)

    @command("banlist", "/banlist [#canal]", "Muestra la lista de bans del canal")
    def c_banlist(self, s: Session, key: str, args: str, raw: str) -> None:
        chan, _ = self._channel_or_arg(s, key, args.split())
        s.send("MODE", chan, "+b", origin=key)

    @command("invite", "/invite nick [#canal]", "Invita a un usuario a un canal")
    def c_invite(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = _clean(args).split()
        if not parts:
            raise CommandError("Uso: /invite nick [#canal]")
        chan, _ = self._channel_or_arg(s, key, parts[1:2])
        s.send("INVITE", parts[0], chan, origin=key)

    @command("whois", "/whois nick", "Información sobre un usuario")
    def c_whois(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            target = self._target_name(s, key)
            if not target or s.is_channel(target):
                raise CommandError("Uso: /whois nick")
            args = target
        s.request_whois(_clean(args.split()[0]), origin=key)

    @command("whowas", "/whowas nick", "Información sobre un usuario ya desconectado")
    def c_whowas(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError("Uso: /whowas nick")
        s.send("WHOWAS", _clean(args.split()[0]), origin=key)

    @command("who", "/who máscara|#canal", "Consulta WHO")
    def c_who(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            args = self._target_name(s, key)
        if not args:
            raise CommandError("Uso: /who máscara")
        s.request_who(_clean(args.split()[0]), origin=key)

    @command("names", "/names [#canal]", "Lista los usuarios de un canal")
    def c_names(self, s: Session, key: str, args: str, raw: str) -> None:
        chan = args.split()[0] if args else self._target_name(s, key)
        if not chan:
            raise CommandError("Uso: /names #canal")
        s.send("NAMES", _clean(chan), origin=key)

    @command("list", "/list [filtro]", "Abre la lista de canales del servidor")
    def c_list(self, s: Session, key: str, args: str, raw: str) -> None:
        s.emit(ev.UiAction(s.id, "channel_list", key, args))
        s.send("LIST", *([_clean(args)] if args else []))

    @command("away", "/away [motivo]", "Te marca como ausente")
    def c_away(self, s: Session, key: str, args: str, raw: str) -> None:
        s.send("AWAY", _clean(args or self.manager.prefs.away_message or "Ausente"), origin=key)

    @command("back", "/back", "Quita el estado de ausente")
    def c_back(self, s: Session, key: str, args: str, raw: str) -> None:
        s.send("AWAY", origin=key)

    @command("quit", "/quit [mensaje]", "Se desconecta de la red", needs_connection=False)
    def c_quit(self, s: Session, key: str, args: str, raw: str) -> None:
        self.manager.disconnect(s.id, _clean(args) if args else None)

    @command("disconnect", "/disconnect", "Se desconecta de la red actual", needs_connection=False)
    def c_disconnect(self, s: Session, key: str, args: str, raw: str) -> None:
        self.manager.disconnect(s.id, None)

    @command("server", "/server", "Conecta (o reconecta) la red actual", needs_connection=False)
    def c_server(self, s: Session, key: str, args: str, raw: str) -> None:
        if args:
            self._info(s, key, "Para añadir servidores usa la Lista de redes (Ctrl+S); /server reconecta la red actual.")
        self.manager.connect(s.id)

    @command("reconnect", "/reconnect", "Reconecta la red actual", needs_connection=False)
    def c_reconnect(self, s: Session, key: str, args: str, raw: str) -> None:
        self.manager.reconnect(s.id)

    @command("raw", "/raw LÍNEA", "Envía una línea tal cual al servidor")
    def c_raw(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError("Uso: /raw LÍNEA")
        try:
            s.send_raw(_clean(args))
        except ProtocolError as exc:
            raise CommandError(f"Línea no válida: {exc}") from exc

    @command("ns", "/ns texto", "Habla con NickServ", )
    def c_ns(self, s, key, args, raw): s.say("NickServ", _clean(args), origin=key)

    @command("cs", "/cs texto", "Habla con ChanServ")
    def c_cs(self, s, key, args, raw): s.say("ChanServ", _clean(args), origin=key)

    @command("ms", "/ms texto", "Habla con MemoServ")
    def c_ms(self, s, key, args, raw): s.say("MemoServ", _clean(args), origin=key)

    @command("hs", "/hs texto", "Habla con HostServ")
    def c_hs(self, s, key, args, raw): s.say("HostServ", _clean(args), origin=key)

    @command("monitor", "/monitor +nick | -nick | list | clear", "Vigila la conexión de usuarios (MONITOR)")
    def c_monitor(self, s: Session, key: str, args: str, raw: str) -> None:
        a = args.strip()
        if a.startswith("+") and len(a) > 1:
            nicks = [n for n in _clean(a[1:]).replace(",", " ").split() if n]
            net = self.manager.config.network(s.id)
            if net:
                for n in nicks:
                    if n not in net.monitor:
                        net.monitor.append(n)
                self.manager.save_config()
            s.monitor_add(nicks)
        elif a.startswith("-") and len(a) > 1:
            nicks = [n for n in _clean(a[1:]).replace(",", " ").split() if n]
            if s.state.isupport.monitor is not None:
                s.send("MONITOR", "-", ",".join(nicks), origin=key)
            net = self.manager.config.network(s.id)
            if net:
                net.monitor = [n for n in net.monitor if n not in nicks]
                self.manager.save_config()
        elif a.lower() in ("list", "l", ""):
            if s.state.isupport.monitor is not None:
                s.send("MONITOR", "L", origin=key)
            else:
                net = self.manager.config.network(s.id)
                self._info(s, key, "Vigilados (ISON): " + (", ".join(net.monitor) if net and net.monitor else "ninguno"))
        elif a.lower() in ("clear", "c"):
            if s.state.isupport.monitor is not None:
                s.send("MONITOR", "C", origin=key)
            net = self.manager.config.network(s.id)
            if net:
                net.monitor = []
                self.manager.save_config()
        else:
            raise CommandError("Uso: /monitor +nick | -nick | list | clear")

    @command("history", "/history [n]", "Pide al servidor el historial reciente (draft/chathistory)")
    def c_history(self, s: Session, key: str, args: str, raw: str) -> None:
        if not ({"draft/chathistory", "chathistory"} & s.caps_enabled):
            raise CommandError("Este servidor no ofrece historial (chathistory)")
        target = self._target_name(s, key)
        if not target:
            raise CommandError("Usa /history en un canal o privado")
        n = int(args) if args.isdigit() else 50
        s.send("CHATHISTORY", "LATEST", target, "*", str(min(n, 500)), origin=key)

    @command("ignore", "/ignore [máscara [tipos]]", "Ignora a un usuario (tipos: all msg notice ctcp invite joinpart)",
             needs_connection=False)
    def c_ignore(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = args.split()
        if not parts:
            if not self.config.ignores:
                self._info(s, key, "La lista de ignorados está vacía")
            for r in self.config.ignores:
                self._info(s, key, f"{r.mask}  [{', '.join(r.types)}]")
            return
        mask = parts[0]
        if "!" not in mask and "@" not in mask:
            u = s.state.users.get(s.state.fold(mask))
            mask = f"*!*@{u.host}" if u and u.host else f"{mask}!*@*"
        types = [t.lower() for t in parts[1:]] or ["all"]
        try:
            self.manager.ignores.add(mask, types)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.manager.save_config()
        self._info(s, key, f"Ignorando {mask} ({', '.join(types)})")

    @command("unignore", "/unignore máscara", "Deja de ignorar", needs_connection=False)
    def c_unignore(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError("Uso: /unignore máscara")
        mask = args.split()[0]
        if "!" not in mask and "@" not in mask:
            mask_candidates = [r.mask for r in self.config.ignores if r.mask.lower().startswith(mask.lower() + "!")]
            mask = mask_candidates[0] if mask_candidates else mask
        if self.manager.ignores.remove(mask):
            self.manager.save_config()
            self._info(s, key, f"Ya no se ignora a {mask}")
        else:
            raise CommandError(f"{mask} no está en la lista de ignorados")

    @command("alias", "/alias [nombre [expansión]]", "Crea o lista alias ($1 $2 $1- $* $nick $chan)",
             needs_connection=False)
    def c_alias(self, s: Session, key: str, args: str, raw: str) -> None:
        name, _, body = args.partition(" ")
        if not name:
            for n, b in sorted(self.config.aliases.items()):
                self._info(s, key, f"/{n} → {b}")
            return
        name = name.lstrip("/").lower()
        if name in COMMANDS:
            raise CommandError(f"/{name} es un comando integrado")
        if not body:
            b = self.config.aliases.get(name)
            self._info(s, key, f"/{name} → {b}" if b else f"No existe el alias /{name}")
            return
        self.config.aliases[name] = body
        self.manager.save_config()
        engine = getattr(self.manager, "scripts", None)
        if engine is not None:
            engine.reload(self.config.aliases)
        self._info(s, key, f"Alias /{name} creado")

    @command("unalias", "/unalias nombre", "Elimina un alias", needs_connection=False)
    def c_unalias(self, s: Session, key: str, args: str, raw: str) -> None:
        name = args.strip().lstrip("/").lower()
        if self.config.aliases.pop(name, None) is None:
            raise CommandError(f"No existe el alias /{name}" + (" en las preferencias (los de scripts se editan en el "
                                                                 "editor de scripts)" if getattr(self.manager, "scripts", None) else ""))
        self.manager.save_config()
        engine = getattr(self.manager, "scripts", None)
        if engine is not None:
            engine.reload(self.config.aliases)
        self._info(s, key, f"Alias /{name} eliminado")

    @command("clear", "/clear", "Limpia la ventana actual", needs_connection=False)
    def c_clear(self, s: Session, key: str, args: str, raw: str) -> None:
        s.emit(ev.UiAction(s.id, "clear", key))

    @command("close", "/close", "Cierra la ventana actual", needs_connection=False)
    def c_close(self, s: Session, key: str, args: str, raw: str) -> None:
        s.emit(ev.UiAction(s.id, "close", key))

    @command("echo", "/echo texto", "Muestra texto localmente (útil en alias)", needs_connection=False)
    def c_echo(self, s: Session, key: str, args: str, raw: str) -> None:
        self._info(s, key, raw.lstrip())

    @command("dcc", "/dcc send nick archivo | chat nick | get nick | reject nick | close n | list",
             "Transferencias de archivos y chat directo (DCC)", needs_connection=False)
    def c_dcc(self, s: Session, key: str, args: str, raw: str) -> None:
        from .dcc import DccError, human_size
        dcc = self.manager.dcc
        sub, _, rest = args.partition(" ")
        sub = sub.lower()
        rest = rest.strip()
        try:
            if sub == "send":
                nick, _, path = rest.partition(" ")
                if not nick or not path:
                    raise CommandError("Uso: /dcc send nick ruta_del_archivo")
                dcc.send_file(s.id, nick, path.strip().strip('"'))
            elif sub == "chat":
                if not rest:
                    raise CommandError("Uso: /dcc chat nick")
                offer = dcc.find_offer(s.id, rest.split()[0], "chat")
                if offer:
                    dcc.accept(offer.id)
                else:
                    dcc.offer_chat(s.id, rest.split()[0])
            elif sub in ("get", "accept"):
                if not rest:
                    raise CommandError("Uso: /dcc get nick")
                offer = dcc.find_offer(s.id, rest.split()[0], "recv")
                if not offer:
                    raise CommandError(f"{rest.split()[0]} no te ha ofrecido ningún archivo")
                dcc.accept(offer.id)
            elif sub == "reject":
                offer = None
                for kind in ("recv", "chat"):
                    offer = offer or dcc.find_offer(s.id, rest.split()[0] if rest else "", kind)
                if not offer:
                    raise CommandError("No hay ofertas pendientes de ese nick")
                dcc.reject(offer.id)
            elif sub in ("close", "cancel"):
                if not rest.isdigit():
                    raise CommandError("Uso: /dcc close número (míralo con /dcc list)")
                dcc.cancel(int(rest))
            elif sub in ("list", ""):
                if not dcc.transfers:
                    self._info(s, key, "No hay transferencias DCC")
                for t in dcc.transfers.values():
                    i = t.info()
                    pct = f"{100 * i.transferred // i.size}%" if i.size else ""
                    self._info(s, key, f"[{i.id}] {i.kind} {i.nick} {i.filename} {human_size(i.size)} {pct} — {i.state}"
                                       + (f" ({i.error})" if i.error else ""))
            else:
                raise CommandError("Uso: /dcc send|chat|get|reject|close|list")
        except DccError as exc:
            raise CommandError(str(exc)) from exc

    @command("script", "/script reload | list | vars", "Gestiona los scripts estilo mIRC (Alt+R abre el editor)",
             needs_connection=False)
    def c_script(self, s: Session, key: str, args: str, raw: str) -> None:
        engine = getattr(self.manager, "scripts", None)
        if engine is None:
            raise CommandError("El motor de scripts no está disponible")
        sub = args.strip().lower()
        if sub == "reload":
            errors = engine.reload(self.config.aliases)
            self._info(s, key, f"Scripts recargados: {len(engine.aliases)} alias, {len(engine.events)} eventos")
            for e in errors:
                self._info(s, key, e, "error")
        elif sub in ("list", ""):
            for f in engine.script_files():
                self._info(s, key, f"Archivo: {f.name}")
            self._info(s, key, "Alias: " + (", ".join("/" + a for a in sorted(engine.aliases)) or "ninguno"))
            evs = ", ".join(f"{h.event}:{h.target}" for h in engine.events)
            self._info(s, key, "Eventos: " + (evs or "ninguno"))
        elif sub == "vars":
            if not engine.globals:
                self._info(s, key, "No hay variables globales")
            for k, v in sorted(engine.globals.items()):
                self._info(s, key, f"{k} = {v}")
        elif sub == "edit":
            s.emit(ev.UiAction(s.id, "script_editor", key))
        else:
            raise CommandError("Uso: /script reload | list | vars | edit")

    @command("plugins", "/plugins", "Lista los plugins cargados y disponibles", needs_connection=False)
    def c_plugins(self, s: Session, key: str, args: str, raw: str) -> None:
        host = self.manager.plugins
        if not host.plugins:
            self._info(s, key, "No hay plugins cargados")
        for p in host.plugins.values():
            cmds = ", ".join("/" + c for c in sorted(p.commands))
            self._info(s, key, f"{p.name} {p.version} — {p.description}" + (f" [{cmds}]" if cmds else ""))
        loaded = {p.path.resolve() for p in host.plugins.values()}
        avail = [p.stem for p in host.available() if p.resolve() not in loaded]
        if avail:
            self._info(s, key, "Disponibles sin cargar: " + ", ".join(avail))
        if host.directory:
            self._info(s, key, f"Carpeta de plugins: {host.directory}")

    @command("load", "/load nombre|ruta.py", "Carga un plugin de Python", needs_connection=False)
    def c_load(self, s: Session, key: str, args: str, raw: str) -> None:
        from .plugins import PluginError
        if not args:
            raise CommandError("Uso: /load nombre|ruta.py")
        try:
            p = self.manager.plugins.load(args)
        except PluginError as exc:
            raise CommandError(str(exc).splitlines()[0]) from exc
        self._info(s, key, f"Plugin {p.name} {p.version} cargado")

    @command("unload", "/unload nombre", "Descarga un plugin", needs_connection=False)
    def c_unload(self, s: Session, key: str, args: str, raw: str) -> None:
        from .plugins import PluginError
        try:
            self.manager.plugins.unload(args.strip())
        except PluginError as exc:
            raise CommandError(str(exc)) from exc
        self._info(s, key, f"Plugin {args.strip()} descargado")

    @command("reload", "/reload nombre", "Vuelve a cargar un plugin", needs_connection=False)
    def c_reload(self, s: Session, key: str, args: str, raw: str) -> None:
        from .plugins import PluginError
        try:
            p = self.manager.plugins.reload(args.strip())
        except PluginError as exc:
            raise CommandError(str(exc).splitlines()[0]) from exc
        self._info(s, key, f"Plugin {p.name} recargado")

    @command("lagcheck", "/lagcheck", "Mide la latencia con el servidor")
    def c_lagcheck(self, s: Session, key: str, args: str, raw: str) -> None:
        s._lag_sent = time.monotonic()
        s._write_now(f"PING :xirc-lag-{int(s._lag_sent * 1000)}")


def run_line(processor: CommandProcessor, session: Session, key: str, text: str) -> None:
    """Execute a command and report failures in the buffer instead of raising."""
    try:
        processor.execute(session, key, text)
    except CommandError as exc:
        session._info(key if key != "" else SERVER, str(exc), kind="error")
    except (ProtocolError, TransportError) as exc:
        session._info(key if key != "" else SERVER, f"No se pudo enviar: {exc}", kind="error")


__all__ = ["CommandProcessor", "CommandError", "COMMANDS", "expand_alias", "run_line", "ACTIVE", "IGNORE_TYPES"]
