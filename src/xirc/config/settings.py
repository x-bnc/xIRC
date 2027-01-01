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

from ..i18n import N_
from ..i18n import _

log = logging.getLogger(__name__)

CONFIG_VERSION = 2        # 2: one monospaced font, 12 pt, for the whole chat
AUTH_METHODS = ("none", "sasl_plain", "sasl_external", "nickserv", "service", "undernet_loc")
IP_PREFERENCES = ("any", "ipv4", "ipv6")
BUILTIN_THEMES = ("dark", "light", "contrast", "solarized", "dracula", "nord", "gruvbox", "midnight", "paper", "amber")
NETWORK_KINDS = ("irc", "xbnc")
MESSAGE_STYLES = ("compact", "modern", "classic")
GROUPED_STYLES = ("compact", "modern")    # messages grouped by person
MOTD_DISPLAYS = ("folded", "full", "hidden")


@dataclass
class ServerEntry:
    host: str = ""
    port: int = 6697
    tls: bool = True

    def validate(self) -> None:
        if not self.host or any(c in self.host for c in " \r\n\0/"):
            raise ValueError(_("Nombre de servidor no válido"))
        if not 1 <= int(self.port) <= 65535:
            raise ValueError(_("Puerto fuera de rango (1-65535)"))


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
    bnc_network: str = ""            # xBNC network short name (one connection = one network, like mIRC)
    bnc_all_networks: bool = False   # opt-in: no network, all of them in one connection (soju.im/bouncer-networks)
    bnc_panel_url: str = ""          # web panel; empty: found on the server the first time (core.xbnc.find_panel)
    bnc_netid: str = ""              # internal: network id when this entry was created by bouncer-networks
    bnc_parent: str = ""             # internal: id of the xBNC account entry that owns this network
    identity_id: str = ""            # empty = use the nick/user/realname of this network
    servers: list[ServerEntry] = field(default_factory=list)
    nick: str = "xirc_user"
    alt_nicks: list[str] = field(default_factory=list)
    username: str = "xirc"
    realname: str = "xIRC user"
    auth_method: str = "none"
    auth_username: str = ""        # SASL account / NickServ account / X or Q account
    auth_service: str = ""         # "service" method: who to message, e.g. bot@services.example.org
    auth_command: str = ""         # "service" method: text sent, {account} and {password} are replaced
    loc_flags: str = "+x!"         # Undernet Login on Connect: +x hides the host, ! = only connect if X is online
    user_modes: str = ""           # modes set right after connecting, e.g. "+x" or "+iw"
    wait_for_login: bool = True    # hold automatic joins until the login (or hidden host) is confirmed
    login_wait_timeout: int = 15   # seconds to wait for that before joining anyway
    local_address: str = ""        # local IP address to connect from (machines with several addresses)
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
            raise ValueError(_("La red necesita un nombre"))
        if self.kind not in NETWORK_KINDS:
            raise ValueError(_("Tipo de conexión no válido"))
        if self.kind == "xbnc":
            if not self.bnc_user or any(c in self.bnc_user for c in " :/@\r\n\0"):
                raise ValueError(_("Usuario de xBNC no válido"))
            for v, label in ((self.bnc_device, _("dispositivo")), (self.bnc_network, _("red"))):
                if v and any(c in v for c in " :/@\r\n\0"):
                    raise ValueError(_('Nombre de {label} de xBNC no válido').format(label=label))
            if not self.bnc_network and not self.bnc_all_networks and not self.bnc_netid:
                raise ValueError(_("Escribe la red de xBNC a la que conecta esta entrada (por ejemplo ExampleNet). "
                                 "Cada conexión es una red"))
        if not self.servers:
            raise ValueError(_("La red necesita al menos un servidor"))
        for s in self.servers:
            s.validate()
        if not valid_nick(self.nick):
            raise ValueError(_('Nick no válido: {nick!r}').format(nick=self.nick))
        for n in self.alt_nicks:
            if not valid_nick(n):
                raise ValueError(_('Nick alternativo no válido: {n!r}').format(n=n))
        if not self.username or any(c in self.username for c in " @\r\n\0"):
            raise ValueError(_("Nombre de usuario (ident) no válido"))
        if self.auth_method not in AUTH_METHODS:
            raise ValueError(_("Método de autenticación desconocido"))
        if self.auth_method == "sasl_external" and not self.client_cert:
            raise ValueError(_("SASL EXTERNAL necesita un certificado de cliente"))
        if self.auth_method == "service":
            if not self.auth_service or any(c in self.auth_service for c in " ,\r\n\0"):
                raise ValueError(_("Escribe a quién se envía el inicio de sesión (p. ej. bot@services.example.org)"))
            if "{password}" not in self.auth_command:
                raise ValueError(_("El comando de inicio de sesión debe incluir {password}"))
        if self.auth_method in ("service", "undernet_loc") and not self.auth_username:
            raise ValueError(_("Escribe la cuenta (usuario) para iniciar sesión"))
        if self.auth_method == "undernet_loc" and not re.fullmatch(r"([+-][x!]+)*", self.loc_flags):
            raise ValueError(_("Modos de Login on Connect no válidos (usa por ejemplo +x!, +x o -x!)"))
        if self.user_modes and not re.fullmatch(r"([+-][A-Za-z]+)+", self.user_modes):
            raise ValueError(_("Modos de usuario no válidos (usa por ejemplo +x o +iw)"))
        if not 0 <= int(self.login_wait_timeout) <= 120:
            raise ValueError(_("La espera del inicio de sesión debe estar entre 0 y 120 segundos"))
        if self.local_address:
            import ipaddress
            try:
                ipaddress.ip_address(self.local_address)
            except ValueError:
                raise ValueError(_("La dirección local debe ser una IP (por ejemplo 192.168.1.20)")) from None
        if self.ip_preference not in IP_PREFERENCES:
            raise ValueError(_("Preferencia IP no válida"))
        if self.proxy_type not in ("none", "socks5", "http"):
            raise ValueError(_("Tipo de proxy no válido"))
        if self.proxy_type != "none":
            if not self.proxy_host or any(c in self.proxy_host for c in " \r\n\0/"):
                raise ValueError(_("Servidor proxy no válido"))
            if not 1 <= int(self.proxy_port) <= 65535:
                raise ValueError(_("Puerto del proxy fuera de rango"))
        for line in self.autojoin + self.perform + self.monitor + [self.auth_command, self.auth_service]:
            if any(c in line for c in "\r\n\0"):
                raise ValueError(_("Saltos de línea no permitidos"))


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
    accent_color: str = ""               # empty = the theme's own primary color (xIRC green)
    language: str = "es"
    compact_mode: bool = False
    ui_scale: int = 100                  # percent, applied at start-up
    message_style: str = "compact"       # compact | modern (with profile pictures) | classic
    show_avatars: bool = False             # profile pictures next to messages, on networks that share them
    avatar_url: str = ""                   # your own picture (https), published on those networks
    folded_networks: list[str] = field(default_factory=list)   # networks folded in the network list (ids)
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
        "Comportamiento inapropiado", "Flood", "Spam o publicidad", _("Fuera de tema"), "Lenguaje ofensivo"])
    confirm_mass_actions: bool = True
    app_lock: bool = False
    app_lock_hash: str = ""
    app_lock_salt: str = ""
    check_updates: bool = True
    update_channel: str = "stable"       # stable | beta
    update_repo: str = "x-bnc/xIRC"
    plugin_catalog_url: str = "https://raw.githubusercontent.com/x-bnc/xirc-plugins/main/index.json"
    plugin_auto_update: bool = True       # update catalog plugins at start when they ask for no new permission
    update_public_key: str = ""          # extra Ed25519 release key (base64), besides core/update_keys.py
    crash_dialog: bool = True
    font_family: str = ""                # empty = system font (see chat_monospace)
    chat_monospace: bool = True          # with no font_family: the system's monospaced font (the one of MOTDs)
    font_size: int = 12
    ui_font_size: int = 11
    show_timestamps: bool = True
    timestamp_format: str = "%H:%M"
    nick_format: str = "<{nick}>"
    header_format: str = "[ {nick} ] - {time}"   # the line above each group of messages (compact and modern)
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
    tray_icon_style: str = "color"         # color | light (white, for dark bars) | dark (black, for light bars)
    minimize_to_tray: bool = False
    logging_enabled: bool = True
    log_directory: str = ""              # empty = default data dir
    load_scrollback_lines: int = 100     # lines of log shown when a buffer opens
    confirm_multiline_paste: bool = True
    open_query_on_message: bool = True
    focus_new_query: bool = False
    tab_completion_suffix: str = ": "
    quit_message: str = ""          # empty: "xIRC <version> - https://irc.xbnc.org" (default_quit_message)
    part_message: str = ""
    away_message: str = "Ausente"
    ctcp_version_reply: bool = True
    ctcp_version_system: bool = True       # the VERSION reply says the system: "xIRC 1.0.0 · Ubuntu 24.04 (Linux 6.8, x86_64)"
    motd_display: str = "folded"           # server introduction and MOTD: folded (one line, click to open), full, hidden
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
    seen_version: str = ""           # the version whose "What's new" was shown (shown again after an update)
    aliases: dict[str, str] = field(default_factory=lambda: {
        "j": "/join $*", "q": "/query $*", "wi": "/whois $1", "slap": "/me slaps $1 around a bit with a large trout"})
    ignores: list[IgnoreRule] = field(default_factory=list)
    window: WindowState = field(default_factory=WindowState)

    def network(self, network_id: str) -> NetworkConfig | None:
        return next((n for n in self.networks if n.id == network_id), None)


_NICK_RE = re.compile(r"^[A-Za-z\[\]\\`_^{|}][A-Za-z0-9\[\]\\`_^{|}-]*$")


def valid_nick(nick: str) -> bool:
    return bool(nick) and len(nick) <= 64 and bool(_NICK_RE.match(nick))


@dataclass(frozen=True)
class NetworkPreset:
    """A known network with checked connection details (see docs/NETWORKS.md for the sources)."""
    name: str
    host: str
    port: int
    tls: bool
    auth: str = "none"              # suggested login method
    service: str = ""               # for auth == "service"
    command: str = ""
    user_modes: str = ""
    nickserv: bool | None = False   # has NickServ (nick registration from the wizard); None = not known
    note: str = ""
    more_hosts: tuple[str, ...] = ()  # other servers of the network, same port and TLS
    encoding: str = ""              # text encoding for lines that are not UTF-8 (fallback_encoding)


# Ports and TLS of the first group were checked against each network's own pages (December 2026); the rest come
# from HexChat's list. Networks whose servers do not offer TLS with a valid certificate stay on plain 6667: xIRC
# never turns certificate checks off. Shown in alphabetical order.
_PRESETS: tuple[NetworkPreset, ...] = (
    NetworkPreset("Libera.Chat", "irc.libera.chat", 6697, True, "sasl_plain", nickserv=True),
    NetworkPreset("OFTC", "irc.oftc.net", 6697, True, "nickserv", nickserv=True),
    NetworkPreset("Undernet", "irc.undernet.org", 6667, False, "undernet_loc", user_modes="+x",
                  note=N_("Undernet no ofrece TLS. Login on Connect inicia sesión con X al conectar y oculta tu IP.")),
    NetworkPreset("QuakeNet", "irc.quakenet.org", 6667, False, "service", "Q@CServe.quakenet.org",
                  "AUTH {account} {password}", "+x", note=N_("QuakeNet no ofrece TLS. El inicio de sesión es con Q.")),
    NetworkPreset("DALnet", "irc.dal.net", 6697, True, "nickserv", nickserv=True),
    NetworkPreset("Rizon", "irc.rizon.net", 6697, True, "nickserv", nickserv=True),
    NetworkPreset("EFnet", "irc.efnet.org", 6667, False,
                  note=N_("Los servidores TLS de EFnet usan certificados autofirmados; puedes usar 6697 con TLS "
                          "y confirmar la huella del certificado.")),
    NetworkPreset("IRCnet", "irc.ircnet.com", 6667, False, note=N_("IRCnet no tiene servicios de cuentas.")),
    NetworkPreset("EsperNet", "irc.esper.net", 6697, True, "nickserv", nickserv=True),
    NetworkPreset("Snoonet", "irc.snoonet.org", 6697, True, "nickserv", nickserv=True),
    NetworkPreset("hackint", "irc.hackint.org", 6697, True, "sasl_plain", nickserv=True),
    NetworkPreset("GameSurge", "irc.gamesurge.net", 6667, False, "service", "AuthServ@Services.GameSurge.net",
                  "AUTH {account} {password}", "+x", note=N_("GameSurge usa AuthServ en lugar de NickServ.")),
    NetworkPreset("tilde.chat", "irc.tilde.chat", 6697, True, "sasl_plain", nickserv=True),
    NetworkPreset("IRC-Hispano", "irc.irc-hispano.org", 6667, False, "nickserv", nickserv=True),

    # the rest of the networks HexChat lists (src/common/servlist.c): TLS on 6697 where HexChat turns it on
    NetworkPreset("2600net", "irc.2600.net", 6667, False, nickserv=None),
    NetworkPreset("AfterNET", "irc.afternet.org", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("Aitvaras", "irc.data.lt", 6668, True, nickserv=None, more_hosts=("irc.omicron.lt", "irc.vub.lt")),
    NetworkPreset("Anthrochat", "irc.anthrochat.net", 6697, True, nickserv=None),
    NetworkPreset("ARCNet", "arcnet-irc.org", 6667, False, nickserv=None),
    NetworkPreset("AustNet", "irc.austnet.org", 6667, False, nickserv=None),
    NetworkPreset("AzzurraNet", "irc.azzurra.org", 6667, False, nickserv=None),
    NetworkPreset("Canternet", "irc.canternet.org", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("Chat4all", "irc.chat4all.org", 6697, True, nickserv=None),
    NetworkPreset("ChatJunkies", "irc.chatjunkies.org", 6667, False, nickserv=None),
    NetworkPreset("chatpat", "irc.unibg.net", 6667, False, "nickserv", nickserv=True, more_hosts=("irc.chatpat.bg",),
                  encoding="cp1251"),
    NetworkPreset("ChatSpike", "irc.chatspike.net", 6667, False, "sasl_plain", nickserv=None),
    NetworkPreset("DaIRC", "irc.dairc.net", 6667, False, nickserv=None),
    NetworkPreset("DarkMyst", "irc.darkmyst.org", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("darkscience", "irc.darkscience.net", 6697, True, "sasl_plain", nickserv=None,
                  more_hosts=("irc.drk.sc", "irc.darkscience.ws")),
    NetworkPreset("Dark-Tou-Net", "irc.d-t-net.de", 6667, False, nickserv=None),
    NetworkPreset("DigitalIRC", "irc.digitalirc.org", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("DosersNET", "irc.dosers.net", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("EnterTheGame", "irc.enterthegame.com", 6667, False, nickserv=None),
    NetworkPreset("EntropyNet", "irc.entropynet.net", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("EUIrc", "irc.euirc.net", 6667, False, nickserv=None),
    NetworkPreset("EuropNet", "irc.europnet.org", 6667, False, nickserv=None),
    NetworkPreset("FDFNet", "irc.fdfnet.net", 6667, False, nickserv=None),
    NetworkPreset("GeekShed", "irc.geekshed.net", 6697, True, nickserv=None),
    NetworkPreset("German-Elite", "irc.german-elite.net", 6667, False, nickserv=None, encoding="cp1252"),
    NetworkPreset("GIMPNet", "irc.gimp.org", 6667, False, nickserv=None, more_hosts=("irc.gnome.org",)),
    NetworkPreset("GlobalGamers", "irc.globalgamers.net", 6660, True, nickserv=None),
    NetworkPreset("Hashmark", "irc.hashmark.net", 6667, False, nickserv=None),
    NetworkPreset("ICQ-Chat", "irc.icq-chat.com", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("Interlinked", "irc.interlinked.me", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("Irc-Nerds", "irc.irc-nerds.net", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("IRC4Fun", "irc.irc4fun.net", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("IRCtoo", "irc.irctoo.net", 6667, False, nickserv=None),
    NetworkPreset("Keyboard-Failure", "irc.kbfail.net", 6667, False, nickserv=None),
    NetworkPreset("LibertaCasa", "irc.liberta.casa", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("LibraIRC", "irc.librairc.net", 6667, False, nickserv=None),
    NetworkPreset("LinkNet", "irc.link-net.org", 7000, True, nickserv=None),
    NetworkPreset("MindForge", "irc.mindforge.org", 6667, False, "sasl_plain", nickserv=None),
    NetworkPreset("MIXXnet", "irc.mixxnet.net", 6667, False, nickserv=None),
    NetworkPreset("Oceanius", "irc.oceanius.com", 6667, False, "sasl_plain", nickserv=None),
    NetworkPreset("OtherNet", "irc.othernet.org", 6667, False, nickserv=None),
    NetworkPreset("OzOrg", "irc.oz.org", 6667, False, nickserv=None),
    NetworkPreset("PIK", "irc.krstarica.com", 6667, False, nickserv=None),
    NetworkPreset("pirc.pl", "irc.pirc.pl", 6697, True, nickserv=None),
    NetworkPreset("PTNet", "irc.ptnet.org", 6667, False, nickserv=None,
                  more_hosts=("uevora.ptnet.org", "claranet.ptnet.org", "sonaquela.ptnet.org", "uc.ptnet.org",
                              "ipg.ptnet.org")),
    NetworkPreset("RusNet", "irc.tomsk.net", 6667, False, nickserv=None, more_hosts=("irc.run.net", "irc.ru",
                  "irc.lucky.net"), encoding="koi8-r"),
    NetworkPreset("Serenity-IRC", "irc.serenity-irc.net", 6667, False, nickserv=None),
    NetworkPreset("SimosNap", "irc.simosnap.com", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("SlashNET", "irc.slashnet.org", 6667, False, nickserv=None),
    NetworkPreset("Sohbet.Net", "irc.sohbet.net", 6667, False, nickserv=None, encoding="cp1254"),
    NetworkPreset("SorceryNet", "irc.sorcery.net", 6667, False, "sasl_plain", nickserv=None),
    NetworkPreset("SpotChat", "irc.spotchat.org", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("Station51", "irc.station51.net", 6667, False, nickserv=None),
    NetworkPreset("StormBit", "irc.stormbit.net", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("SwiftIRC", "irc.swiftirc.net", 6667, False, nickserv=None),
    NetworkPreset("synIRC", "irc.synirc.net", 6667, False, nickserv=None),
    NetworkPreset("TechNet", "irc.technet.chat", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("Techtronix", "irc.techtronix.net", 6697, True, "sasl_plain", nickserv=None),
    NetworkPreset("TripSit", "irc.tripsit.me", 6697, True, "sasl_plain", nickserv=None,
                  more_hosts=("newirc.tripsit.me", "coconut.tripsit.me", "innsbruck.tripsit.me")),
    NetworkPreset("TURLINet", "irc.servx.org", 6697, True, nickserv=None, more_hosts=("i.valware.uk",)),
    NetworkPreset("Xertion", "irc.xertion.org", 6697, True, "sasl_plain", nickserv=None),
)
NETWORK_PRESETS: tuple[NetworkPreset, ...] = tuple(sorted(_PRESETS, key=lambda p: p.name.casefold()))


def preset(name: str) -> NetworkPreset | None:
    return next((p for p in NETWORK_PRESETS if p.name.lower() == name.lower()), None)


def network_from_preset(p: NetworkPreset, **overrides: Any) -> NetworkConfig:
    n = NetworkConfig(name=p.name, servers=[ServerEntry(h, p.port, p.tls) for h in (p.host, *p.more_hosts)],
                      user_modes=p.user_modes, auth_service=p.service, auth_command=p.command)
    if p.encoding:
        n.fallback_encoding = p.encoding
    for k, v in overrides.items():
        setattr(n, k, v)
    return n


def default_networks() -> list[NetworkConfig]:
    return [network_from_preset(p) for p in NETWORK_PRESETS]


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
            raise TypeError(_("se esperaba una lista"))
        return [_coerce(args[0], v) for v in value]
    if origin is dict:
        if not isinstance(value, dict):
            raise TypeError(_("se esperaba un objeto"))
        return {str(k): _coerce(args[1], v) for k, v in value.items()}
    if hint is bool:
        if not isinstance(value, bool):
            raise TypeError(_("se esperaba booleano"))
        return value
    if hint is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(_("se esperaba entero"))
        return value
    if hint is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(_("se esperaba número"))
        return float(value)
    if hint is str:
        if not isinstance(value, str):
            raise TypeError(_("se esperaba texto"))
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
        raise TypeError(_("tipo no válido"))
    return value


def config_to_dict(cfg: Config) -> dict:
    return dataclasses.asdict(cfg)


def default_quit_message() -> str:
    """What xIRC says when it leaves a network unless you write your own message."""
    from .. import VERSION_LABEL, WEBSITE
    return f"xIRC {VERSION_LABEL} - {WEBSITE}"


def config_from_dict(data: dict) -> Config:
    old_version = data.get("version", 1) if isinstance(data, dict) else CONFIG_VERSION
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
    if isinstance(old_version, int) and old_version < 2 and not p.font_family and p.font_size == 11:
        # the earlier pre-release defaults (the interface font at 11 pt) -> the unified chat font
        p.chat_monospace, p.font_size = True, 12
    if isinstance(old_version, int) and old_version < 2 and p.ui_font_size == 10:
        p.ui_font_size = 11
    if p.theme not in BUILTIN_THEMES and not p.theme.startswith("custom:"):
        p.theme = "dark"
    if p.prefix_colors == OLD_PREFIX_COLORS:   # earlier 1.0.0 defaults -> colors that match the green themes
        p.prefix_colors = dict(DEFAULT_PREFIX_COLORS)
    if p.quit_message.strip() == "xIRC":   # the 1.0.0 default -> the automatic one, with the version and the site
        p.quit_message = ""
    if p.accent_color == "#4f8cff":      # old 1.0.0 default (blue) -> theme green
        p.accent_color = ""
    if not isinstance(p.header_format, str) or "{nick}" not in p.header_format:
        p.header_format = "[ {nick} ] - {time}"
    if p.message_style not in MESSAGE_STYLES:
        p.message_style = "compact"
    if p.tray_icon_style not in ("color", "light", "dark"):
        p.tray_icon_style = "color"
    if p.motd_display not in MOTD_DISPLAYS:
        p.motd_display = "folded"
    if not isinstance(p.folded_networks, list):
        p.folded_networks = []
    p.folded_networks = [n for n in p.folded_networks if isinstance(n, str)]
    p.ui_scale = min(300, max(75, p.ui_scale))
    for n in cfg.networks:
        if n.kind not in NETWORK_KINDS:
            n.kind = "irc"
        if n.auth_method not in AUTH_METHODS:
            n.auth_method = "none"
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
            raise ValueError(_("El archivo no contiene una configuración de xIRC"))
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
