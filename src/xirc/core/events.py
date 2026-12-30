"""Events emitted by the IRC core towards the UI (or any other consumer).

Events are immutable snapshots: the consumer never touches core state directly,
which keeps the network thread and the GUI thread decoupled.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class ConnState(str, Enum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    REGISTERING = "registering"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"


class BufferKind(str, Enum):
    SERVER = "server"
    CHANNEL = "channel"
    QUERY = "query"
    DCC_CHAT = "dcc"


@dataclass(frozen=True)
class Event:
    network_id: str


@dataclass(frozen=True)
class ConnectionStateChanged(Event):
    state: ConnState
    detail: str = ""
    server: str = ""
    secure: bool = False
    fingerprint: str = ""    # SHA-256 of the server's certificate (shown in the TLS label)


@dataclass(frozen=True)
class NetworkInfoChanged(Event):
    network_name: str | None
    nick: str
    lag_ms: int | None = None
    user_modes: str = ""
    away: bool = False


@dataclass(frozen=True)
class BufferOpened(Event):
    buffer: str              # display name ("" = server buffer)
    key: str                 # casefolded name
    kind: BufferKind
    focus: bool = False
    # time of the message that opened it: that message and the later ones are already in the history and
    # arrive live, so the window loads only the history before it (no line is shown twice)
    since: datetime | None = None


@dataclass(frozen=True)
class BufferClosed(Event):
    key: str


@dataclass(frozen=True)
class BufferRenamed(Event):
    old_key: str
    new_key: str
    new_name: str


@dataclass(frozen=True)
class ChatLine(Event):
    """A line to display in a buffer."""
    key: str                 # buffer key ("" = server buffer)
    kind: str                # privmsg, action, notice, join, part, quit, kick, nick, mode,
                             # topic, info, error, motd, ctcp, invite, whois, own, ...
    text: str
    time: datetime
    nick: str = ""
    prefix: str = ""         # channel status symbol of the sender (e.g. "@")
    self_msg: bool = False
    highlight: bool = False
    history: bool = False    # replayed from server history (chathistory)
    msgid: str = ""
    notify: bool = False     # consumer should notify (PM / highlight, not muted)
    reply_to: str = ""       # +draft/reply: msgid this message answers
    block: str = ""          # server introduction it belongs to (folded into one line)
    encrypted: bool = False  # FiSH: the text was encrypted on the wire


@dataclass(frozen=True)
class UserEntry:
    nick: str
    prefixes: str = ""
    away: bool = False
    account: str | None = None
    user: str | None = None
    host: str | None = None
    realname: str | None = None


@dataclass(frozen=True)
class UserListChanged(Event):
    key: str
    users: tuple[UserEntry, ...]


@dataclass(frozen=True)
class TopicChanged(Event):
    key: str
    topic: str
    setter: str = ""
    set_at: datetime | None = None


@dataclass(frozen=True)
class ChannelModesChanged(Event):
    key: str
    modes: str


@dataclass(frozen=True)
class ChannelListEntry:
    channel: str
    users: int
    topic: str


@dataclass(frozen=True)
class ChannelListBatch(Event):
    entries: tuple[ChannelListEntry, ...]
    finished: bool = False


@dataclass(frozen=True)
class WhoisResult(Event):
    nick: str
    lines: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class MonitorStatus(Event):
    nick: str
    online: bool


@dataclass(frozen=True)
class CapabilitiesChanged(Event):
    enabled: tuple[str, ...]


@dataclass(frozen=True)
class InviteReceived(Event):
    channel: str
    by: str


@dataclass(frozen=True)
class CoreError(Event):
    """Something the user should be told about (shown in the active buffer)."""
    message: str


@dataclass(frozen=True)
class UiAction(Event):
    """Client-side actions requested by a command (/clear, /close, /query, ...)."""
    action: str
    key: str = ""
    arg: str = ""


@dataclass(frozen=True)
class BouncerNetwork(Event):
    """soju.im/bouncer-networks: a network of the bouncer account was listed/changed (attrs None = deleted)."""
    netid: str
    attrs: dict | None


@dataclass(frozen=True)
class ReadMarker(Event):
    """draft/read-marker: everything in *key* up to *timestamp* has been read (on any device)."""
    key: str
    timestamp: datetime | None


@dataclass(frozen=True)
class CertificateUntrusted(Event):
    host: str
    port: int
    fingerprint: str
    reason: str
    details: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Typing(Event):
    key: str
    nick: str
    state: str          # active | paused | done


@dataclass(frozen=True)
class Reaction(Event):
    key: str
    nick: str
    reaction: str
    msgid: str


@dataclass(frozen=True)
class ListModeEntry(Event):
    """An entry of a channel list mode (+b bans, +e exceptions, +I invite exceptions, +q quiets)."""
    channel: str
    mode: str
    mask: str
    setter: str = ""
    set_at: datetime | None = None


@dataclass(frozen=True)
class ListModeEnd(Event):
    channel: str
    mode: str


@dataclass(frozen=True)
class AvatarSupport(Event):
    """Whether the network shares profile pictures (IRCv3 draft/metadata-2)."""
    supported: bool


@dataclass(frozen=True)
class AvatarChanged(Event):
    """A user's profile picture (an https URL; empty: none)."""
    nick: str
    url: str
