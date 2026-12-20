"""In-memory model of a network: users, channels and their membership."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from ..protocol.isupport import ISupport
from .events import UserEntry


@dataclass
class User:
    nick: str
    user: str | None = None
    host: str | None = None
    account: str | None = None
    away: bool = False
    realname: str | None = None


@dataclass
class Channel:
    name: str
    topic: str = ""
    topic_setter: str = ""
    topic_time: datetime | None = None
    modes: dict[str, str | None] = field(default_factory=dict)
    members: dict[str, str] = field(default_factory=dict)   # folded nick -> prefix symbols
    joined: bool = True
    names_in_progress: bool = False
    key: str | None = None

    def mode_string(self) -> str:
        flags = "".join(sorted(self.modes))
        params = [v for k, v in sorted(self.modes.items()) if v]
        return ("+" + flags + (" " + " ".join(params) if params else "")) if flags else ""


class NetworkState:
    def __init__(self) -> None:
        self.isupport = ISupport()
        self.users: dict[str, User] = {}
        self.channels: dict[str, Channel] = {}
        self.nick: str = ""
        self.user_modes: set[str] = set()
        self.away = False
        self.account: str | None = None

    def fold(self, name: str) -> str:
        return self.isupport.fold(name)

    def is_me(self, nick: str | None) -> bool:
        return bool(nick) and self.fold(nick) == self.fold(self.nick)

    # ------------------------------------------------------------- users
    def get_user(self, nick: str, create: bool = True) -> User | None:
        key = self.fold(nick)
        u = self.users.get(key)
        if u is None and create:
            u = User(nick)
            self.users[key] = u
        return u

    def update_user(self, nick: str, user: str | None = None, host: str | None = None) -> User:
        u = self.get_user(nick)
        assert u is not None
        if user:
            u.user = user
        if host:
            u.host = host
        return u

    def rename_user(self, old: str, new: str) -> list[str]:
        """Rename a user; returns folded names of the channels they were in."""
        ok, nk = self.fold(old), self.fold(new)
        u = self.users.pop(ok, None) or User(new)
        u.nick = new
        self.users[nk] = u
        chans = []
        for ckey, ch in self.channels.items():
            if ok in ch.members:
                ch.members[nk] = ch.members.pop(ok)
                chans.append(ckey)
        if self.is_me(old):
            self.nick = new
        return chans

    def remove_user_everywhere(self, nick: str) -> list[str]:
        key = self.fold(nick)
        chans = []
        for ckey, ch in self.channels.items():
            if key in ch.members:
                del ch.members[key]
                chans.append(ckey)
        self.users.pop(key, None)
        return chans

    def gc_user(self, nick: str) -> None:
        """Forget a user that no longer shares any channel with us."""
        key = self.fold(nick)
        if self.is_me(nick):
            return
        if not any(key in ch.members for ch in self.channels.values()):
            self.users.pop(key, None)

    def common_channels(self, nick: str) -> list[str]:
        key = self.fold(nick)
        return [ck for ck, ch in self.channels.items() if key in ch.members]

    # ---------------------------------------------------------- channels
    def channel(self, name: str) -> Channel | None:
        return self.channels.get(self.fold(name))

    def add_channel(self, name: str) -> Channel:
        key = self.fold(name)
        ch = self.channels.get(key)
        if ch is None:
            ch = Channel(name)
            self.channels[key] = ch
        ch.joined = True
        return ch

    def remove_channel(self, name: str) -> None:
        ch = self.channels.pop(self.fold(name), None)
        if ch:
            for member in list(ch.members):
                u = self.users.get(member)
                if u:
                    self.gc_user(u.nick)

    def add_member(self, channel: Channel, nick: str, prefixes: str = "") -> None:
        self.get_user(nick)
        channel.members[self.fold(nick)] = self._sort_prefixes(prefixes)

    def set_prefix(self, channel: Channel, nick: str, symbol: str, on: bool) -> None:
        key = self.fold(nick)
        cur = channel.members.get(key)
        if cur is None:
            return
        if on and symbol not in cur:
            cur += symbol
        elif not on:
            cur = cur.replace(symbol, "")
        channel.members[key] = self._sort_prefixes(cur)

    def _sort_prefixes(self, prefixes: str) -> str:
        return "".join(sorted(set(prefixes), key=self.isupport.rank))

    def user_entries(self, channel: Channel) -> tuple[UserEntry, ...]:
        out = []
        for key, prefixes in channel.members.items():
            u = self.users.get(key)
            if u is None:
                continue
            out.append(UserEntry(u.nick, prefixes, u.away, u.account, u.user, u.host, u.realname))
        rank = self.isupport.rank
        out.sort(key=lambda e: (rank(e.prefixes[0]) if e.prefixes else 99, self.fold(e.nick)))
        return tuple(out)

    def prefix_of(self, channel_name: str, nick: str) -> str:
        ch = self.channel(channel_name)
        if not ch:
            return ""
        p = ch.members.get(self.fold(nick), "")
        return p[:1]

    def reset(self) -> None:
        """Forget everything that is only valid while connected."""
        self.users.clear()
        self.channels.clear()
        self.user_modes.clear()
        self.away = False
        self.account = None
        self.isupport = ISupport()
