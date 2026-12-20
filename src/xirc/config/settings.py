"""Persistent configuration: networks, preferences, aliases and ignore rules.

Stored as JSON in the user's configuration directory. Secrets (passwords) are
never written here; see :mod:`xirc.config.secrets`.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, get_type_hints

log = logging.getLogger(__name__)

CONFIG_VERSION = 1
AUTH_METHODS = ("none", "sasl_plain", "sasl_external", "nickserv")
IP_PREFERENCES = ("any", "ipv4", "ipv6")
BUILTIN_THEMES = ("dark", "light", "contrast", "solarized", "dracula", "nord", "gruvbox")
NETWORK_KINDS = ("irc", "xbnc")
MESSAGE_STYLES = ("classic", "modern")


@dataclass
class ServerEntry:
    host: str = ""
    port: int = 6697
    tls: bool = True

    def validate(self) -> None:
        if not self.host or any(c in self.host for c in " \r\n\0/"):
            raise ValueError("Nombre de servidor no válido")
        if not 1 <= int(self.port) <= 65535:
            raise ValueError("Puerto fuera de rango (1-65535)")


@dataclass
class ChannelPrefs:
    mute: bool = False            # no notifications for this channel
    hide_joinpart: bool | None = None  # None = use global preference
    favorite: bool = False
    flood_protect: bool = False       # act against users flooding the channel (needs op)
    flood_lines: int = 5
    flood_seconds: int = 3
    flood_action: str = "kick"        # kick | ban | kickban


@dataclass
class Identity:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    name: str = "Principal"
    nick: str = "xirc_user"
    alt_nicks: list[str] = field(default_factory=list)
    username: str = "xirc"
    realname: str = "xIRC user"


@dataclass
class NetworkConfig:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = "Nueva red"
    kind: str = "irc"                # irc | xbnc
    bnc_user: str = ""               # xBNC account
    bnc_device: str = ""             # device name (own read cursor and pending history)
    bnc_network: str = ""            # xBNC network short name; empty = all networks (bouncer-networks)
    bnc_panel_url: str = ""          # web panel, e.g. https://bnc.example.org:8443
    bnc_netid: str = ""              # internal: network id when this entry was created by bouncer-networks
    bnc_parent: str = ""             # internal: id of the xBNC account entry that owns this network
    identity_id: str = ""            # empty = use the nick/user/realname of this network
    servers: list[ServerEntry] = field(default_factory=list)
    nick: str = "xirc_user"
    alt_nicks: list[str] = field(default_factory=list)
    username: str = "xirc"
    realname: str = "xIRC user"
    auth_method: str = "none"
    auth_username: str = ""        # SASL account / NickServ account
    has_server_password: bool = False
    has_auth_password: bool = False
    client_cert: str = ""          # PEM path (cert, may include key)
    client_key: str = ""           # PEM path (optional)
    ca_file: str = ""              # extra trusted CA bundle (self-hosted servers)
    autoconnect: bool = False
    autojoin: list[str] = field(default_factory=list)   # "#chan" or "#chan key"
    perform: list[str] = field(default_factory=list)    # commands run after connect
    monitor: list[str] = field(default_factory=list)    # nicks to watch (MONITOR)
    fish_targets: list[str] = field(default_factory=list)   # channels/nicks with a FiSH key (keys in keyring)
    ip_preference: str = "any"
    connect_timeout: int = 20
    ping_interval: int = 90
    ping_timeout: int = 60
    reconnect: bool = True
    reconnect_delay: int = 5
    reconnect_max_delay: int = 300
    reconnect_max_attempts: int = 0  # 0 = unlimited
    sasl_required: bool = False
    fallback_encoding: str = "cp1252"
    request_history: bool = True     # draft/chathistory on join, if supported
    proxy_type: str = "none"         # none | socks5 | http
    proxy_host: str = ""
    proxy_port: int = 1080
    proxy_username: str = ""
    has_proxy_password: bool = False
    channel_prefs: dict[str, ChannelPrefs] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.name.strip():
            raise ValueError("La red necesita un nombre")
        if self.kind not in NETWORK_KINDS:
            raise ValueError("Tipo de conexión no válido")
        if self.kind == "xbnc":
            if not self.bnc_user or any(c in self.bnc_user for c in " :/@\r\n\0"):
                raise ValueError("Usuario de xBNC no válido")
            for v, label in ((self.bnc_device, "dispositivo"), (self.bnc_network, "red")):
                if v and any(c in v for c in " :/@\r\n\0"):
                    raise ValueError(f"Nombre de {label} de xBNC no válido")
        if not self.servers:
            raise ValueError("La red necesita al menos un servidor")
        for s in self.servers:
            s.validate()
        if not valid_nick(self.nick):
            raise ValueError(f"Nick no válido: {self.nick!r}")
        for n in self.alt_nicks:
            if not valid_nick(n):
                raise ValueError(f"Nick alternativo no válido: {n!r}")
        if not self.username or any(c in self.username for c in " @\r\n\0"):
            raise ValueError("Nombre de usuario (ident) no válido")
        if self.auth_method not in AUTH_METHODS:
            raise ValueError("Método de autenticación desconocido")
        if self.auth_method == "sasl_external" and not self.client_cert:
            raise ValueError("SASL EXTERNAL necesita un certificado de cliente")
        if self.ip_preference not in IP_PREFERENCES:
            raise ValueError("Preferencia IP no válida")
        if self.proxy_type not in ("none", "socks5", "http"):
            raise ValueError("Tipo de proxy no válido")
        if self.proxy_type != "none":
            if not self.proxy_host or any(c in self.proxy_host for c in " \r\n\0/"):
                raise ValueError("Servidor proxy no válido")
            if not 1 <= int(self.proxy_port) <= 65535:
                raise ValueError("Puerto del proxy fuera de rango")
        for line in self.autojoin + self.perform + self.monitor:
            if any(c in line for c in "\r\n\0"):
                raise ValueError("Saltos de línea no permitidos")


@dataclass
class IgnoreRule:
    mask: str = ""                       # nick!user@host with * and ? wildcards
    types: list[str] = field(default_factory=lambda: ["all"])  # all|msg|notice|ctcp|invite|joinpart
    network_id: str = ""                 # empty = every network


DEFAULT_PREFIX_COLORS = {"~": "#e5534b", "&": "#e0823d", "@": "#5cb82e", "%": "#d4a72c", "+": "#2fa38f"}
OLD_PREFIX_COLORS = {"~": "#e0565b", "&": "#d9822b", "@": "#3fb37f", "%": "#d1b62f", "+": "#4f8cff"}


@dataclass
class Preferences:
    theme: str = "dark"
    accent_color: str = ""               # empty = the theme's own primary colour (xIRC green)
    language: str = "es"
    compact_mode: bool = False
    ui_scale: int = 100                  # percent, applied at start-up
    message_style: str = "modern"        # modern | classic
    show_avatars: bool = True
    collapse_joinpart: bool = True
    link_previews: str = "click"         # off | click | auto
    image_previews: bool = True
    fish_auto_keyx: bool = True            # answer FiSH DH1080 key exchanges started by others
    preview_auto_known_only: bool = True   # automatic previews only for people you know (privacy)
    upload_services: list[dict] = field(default_factory=list)   # see xirc.core.upload_services
    preview_max_kb: int = 4096
    send_typing: bool = True
    show_typing: bool = True
    emoji_completion: bool = True
    screen_reader_announce: bool = True
    kick_reasons: list[str] = field(default_factory=lambda: [
        "Comportamiento inapropiado", "Flood", "Spam o publicidad", "Fuera de tema", "Lenguaje ofensivo"])
    confirm_mass_actions: bool = True
    app_lock: bool = False
    app_lock_hash: str = ""
    app_lock_salt: str = ""
    check_updates: bool = True
    update_channel: str = "stable"       # stable | beta
    update_repo: str = "x-bnc/xirc"
    plugin_catalog_url: str = "https://raw.githubusercontent.com/x-bnc/xirc-plugins/main/index.json"
    update_public_key: str = ""          # extra Ed25519 release key (base64), besides core/update_keys.py
    crash_dialog: bool = True
    font_family: str = ""                # empty = system font (see chat_monospace)
    chat_monospace: bool = False         # with no font_family: system monospace font instead of the UI font
    font_size: int = 11
    ui_font_size: int = 10
    show_timestamps: bool = True
    timestamp_format: str = "%H:%M"
    nick_format: str = "<{nick}>"
    colored_nicks: bool = True
    show_mode_prefix: bool = True
    prefix_colors: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_PREFIX_COLORS))
    render_irc_colors: bool = True
    hide_joinpart: bool = False
    autoscroll: bool = True
    max_scrollback: int = 5000
    highlight_words: list[str] = field(default_factory=list)
    highlight_nick: bool = True
    notify_highlight: bool = True
    notify_private: bool = True
    notify_only_unfocused: bool = True
    sound_highlight: bool = False
    sound_private: bool = False
    tray_icon: bool = True
    minimize_to_tray: bool = False
    logging_enabled: bool = True
    log_directory: str = ""              # empty = default data dir
    load_scrollback_lines: int = 100     # lines of log shown when a buffer opens
    confirm_multiline_paste: bool = True
    open_query_on_message: bool = True
    focus_new_query: bool = False
    tab_completion_suffix: str = ": "
    quit_message: str = "xIRC"
    part_message: str = ""
    away_message: str = "Ausente"
    ctcp_version_reply: bool = True
    show_userlist: bool = True
    show_networks: bool = True
    show_topic: bool = True
    show_menubar: bool = True
    shortcuts: dict[str, str] = field(default_factory=dict)  # action id -> key sequence
    dcc_download_dir: str = ""          # empty = system Downloads folder
    dcc_port_min: int = 0                # 0/0 = any free port
    dcc_port_max: int = 0
    dcc_public_ip: str = ""              # empty = address of the IRC connection
    dcc_passive: bool = False            # reverse DCC (useful behind NAT)
    dcc_auto_accept: bool = False
    url_grabber: bool = True
    url_grabber_max: int = 500
    spell_check: bool = True
    spell_languages: list[str] = field(default_factory=lambda: ["es", "en"])
    plugins_autoload: bool = True
    flood_burst: int = 5
    flood_rate: float = 1.0              # lines per second after the burst


@dataclass
class WindowState:
    geometry: str = ""                   # base64 Qt geometry
    splitter: str = ""


@dataclass
class Config:
    version: int = CONFIG_VERSION
    preferences: Preferences = field(default_factory=Preferences)
    networks: list[NetworkConfig] = field(default_factory=list)
    identities: list[Identity] = field(default_factory=list)
    first_run_done: bool = False
    aliases: dict[str, str] = field(default_factory=lambda: {
        "j": "/join $*", "q": "/query $*", "wi": "/whois $1", "slap": "/me slaps $1 around a bit with a large trout"})
    ignores: list[IgnoreRule] = field(default_factory=list)
    window: WindowState = field(default_factory=WindowState)

    def network(self, network_id: str) -> NetworkConfig | None:
        return next((n for n in self.networks if n.id == network_id), None)


_NICK_RE = re.compile(r"^[A-Za-z\[\]\\`_^{|}][A-Za-z0-9\[\]\\`_^{|}-]*$")


def valid_nick(nick: str) -> bool:
    return bool(nick) and len(nick) <= 64 and bool(_NICK_RE.match(nick))


def default_networks() -> list[NetworkConfig]:
    def net(name: str, host: str, chans: list[str]) -> NetworkConfig:
        return NetworkConfig(name=name, servers=[ServerEntry(host, 6697, True)], autojoin=chans)
    return [
        net("Libera.Chat", "irc.libera.chat", []),
        net("OFTC", "irc.oftc.net", []),
        net("EFnet", "irc.efnet.org", []),
        net("IRCnet", "open.ircnet.net", []),
        net("Rizon", "irc.rizon.net", []),
        net("hackint", "irc.hackint.org", []),
        net("Hispano", "irc.irc-hispano.org", []),
        net("DALnet", "irc.dal.net", []),
        net("Undernet", "irc.undernet.org", []),
        net("QuakeNet", "irc.quakenet.org", []),
    ]


# --------------------------------------------------------------- (de)serialise
def _from_dict(cls: type, data: Any) -> Any:
    """Build dataclass *cls* from *data*, ignoring unknown keys and bad types."""
    if not dataclasses.is_dataclass(cls) or not isinstance(data, dict):
        return cls()
    hints = get_type_hints(cls)
    kwargs = {}
    for f in dataclasses.fields(cls):
        if f.name not in data:
            continue
        value = data[f.name]
        hint = hints[f.name]
        try:
            kwargs[f.name] = _coerce(hint, value)
        except (TypeError, ValueError) as exc:
            log.warning("Ignorando valor no válido para %s.%s: %s", cls.__name__, f.name, exc)
    return cls(**kwargs)


def _coerce(hint: Any, value: Any) -> Any:
    origin = getattr(hint, "__origin__", None)
    args = getattr(hint, "__args__", ())
    if dataclasses.is_dataclass(hint):
        return _from_dict(hint, value)
    if origin is list:
        if not isinstance(value, list):
            raise TypeError("se esperaba una lista")
        return [_coerce(args[0], v) for v in value]
    if origin is dict:
        if not isinstance(value, dict):
            raise TypeError("se esperaba un objeto")
        return {str(k): _coerce(args[1], v) for k, v in value.items()}
    if hint is bool:
        if not isinstance(value, bool):
            raise TypeError("se esperaba booleano")
        return value
    if hint is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("se esperaba entero")
        return value
    if hint is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("se esperaba número")
        return float(value)
    if hint is str:
        if not isinstance(value, str):
            raise TypeError("se esperaba texto")
        return value
    # Optional / union types (e.g. bool | None)
    if args and type(None) in args:
        if value is None:
            return None
        for a in args:
            if a is type(None):
                continue
            try:
                return _coerce(a, value)
            except (TypeError, ValueError):
                continue
        raise TypeError("tipo no válido")
    return value


def config_to_dict(cfg: Config) -> dict:
    return dataclasses.asdict(cfg)


def config_from_dict(data: dict) -> Config:
    cfg = _from_dict(Config, data)
    cfg.version = CONFIG_VERSION
    # drop invalid networks rather than crash
    good = []
    seen = set()
    for n in cfg.networks:
        if n.id in seen:
            n.id = uuid.uuid4().hex[:12]
        seen.add(n.id)
        good.append(n)
    cfg.networks = good
    p = cfg.preferences
    if p.theme not in BUILTIN_THEMES and not p.theme.startswith("custom:"):
        p.theme = "dark"
    if p.prefix_colors == OLD_PREFIX_COLORS:   # earlier 1.0.0 defaults -> colours that match the green themes
        p.prefix_colors = dict(DEFAULT_PREFIX_COLORS)
    if p.accent_color == "#4f8cff":      # old 1.0.0 default (blue) -> theme green
        p.accent_color = ""
    if p.message_style not in MESSAGE_STYLES:
        p.message_style = "classic"
    p.ui_scale = min(300, max(75, p.ui_scale))
    for n in cfg.networks:
        if n.kind not in NETWORK_KINDS:
            n.kind = "irc"
    return cfg


class ConfigStore:
    """Loads and atomically saves the configuration file with private permissions."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.path = self.directory / "config.json"

    def load(self) -> Config:
        if not self.path.exists():
            cfg = Config(networks=default_networks())
            return cfg
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            backup = self.path.with_suffix(".json.corrupt")
            log.error("Configuración ilegible (%s); se guarda copia en %s", exc, backup)
            try:
                os.replace(self.path, backup)
            except OSError:
                pass
            return Config(networks=default_networks())
        return config_from_dict(data)

    def save(self, cfg: Config) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        _private_dir(self.directory)
        write_json_atomic(self.path, config_to_dict(cfg))

    # import/export (secrets are never part of the file)
    @staticmethod
    def export_to(cfg: Config, path: Path) -> None:
        data = config_to_dict(cfg)
        data.pop("window", None)
        write_json_atomic(Path(path), data)

    @staticmethod
    def import_from(path: Path) -> Config:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("El archivo no contiene una configuración de xIRC")
        cfg = config_from_dict(data)
        for n in cfg.networks:  # imported files carry no secrets
            n.has_server_password = False
            n.has_auth_password = False
        return cfg


def _private_dir(path: Path) -> None:
    if os.name == "posix":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
