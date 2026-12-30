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
from ..i18n import N_, _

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

# /help groups the commands by what they are for (a test checks that every command is in one group)
HELP_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (N_("Conexión"), ("server", "reconnect", "disconnect", "quit", "nick", "away", "back", "umode", "lagcheck",
                      "ping", "version", "raw")),
    (N_("Canales"), ("join", "part", "cycle", "hop", "topic", "names", "list", "invite", "key", "mode", "close")),
    (N_("Mensajes"), ("msg", "query", "notice", "me", "amsg", "ame", "ctcp", "echo", "clear", "history")),
    (N_("Usuarios"), ("whois", "whowas", "who", "monitor", "ignore", "unignore")),
    (N_("Moderación"), ("op", "deop", "voice", "devoice", "dehop", "kick", "ban", "unban", "kickban", "banlist")),
    (N_("Servicios"), ("ns", "cs", "hs", "ms")),
    (N_("Cifrado FiSH"), ("keyx", "setkey", "delkey")),
    (N_("Archivos (DCC)"), ("dcc",)),
    (N_("Scripts y plugins"), ("alias", "unalias", "script", "load", "unload", "reload", "plugins")),
    (N_("Ayuda"), ("help",)),
)


def command(name: str, usage: str, help_text: str, needs_connection: bool = True):
    def deco(fn: Callable) -> Callable:
        COMMANDS[name] = CommandInfo(name, usage, help_text, needs_connection)
        fn._xirc_command = name  # type: ignore[attr-defined]
        return fn
    return deco


def help_table(groups: list[tuple[str, tuple[str, ...]]], width: int = 78) -> list[str]:
    """The /help listing: one block per group, its title in a column and the commands in aligned columns,
    drawn in the chat's fixed-width font."""
    title_w = max(len(t) for t, _n in groups) + 2
    common = max((len(n) + 3 for _t, names in groups for n in names if "→" not in n), default=10)
    lines = []
    for title, names in groups:
        cells = ["/" + n if "→" not in n else "/" + n.replace("→", " → /") for n in names]
        cell_w = max(common, max(len(c) for c in cells) + 2)
        per_line = max(1, (width - title_w) // cell_w)
        for i in range(0, len(cells), per_line):
            head = title.ljust(title_w) if i == 0 else " " * title_w
            lines.append((head + "".join(c.ljust(cell_w) for c in cells[i:i + per_line])).rstrip())
    return lines


def _clean(text: str) -> str:
    if any(c in text for c in "\r\n\0"):
        raise CommandError(_("El texto contiene caracteres de control no permitidos (CR, LF o NUL)"))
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
            raise CommandError(_("Demasiados alias anidados"))
        if not text:
            return
        if not text.startswith("/") or text.startswith("//"):
            body = text[1:] if text.startswith("//") else text
            self._say(session, key, body)
            return
        name, _u, args = text[1:].partition(" ")
        name = name.lower()
        if not name:
            raise CommandError(_("Comando vacío"))
        engine = getattr(self.manager, "scripts", None)
        if engine is not None and not _from_script and engine.has_alias(name):
            from .mscript import ScriptError
            try:
                engine.run_alias(session, key, name, args.strip())
            except ScriptError as exc:
                raise CommandError(_('Error en el alias /{name}: {exc}').format(name=name, exc=exc)) from exc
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
            raise CommandError(_("No estás conectado a esta red (usa /server para conectar)"))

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
            raise CommandError(_("Indica un canal o usa el comando dentro de uno"))
        return name, args

    def _say(self, session: Session, key: str, text: str) -> None:
        if key.startswith("="):
            self._dcc_chat_send(session, key, _clean(text))
            return
        target = self._target_name(session, key)
        if not target:
            raise CommandError(_("Esta ventana no es un canal ni una conversación privada; usa /msg o /raw"))
        self._need(session)
        session.say(target, _clean(text), origin=key)

    def _info(self, session: Session, key: str, text: str, kind: str = "info") -> None:
        session._info(key or SERVER, text, kind=kind)

    # ============================================================ commands
    @command("help", N_("/help [comando]"), N_("Muestra la ayuda de los comandos"), needs_connection=False)
    def c_help(self, s: Session, key: str, args: str, raw: str) -> None:
        if args:
            name = ALIASES_BUILTIN.get(args.lstrip("/").lower(), args.lstrip("/").lower())
            info = COMMANDS.get(name)
            if info:
                self._info(s, key, f"{_(info.usage)} — {_(info.help)}")
            elif getattr(self.manager, "scripts", None) is not None and self.manager.scripts.has_alias(name):
                a = self.manager.scripts.aliases[name]
                self._info(s, key, _('/{name} es un alias de script ({source}:{line})').format(name=name, source=a.source, line=a.line))
            elif name in self.config.aliases:
                self._info(s, key, _('/{name} es un alias de: {x}').format(name=name, x=self.config.aliases[name]))
            elif getattr(self.manager, "plugins", None) is not None and name in self.manager.plugins.commands:
                owner, _cb, help_text = self.manager.plugins.commands[name]
                self._info(s, key, _('/{name} (plugin {name2}) — {x}').format(name=name, name2=owner.name, x=help_text or _('sin ayuda')))
            else:
                self._info(s, key, _("Comando desconocido: {args}").format(args=args), "error")
            return
        self._info(s, key, _("Comandos de xIRC · /help <comando> explica uno, p. ej. /help join"), "help")
        groups = [(_(title), names) for title, names in HELP_GROUPS]
        listed = {n for _t, names in HELP_GROUPS for n in names}
        others = tuple(sorted(n for n in COMMANDS if n not in listed))       # a command added without a group
        if others:
            groups.append((_("Otros"), others))
        engine = getattr(self.manager, "scripts", None)
        alias_names = tuple(sorted(engine.aliases) if engine is not None else sorted(self.config.aliases))
        if alias_names:
            groups.append((_("Tus alias"), alias_names))
        plugins = getattr(self.manager, "plugins", None)
        if plugins is not None and plugins.commands:
            groups.append((_("De plugins"), tuple(sorted(plugins.commands))))
        groups.append((_("Atajos"), tuple(f"{a}→{t}" for a, t in sorted(ALIASES_BUILTIN.items()))))
        for line in help_table(groups):
            self._info(s, key, line, "help")

    @command("join", N_("/join #canal[,#otro] [clave[,clave]]"), N_("Entra en uno o varios canales"))
    def c_join(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = args.split()
        if not parts:
            raise CommandError(_("Uso: /join #canal [clave]"))
        chans = [c if s.is_channel(c) else "#" + c for c in _clean(parts[0]).split(",") if c]
        keys = _clean(parts[1]).split(",") if len(parts) > 1 else []
        s.join(chans, keys)

    @command("part", N_("/part [#canal] [motivo]"), N_("Sale de un canal"))
    def c_part(self, s: Session, key: str, args: str, raw: str) -> None:
        words = args.split(" ", 1) if args else []
        if words and s.is_channel(words[0]):
            chan, reason = words[0], (words[1] if len(words) > 1 else "")
        else:
            chan, _ = self._channel_or_arg(s, key, [])
            reason = args
        reason = _clean(reason or self.manager.prefs.part_message)
        s.send("PART", chan, *([reason] if reason else []))

    @command("cycle", N_("/cycle [#canal]"), N_("Sale y vuelve a entrar en el canal"))
    def c_cycle(self, s: Session, key: str, args: str, raw: str) -> None:
        chan, _ = self._channel_or_arg(s, key, args.split())
        ch = s.state.channel(chan)
        s.send("PART", chan)
        s.join([chan], [ch.key] if ch and ch.key else [], focus=False)

    @command("msg", N_("/msg destino[,destino2] texto"), N_("Envía un mensaje a uno o varios destinatarios"))
    def c_msg(self, s: Session, key: str, args: str, raw: str) -> None:
        target, _u, text = args.partition(" ")
        if not target or not text:
            raise CommandError(_("Uso: /msg destino texto"))
        targets = [t for t in _clean(target).split(",") if t]
        for t in targets:
            if any(c in t for c in " \x07"):
                raise CommandError(_("Destino no válido"))
        # One PRIVMSG per target: always within TARGMAX and lets us echo per buffer.
        for t in targets:
            s.say(t, _clean(text), origin=key)

    @command("query", N_("/query nick [texto]"), N_("Abre una conversación privada"))
    def c_query(self, s: Session, key: str, args: str, raw: str) -> None:
        nick, _u, text = args.partition(" ")
        if not nick or s.is_channel(nick):
            raise CommandError(_("Uso: /query nick [texto]"))
        _clean(nick)
        s.open_query(nick, focus=True)
        if text:
            s.say(nick, _clean(text))

    @command("notice", N_("/notice destino texto"), N_("Envía un NOTICE"))
    def c_notice(self, s: Session, key: str, args: str, raw: str) -> None:
        target, _u, text = args.partition(" ")
        if not target or not text:
            raise CommandError(_("Uso: /notice destino texto"))
        s.say(_clean(target), _clean(text), notice=True, origin=key)

    def _dcc_chat_send(self, s: Session, key: str, text: str) -> None:
        from .dcc import DccError
        try:
            self.manager.dcc.chat_send(s.id, key[1:], text)
        except DccError as exc:
            raise CommandError(str(exc)) from exc

    @command("me", N_("/me acción"), N_("Envía una acción (CTCP ACTION)"), needs_connection=False)
    def c_me(self, s: Session, key: str, args: str, raw: str) -> None:
        if key.startswith("="):
            from ..protocol import ctcp as _ctcp
            self._dcc_chat_send(s, key, _ctcp.action(_clean(raw.lstrip())))
            return
        self._need(s)
        target = self._target_name(s, key)
        if not target:
            raise CommandError(_("/me solo funciona en canales y privados"))
        s.say(target, _clean(raw.lstrip()), action=True, origin=key)

    @command("amsg", N_("/amsg texto"), N_("Envía un mensaje a todos los canales de la red"))
    def c_amsg(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError(_("Uso: /amsg texto"))
        for ch in list(s.state.channels.values()):
            s.say(ch.name, _clean(args))

    @command("ame", N_("/ame acción"), N_("Envía una acción a todos los canales de la red"))
    def c_ame(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError(_("Uso: /ame acción"))
        for ch in list(s.state.channels.values()):
            s.say(ch.name, _clean(args), action=True)

    @command("ctcp", N_("/ctcp nick COMANDO [args]"), N_("Envía una petición CTCP"))
    def c_ctcp(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = args.split(" ", 2)
        if len(parts) < 2:
            raise CommandError(_("Uso: /ctcp nick COMANDO [args]"))
        arg = parts[2] if len(parts) > 2 else ""
        if parts[1].upper() == "PING" and not arg:
            arg = str(int(time.time() * 1000))
        s.send_ctcp(_clean(parts[0]), _clean(parts[1]), _clean(arg))

    @command("ping", N_("/ping nick"), N_("Mide la latencia con un usuario (CTCP PING)"))
    def c_ping(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError(_("Uso: /ping nick"))
        s.send_ctcp(_clean(args.split()[0]), "PING", str(int(time.time() * 1000)))

    @command("version", N_("/version nick"), N_("Pregunta qué cliente usa un usuario (CTCP VERSION)"))
    def c_version(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError(_("Uso: /version nick"))
        s.send_ctcp(_clean(args.split()[0]), "VERSION")

    @command("nick", N_("/nick nuevo_nick"), N_("Cambia tu nick"))
    def c_nick(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args or not valid_nick(args.split()[0]):
            raise CommandError(_("Uso: /nick nuevo_nick (nick válido)"))
        s.send("NICK", args.split()[0])

    # ------------------------------------------------------------ FiSH
    def _fish(self):
        store = getattr(self.manager, "fish", None)
        if store is None:
            raise CommandError(_("El cifrado FiSH no está disponible"))
        return store

    def _fish_target(self, s: Session, key: str, args: list[str]) -> tuple[str, list[str]]:
        if args and (s.is_channel(args[0]) or (len(args) > 1 and not args[0].lower().startswith(("cbc:", "ecb:")))):
            return args[0], args[1:]
        target = self._target_name(s, key)
        if not target:
            raise CommandError(_("Indica el canal o el nick, o usa el comando en su ventana"))
        return target, args

    @command("setkey", N_("/setkey [#canal|nick] [cbc:|ecb:]clave"),
             N_("Activa el cifrado FiSH con una clave compartida (CBC si no indicas el modo)"), needs_connection=False)
    def c_setkey(self, s: Session, key: str, args: str, raw: str) -> None:
        from . import fish
        parts = raw.split()
        target, rest = self._fish_target(s, key, parts)
        if not rest:
            raise CommandError(_("Uso: /setkey [#canal|nick] [cbc:|ecb:]clave"))
        value = " ".join(rest)
        try:
            persisted = self._fish().set(s.id, target, value)
            k, mode = fish.parse_key(value)
        except fish.FishError as exc:
            raise CommandError(str(exc)) from exc
        s._info(key, _('🔒 Cifrado FiSH activado para {target} ({x}). Huella: {x2}. Quien quiera leerte necesita la misma clave.').format(target=target, x=mode.upper(), x2=fish.fingerprint(k)))
        if not persisted:
            s._info(key, _("⚠ No hay almacén de contraseñas del sistema: la clave solo dura hasta que cierres xIRC."),
                    kind="error")

    @command("delkey", N_("/delkey [#canal|nick]"), N_("Desactiva el cifrado FiSH y borra la clave"), needs_connection=False)
    def c_delkey(self, s: Session, key: str, args: str, raw: str) -> None:
        target, _r = self._fish_target(s, key, raw.split()[:1])
        removed = self._fish().delete(s.id, target)
        s._info(key, _('Cifrado FiSH desactivado para {target}').format(target=target) if removed else _('{target} no tenía clave FiSH').format(target=target))

    @command("key", N_("/key [#canal|nick]"), N_("Muestra si una conversación está cifrada con FiSH (y la huella de la clave)"),
             needs_connection=False)
    def c_key(self, s: Session, key: str, args: str, raw: str) -> None:
        from . import fish
        parts = raw.split()
        if not parts and not self._target_name(s, key):
            targets = self._fish().targets(s.id)
            s._info(key, _("Conversaciones cifradas: ") + (", ".join(targets) if targets else _("ninguna")))
            return
        target, _r = self._fish_target(s, key, parts[:1])
        fk = self._fish().get(s.id, target)
        s._info(key, _('🔒 {target}: cifrado FiSH {x}, huella {x2}').format(target=target, x=fk[1].upper(), x2=fish.fingerprint(fk[0])) if fk
                else _('{target}: sin cifrar').format(target=target))

    @command("keyx", N_("/keyx [nick] [ecb]"), N_("Intercambia una clave FiSH con un nick (DH1080); CBC por defecto"))
    def c_keyx(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = raw.split()
        nick = parts[0] if parts and parts[0].lower() != "ecb" else self._target_name(s, key)
        if not nick or s.is_channel(nick):
            raise CommandError(_("Uso: /keyx nick (solo en privado)"))
        try:
            s.keyx(nick, cbc="ecb" not in [p.lower() for p in parts])
        except TransportError as exc:
            raise CommandError(str(exc)) from exc

    @command("topic", N_("/topic [#canal] [nuevo tema]"), N_("Muestra o cambia el tema del canal"))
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

    @command("mode", N_("/mode [destino] modos [args]"), N_("Consulta o cambia modos"))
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

    @command("umode", N_("/umode modos"), N_("Cambia tus modos de usuario"))
    def c_umode(self, s: Session, key: str, args: str, raw: str) -> None:
        s.send("MODE", s.state.nick, *_clean(args).split(), origin=key)

    def _prefix_mode(self, s: Session, key: str, args: str, mode: str, adding: bool) -> None:
        parts = _clean(args).split()
        chan, nicks = self._channel_or_arg(s, key, parts)
        if not nicks:
            raise CommandError(_("Indica al menos un nick"))
        if mode not in s.state.isupport.prefix_modes:
            raise CommandError(_('El servidor no admite el modo +{mode}').format(mode=mode))
        per = max(1, s.state.isupport.modes_per_line)
        for i in range(0, len(nicks), per):
            group = nicks[i:i + per]
            s.send("MODE", chan, ("+" if adding else "-") + mode * len(group), *group, origin=key)

    @command("op", N_("/op nick [nick…]"), N_("Da operador (+o)"))
    def c_op(self, s, key, args, raw): self._prefix_mode(s, key, args, "o", True)

    @command("deop", N_("/deop nick [nick…]"), N_("Quita operador (-o)"))
    def c_deop(self, s, key, args, raw): self._prefix_mode(s, key, args, "o", False)

    @command("voice", N_("/voice nick [nick…]"), N_("Da voz (+v)"))
    def c_voice(self, s, key, args, raw): self._prefix_mode(s, key, args, "v", True)

    @command("devoice", N_("/devoice nick [nick…]"), N_("Quita voz (-v)"))
    def c_devoice(self, s, key, args, raw): self._prefix_mode(s, key, args, "v", False)

    @command("hop", N_("/hop nick [nick…]"), N_("Da half-op (+h)"))
    def c_hop(self, s, key, args, raw): self._prefix_mode(s, key, args, "h", True)

    @command("dehop", N_("/dehop nick [nick…]"), N_("Quita half-op (-h)"))
    def c_dehop(self, s, key, args, raw): self._prefix_mode(s, key, args, "h", False)

    @command("kick", N_("/kick [#canal] nick [motivo]"), N_("Expulsa a un usuario del canal"))
    def c_kick(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = _clean(args).split(" ")
        chan, rest = self._channel_or_arg(s, key, parts)
        if not rest or not rest[0]:
            raise CommandError(_("Uso: /kick [#canal] nick [motivo]"))
        nick, reason = rest[0], " ".join(rest[1:])
        s.send("KICK", chan, nick, *([reason] if reason else []), origin=key)

    def _ban_mask(self, s: Session, who: str) -> str:
        if any(c in who for c in "!@*"):
            return who
        u = s.state.users.get(s.state.fold(who))
        if u and u.host:
            return f"*!*@{u.host}"
        return f"{who}!*@*"

    @command("ban", N_("/ban [#canal] nick|máscara"), N_("Banea a un usuario (por host si se conoce)"))
    def c_ban(self, s: Session, key: str, args: str, raw: str) -> None:
        chan, rest = self._channel_or_arg(s, key, _clean(args).split())
        if not rest:
            raise CommandError(_("Uso: /ban [#canal] nick|máscara"))
        for who in rest:
            s.send("MODE", chan, "+b", self._ban_mask(s, who), origin=key)

    @command("unban", N_("/unban [#canal] máscara"), N_("Quita un ban"))
    def c_unban(self, s: Session, key: str, args: str, raw: str) -> None:
        chan, rest = self._channel_or_arg(s, key, _clean(args).split())
        if not rest:
            raise CommandError(_("Uso: /unban [#canal] máscara"))
        for mask in rest:
            s.send("MODE", chan, "-b", mask, origin=key)

    @command("kickban", N_("/kickban [#canal] nick [motivo]"), N_("Banea y expulsa a un usuario"))
    def c_kickban(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = _clean(args).split(" ")
        chan, rest = self._channel_or_arg(s, key, parts)
        if not rest or not rest[0]:
            raise CommandError(_("Uso: /kickban [#canal] nick [motivo]"))
        s.send("MODE", chan, "+b", self._ban_mask(s, rest[0]), origin=key)
        s.send("KICK", chan, rest[0], *([" ".join(rest[1:])] if rest[1:] else []), origin=key)

    @command("banlist", N_("/banlist [#canal]"), N_("Muestra la lista de bans del canal"))
    def c_banlist(self, s: Session, key: str, args: str, raw: str) -> None:
        chan, _ = self._channel_or_arg(s, key, args.split())
        s.send("MODE", chan, "+b", origin=key)

    @command("invite", N_("/invite nick [#canal]"), N_("Invita a un usuario a un canal"))
    def c_invite(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = _clean(args).split()
        if not parts:
            raise CommandError(_("Uso: /invite nick [#canal]"))
        chan, _u = self._channel_or_arg(s, key, parts[1:2])
        s.send("INVITE", parts[0], chan, origin=key)

    @command("whois", N_("/whois nick"), N_("Información sobre un usuario"))
    def c_whois(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            target = self._target_name(s, key)
            if not target or s.is_channel(target):
                raise CommandError(_("Uso: /whois nick"))
            args = target
        s.request_whois(_clean(args.split()[0]), origin=key)

    @command("whowas", N_("/whowas nick"), N_("Información sobre un usuario ya desconectado"))
    def c_whowas(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError(_("Uso: /whowas nick"))
        s.send("WHOWAS", _clean(args.split()[0]), origin=key)

    @command("who", N_("/who máscara|#canal"), N_("Consulta WHO"))
    def c_who(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            args = self._target_name(s, key)
        if not args:
            raise CommandError(_("Uso: /who máscara"))
        s.request_who(_clean(args.split()[0]), origin=key)

    @command("names", N_("/names [#canal]"), N_("Lista los usuarios de un canal"))
    def c_names(self, s: Session, key: str, args: str, raw: str) -> None:
        chan = args.split()[0] if args else self._target_name(s, key)
        if not chan:
            raise CommandError(_("Uso: /names #canal"))
        s.send("NAMES", _clean(chan), origin=key)

    @command("list", N_("/list [filtro]"), N_("Abre la lista de canales del servidor"))
    def c_list(self, s: Session, key: str, args: str, raw: str) -> None:
        s.emit(ev.UiAction(s.id, "channel_list", key, args))
        s.send("LIST", *([_clean(args)] if args else []))

    @command("away", N_("/away [motivo]"), N_("Te marca como ausente"))
    def c_away(self, s: Session, key: str, args: str, raw: str) -> None:
        s.send("AWAY", _clean(args or self.manager.prefs.away_message or _("Ausente")), origin=key)

    @command("back", N_("/back"), N_("Quita el estado de ausente"))
    def c_back(self, s: Session, key: str, args: str, raw: str) -> None:
        s.send("AWAY", origin=key)

    @command("quit", N_("/quit [mensaje]"), N_("Se desconecta de la red"), needs_connection=False)
    def c_quit(self, s: Session, key: str, args: str, raw: str) -> None:
        self.manager.disconnect(s.id, _clean(args) if args else None)

    @command("disconnect", N_("/disconnect"), N_("Se desconecta de la red actual"), needs_connection=False)
    def c_disconnect(self, s: Session, key: str, args: str, raw: str) -> None:
        self.manager.disconnect(s.id, None)

    @command("server", N_("/server [-m] [servidor [+]puerto [contraseña]]"),
             N_("Sin argumentos reconecta la red actual. Con servidor, conecta como en mIRC: + delante del puerto "
                "activa TLS, y una contraseña usuario/red@dispositivo:clave entra en esa red de xBNC"),
             needs_connection=False)
    def c_server(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args.strip():
            self.manager.connect(s.id)
            return
        from . import xbnc
        try:
            line = xbnc.parse_connect_line("/server " + args)
        except ValueError:
            line = None
        if line is not None and not (line.network or line.device):
            line = None   # "user:password" is an ordinary server password (ZNC and others use it too)
        if line is not None and line.host and not line.network:
            raise CommandError(_("Indica la red de xBNC: usuario/red@dispositivo:contraseña (p. ej. "
                                 "alice/ExampleNet@xirc:contraseña). Para conectar todas tus redes a la vez, "
                                 "usa xBNC → Mis xBNC → Añadir…"))
        parts = args.split()
        if line is None or not line.host:
            # /server host [port] [password] where the password is not an xBNC login
            parts = [p for p in parts if not (p.startswith("-") and not p[1:].isdigit())]
            if not parts:
                raise CommandError(_("Uso: /server servidor [+]puerto [contraseña]"))
            host, _sep, port_in_host = parts[0].partition(":")
            port_txt = parts[1] if len(parts) > 1 else (port_in_host or "+6697")
            if not port_txt.lstrip("+").isdigit():
                raise CommandError(_("Puerto no válido: {port}").format(port=port_txt))
            password = " ".join(parts[2:])
            try:
                net_id = self.manager.server_command(host, int(port_txt.lstrip("+")), port_txt.startswith("+") or
                                                     port_txt.lstrip("+") == "6697", password, None)
            except ValueError as exc:
                raise CommandError(str(exc)) from None
        else:
            tls = line.tls if line.tls is not None else (line.port in (0, 6697, 8443))
            port = line.port or (6697 if tls else 6667)
            pw = line.password
            if not pw:
                raise CommandError(_("Escribe tu contraseña después de «:» (usuario/red@dispositivo:contraseña)"))
            try:
                net_id = self.manager.server_command(line.host, port, tls, pw, line)
            except ValueError as exc:
                raise CommandError(str(exc)) from None
        self._info(s, key, _("Conectando a {name}…").format(name=self.manager.network_name(net_id)))

    @command("reconnect", N_("/reconnect"), N_("Reconecta la red actual"), needs_connection=False)
    def c_reconnect(self, s: Session, key: str, args: str, raw: str) -> None:
        self.manager.reconnect(s.id)

    @command("raw", N_("/raw LÍNEA"), N_("Envía una línea tal cual al servidor"))
    def c_raw(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError(_("Uso: /raw LÍNEA"))
        try:
            s.send_raw(_clean(args))
        except ProtocolError as exc:
            raise CommandError(_('Línea no válida: {exc}').format(exc=exc)) from exc

    @command("ns", N_("/ns texto"), N_("Habla con NickServ"), )
    def c_ns(self, s, key, args, raw): s.say("NickServ", _clean(args), origin=key)

    @command("cs", N_("/cs texto"), N_("Habla con ChanServ"))
    def c_cs(self, s, key, args, raw): s.say("ChanServ", _clean(args), origin=key)

    @command("ms", N_("/ms texto"), N_("Habla con MemoServ"))
    def c_ms(self, s, key, args, raw): s.say("MemoServ", _clean(args), origin=key)

    @command("hs", N_("/hs texto"), N_("Habla con HostServ"))
    def c_hs(self, s, key, args, raw): s.say("HostServ", _clean(args), origin=key)

    @command("monitor", N_("/monitor +nick | -nick | list | clear"), N_("Vigila la conexión de usuarios (MONITOR)"))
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
                self._info(s, key, _("Vigilados (ISON): ") + (", ".join(net.monitor) if net and net.monitor else _("ninguno")))
        elif a.lower() in ("clear", "c"):
            if s.state.isupport.monitor is not None:
                s.send("MONITOR", "C", origin=key)
            net = self.manager.config.network(s.id)
            if net:
                net.monitor = []
                self.manager.save_config()
        else:
            raise CommandError(_("Uso: /monitor +nick | -nick | list | clear"))

    @command("history", N_("/history [n]"), N_("Pide al servidor el historial reciente (draft/chathistory)"))
    def c_history(self, s: Session, key: str, args: str, raw: str) -> None:
        if not ({"draft/chathistory", "chathistory"} & s.caps_enabled):
            raise CommandError(_("Este servidor no ofrece historial (chathistory)"))
        target = self._target_name(s, key)
        if not target:
            raise CommandError(_("Usa /history en un canal o privado"))
        n = int(args) if args.isdigit() else 50
        s.send("CHATHISTORY", "LATEST", target, "*", str(min(n, 500)), origin=key)

    @command("ignore", N_("/ignore [máscara [tipos]]"), N_("Ignora a un usuario (tipos: all msg notice ctcp invite joinpart)"),
             needs_connection=False)
    def c_ignore(self, s: Session, key: str, args: str, raw: str) -> None:
        parts = args.split()
        if not parts:
            if not self.config.ignores:
                self._info(s, key, _("La lista de ignorados está vacía"))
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
        self._info(s, key, _('Ignorando {mask} ({x})').format(mask=mask, x=', '.join(types)))

    @command("unignore", N_("/unignore máscara"), N_("Deja de ignorar"), needs_connection=False)
    def c_unignore(self, s: Session, key: str, args: str, raw: str) -> None:
        if not args:
            raise CommandError(_("Uso: /unignore máscara"))
        mask = args.split()[0]
        if "!" not in mask and "@" not in mask:
            mask_candidates = [r.mask for r in self.config.ignores if r.mask.lower().startswith(mask.lower() + "!")]
            mask = mask_candidates[0] if mask_candidates else mask
        if self.manager.ignores.remove(mask):
            self.manager.save_config()
            self._info(s, key, _('Ya no se ignora a {mask}').format(mask=mask))
        else:
            raise CommandError(_('{mask} no está en la lista de ignorados').format(mask=mask))

    @command("alias", N_("/alias [nombre [expansión]]"), N_("Crea o lista alias ($1 $2 $1- $* $nick $chan)"),
             needs_connection=False)
    def c_alias(self, s: Session, key: str, args: str, raw: str) -> None:
        name, _u, body = args.partition(" ")
        if not name:
            for n, b in sorted(self.config.aliases.items()):
                self._info(s, key, f"/{n} → {b}")
            return
        name = name.lstrip("/").lower()
        if name in COMMANDS:
            raise CommandError(_('/{name} es un comando integrado').format(name=name))
        if not body:
            b = self.config.aliases.get(name)
            self._info(s, key, f"/{name} → {b}" if b else _('No existe el alias /{name}').format(name=name))
            return
        self.config.aliases[name] = body
        self.manager.save_config()
        engine = getattr(self.manager, "scripts", None)
        if engine is not None:
            engine.reload(self.config.aliases)
        self._info(s, key, _('Alias /{name} creado').format(name=name))

    @command("unalias", N_("/unalias nombre"), N_("Elimina un alias"), needs_connection=False)
    def c_unalias(self, s: Session, key: str, args: str, raw: str) -> None:
        name = args.strip().lstrip("/").lower()
        if self.config.aliases.pop(name, None) is None:
            raise CommandError(_('No existe el alias /{name}').format(name=name) + (_(" en las preferencias (los de scripts se editan en el "
                                                                 "editor de scripts)") if getattr(self.manager, "scripts", None) else ""))
        self.manager.save_config()
        engine = getattr(self.manager, "scripts", None)
        if engine is not None:
            engine.reload(self.config.aliases)
        self._info(s, key, _('Alias /{name} eliminado').format(name=name))

    @command("clear", N_("/clear"), N_("Limpia la ventana actual"), needs_connection=False)
    def c_clear(self, s: Session, key: str, args: str, raw: str) -> None:
        s.emit(ev.UiAction(s.id, "clear", key))

    @command("close", N_("/close"), N_("Cierra la ventana actual"), needs_connection=False)
    def c_close(self, s: Session, key: str, args: str, raw: str) -> None:
        s.emit(ev.UiAction(s.id, "close", key))

    @command("echo", N_("/echo texto"), N_("Muestra texto localmente (útil en alias)"), needs_connection=False)
    def c_echo(self, s: Session, key: str, args: str, raw: str) -> None:
        self._info(s, key, raw.lstrip())

    @command("dcc", N_("/dcc send nick archivo | chat nick | get nick | reject nick | close n | list"),
             N_("Transferencias de archivos y chat directo (DCC)"), needs_connection=False)
    def c_dcc(self, s: Session, key: str, args: str, raw: str) -> None:
        from .dcc import DccError, human_size
        dcc = self.manager.dcc
        sub, _u, rest = args.partition(" ")
        sub = sub.lower()
        rest = rest.strip()
        try:
            if sub == "send":
                nick, _u, path = rest.partition(" ")
                if not nick or not path:
                    raise CommandError(_("Uso: /dcc send nick ruta_del_archivo"))
                dcc.send_file(s.id, nick, path.strip().strip('"'))
            elif sub == "chat":
                if not rest:
                    raise CommandError(_("Uso: /dcc chat nick"))
                offer = dcc.find_offer(s.id, rest.split()[0], "chat")
                if offer:
                    dcc.accept(offer.id)
                else:
                    dcc.offer_chat(s.id, rest.split()[0])
            elif sub in ("get", "accept"):
                if not rest:
                    raise CommandError(_("Uso: /dcc get nick"))
                offer = dcc.find_offer(s.id, rest.split()[0], "recv")
                if not offer:
                    raise CommandError(_('{x} no te ha ofrecido ningún archivo').format(x=rest.split()[0]))
                dcc.accept(offer.id)
            elif sub == "reject":
                offer = None
                for kind in ("recv", "chat"):
                    offer = offer or dcc.find_offer(s.id, rest.split()[0] if rest else "", kind)
                if not offer:
                    raise CommandError(_("No hay ofertas pendientes de ese nick"))
                dcc.reject(offer.id)
            elif sub in ("close", "cancel"):
                if not rest.isdigit():
                    raise CommandError(_("Uso: /dcc close número (míralo con /dcc list)"))
                dcc.cancel(int(rest))
            elif sub in ("list", ""):
                if not dcc.transfers:
                    self._info(s, key, _("No hay transferencias DCC"))
                for t in dcc.transfers.values():
                    i = t.info()
                    pct = f"{100 * i.transferred // i.size}%" if i.size else ""
                    self._info(s, key, f"[{i.id}] {i.kind} {i.nick} {i.filename} {human_size(i.size)} {pct} — {i.state}"
                                       + (f" ({i.error})" if i.error else ""))
            else:
                raise CommandError(_("Uso: /dcc send|chat|get|reject|close|list"))
        except DccError as exc:
            raise CommandError(str(exc)) from exc

    @command("script", N_("/script reload | list | vars"), N_("Gestiona los scripts estilo mIRC (Alt+R abre el editor)"),
             needs_connection=False)
    def c_script(self, s: Session, key: str, args: str, raw: str) -> None:
        engine = getattr(self.manager, "scripts", None)
        if engine is None:
            raise CommandError(_("El motor de scripts no está disponible"))
        sub = args.strip().lower()
        if sub == "reload":
            errors = engine.reload(self.config.aliases)
            self._info(s, key, _("Scripts recargados: {aliases} alias, {events} eventos").format(
                aliases=len(engine.aliases), events=len(engine.events)))
            for e in errors:
                self._info(s, key, e, "error")
        elif sub in ("list", ""):
            for f in engine.script_files():
                self._info(s, key, _('Archivo: {name}').format(name=f.name))
            self._info(s, key, _("Alias: ") + (", ".join("/" + a for a in sorted(engine.aliases)) or _("ninguno")))
            evs = ", ".join(f"{h.event}:{h.target}" for h in engine.events)
            self._info(s, key, _("Eventos: ") + (evs or _("ninguno")))
        elif sub == "vars":
            if not engine.globals:
                self._info(s, key, _("No hay variables globales"))
            for k, v in sorted(engine.globals.items()):
                self._info(s, key, f"{k} = {v}")
        elif sub == "edit":
            s.emit(ev.UiAction(s.id, "script_editor", key))
        else:
            raise CommandError(_("Uso: /script reload | list | vars | edit"))

    @command("plugins", N_("/plugins"), N_("Lista los plugins cargados y disponibles"), needs_connection=False)
    def c_plugins(self, s: Session, key: str, args: str, raw: str) -> None:
        host = self.manager.plugins
        if not host.plugins:
            self._info(s, key, _("No hay plugins cargados"))
        for p in host.plugins.values():
            cmds = ", ".join("/" + c for c in sorted(p.commands))
            self._info(s, key, f"{p.name} {p.version} — {p.description}" + (f" [{cmds}]" if cmds else ""))
        loaded = {p.path.resolve() for p in host.plugins.values()}
        avail = [p.stem for p in host.available() if p.resolve() not in loaded]
        if avail:
            self._info(s, key, _("Disponibles sin cargar: ") + ", ".join(avail))
        if host.directory:
            self._info(s, key, _('Carpeta de plugins: {directory}').format(directory=host.directory))

    @command("load", N_("/load nombre|ruta.py"), N_("Carga un plugin de Python"), needs_connection=False)
    def c_load(self, s: Session, key: str, args: str, raw: str) -> None:
        from .plugins import PluginError
        if not args:
            raise CommandError(_("Uso: /load nombre|ruta.py"))
        try:
            p = self.manager.plugins.load(args)
        except PluginError as exc:
            raise CommandError(str(exc).splitlines()[0]) from exc
        self._info(s, key, _('Plugin {name} {version} cargado').format(name=p.name, version=p.version))

    @command("unload", N_("/unload nombre"), N_("Descarga un plugin"), needs_connection=False)
    def c_unload(self, s: Session, key: str, args: str, raw: str) -> None:
        from .plugins import PluginError
        try:
            self.manager.plugins.unload(args.strip())
        except PluginError as exc:
            raise CommandError(str(exc)) from exc
        self._info(s, key, _("Plugin {name} descargado").format(name=args.strip()))

    @command("reload", N_("/reload nombre"), N_("Vuelve a cargar un plugin"), needs_connection=False)
    def c_reload(self, s: Session, key: str, args: str, raw: str) -> None:
        from .plugins import PluginError
        try:
            p = self.manager.plugins.reload(args.strip())
        except PluginError as exc:
            raise CommandError(str(exc).splitlines()[0]) from exc
        self._info(s, key, _('Plugin {name} recargado').format(name=p.name))

    @command("lagcheck", N_("/lagcheck"), N_("Mide la latencia con el servidor"))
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
        session._info(key if key != "" else SERVER, _('No se pudo enviar: {exc}').format(exc=exc), kind="error")


__all__ = ["CommandProcessor", "CommandError", "COMMANDS", "expand_alias", "run_line", "ACTIVE", "IGNORE_TYPES"]
