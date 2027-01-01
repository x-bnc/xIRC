"""RPL_ISUPPORT (005) handling, case mapping and mode parsing."""
from __future__ import annotations

from dataclasses import dataclass, field

_RFC1459_UPPER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ[]\\^", "abcdefghijklmnopqrstuvwxyz{}|~")
_STRICT_UPPER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ[]\\", "abcdefghijklmnopqrstuvwxyz{}|")
_ASCII_UPPER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def casefold(name: str, mapping: str = "rfc1459") -> str:
    if mapping == "ascii":
        return name.translate(_ASCII_UPPER)
    if mapping == "strict-rfc1459":
        return name.translate(_STRICT_UPPER)
    if mapping in ("rfc7613", "utf8"):  # not widely deployed; best effort
        return name.casefold()
    return name.translate(_RFC1459_UPPER)


def _unescape_value(v: str) -> str:
    out, i = [], 0
    while i < len(v):
        if v[i] == "\\" and i + 4 <= len(v) and v[i + 1] == "x":
            try:
                out.append(chr(int(v[i + 2:i + 4], 16)))
                i += 4
                continue
            except ValueError:
                pass
        out.append(v[i])
        i += 1
    return "".join(out)


@dataclass
class ISupport:
    tokens: dict[str, str] = field(default_factory=dict)
    # Derived values with RFC defaults
    prefix_modes: str = "ov"
    prefix_symbols: str = "@+"
    chantypes: str = "#&"
    chanmodes: tuple[str, str, str, str] = ("b", "k", "l", "imnpst")
    casemapping: str = "rfc1459"
    network: str | None = None
    modes_per_line: int = 3
    nicklen: int = 30
    targmax: dict[str, int] = field(default_factory=dict)
    statusmsg: str = ""
    monitor: int | None = None

    def update(self, params: list[str]) -> None:
        """Apply the tokens of a 005 line (params excluding nick and trailing text)."""
        for tok in params:
            if not tok:
                continue
            if tok.startswith("-"):
                self.tokens.pop(tok[1:].upper(), None)
                self._reset(tok[1:].upper())
                continue
            key, _, value = tok.partition("=")
            key = key.upper()
            value = _unescape_value(value)
            self.tokens[key] = value
            self._apply(key, value)

    def _reset(self, key: str) -> None:
        defaults = ISupport()
        mapping = {
            "PREFIX": ("prefix_modes", "prefix_symbols"),
            "CHANTYPES": ("chantypes",),
            "CHANMODES": ("chanmodes",),
            "CASEMAPPING": ("casemapping",),
            "NETWORK": ("network",),
            "MODES": ("modes_per_line",),
            "MONITOR": ("monitor",),
            "STATUSMSG": ("statusmsg",),
            "NICKLEN": ("nicklen",),
            "TARGMAX": ("targmax",),
        }
        for attr in mapping.get(key, ()):
            setattr(self, attr, getattr(defaults, attr))

    def _apply(self, key: str, value: str) -> None:
        if key == "PREFIX":
            if value.startswith("(") and ")" in value:
                modes, symbols = value[1:].split(")", 1)
                if len(modes) == len(symbols):
                    self.prefix_modes, self.prefix_symbols = modes, symbols
            elif value == "":
                self.prefix_modes, self.prefix_symbols = "", ""
        elif key == "CHANTYPES":
            self.chantypes = value
        elif key == "CHANMODES":
            parts = value.split(",")
            while len(parts) < 4:
                parts.append("")
            self.chanmodes = (parts[0], parts[1], parts[2], parts[3])
        elif key == "CASEMAPPING":
            self.casemapping = value.lower() or "rfc1459"
        elif key == "NETWORK":
            self.network = value or None
        elif key == "MODES":
            try:
                self.modes_per_line = int(value) if value else 12
            except ValueError:
                pass
        elif key == "NICKLEN":
            try:
                self.nicklen = int(value)
            except ValueError:
                pass
        elif key == "TARGMAX":
            for item in value.split(","):
                cmd, _, n = item.partition(":")
                if cmd:
                    try:
                        self.targmax[cmd.upper()] = int(n) if n else 0
                    except ValueError:
                        pass
        elif key == "STATUSMSG":
            self.statusmsg = value
        elif key == "MONITOR":
            try:
                self.monitor = int(value) if value else 0
            except ValueError:
                self.monitor = 0

    # ---------------------------------------------------------------- helpers
    def fold(self, name: str) -> str:
        return casefold(name, self.casemapping)

    def is_channel(self, target: str) -> bool:
        t = target.lstrip(self.statusmsg) if self.statusmsg else target
        # an empty CHANTYPES means the network has no channels (Modern IRC); not advertised = "#&" (the default)
        return bool(t) and bool(self.chantypes) and t[0] in self.chantypes

    def symbol_for_mode(self, mode: str) -> str | None:
        i = self.prefix_modes.find(mode)
        return self.prefix_symbols[i] if i >= 0 else None

    def mode_for_symbol(self, symbol: str) -> str | None:
        i = self.prefix_symbols.find(symbol)
        return self.prefix_modes[i] if i >= 0 else None

    def rank(self, symbol: str) -> int:
        """Lower is more privileged; unknown symbols rank last."""
        i = self.prefix_symbols.find(symbol)
        return i if i >= 0 else len(self.prefix_symbols)

    def split_prefixes(self, name: str) -> tuple[str, str]:
        """Split '@+nick' -> ('@+', 'nick')."""
        i = 0
        while i < len(name) and name[i] in self.prefix_symbols:
            i += 1
        return name[:i], name[i:]

    def targmax_for(self, command: str) -> int:
        """Maximum targets per command; 0 means unlimited, default 1."""
        cmd = command.upper()
        if cmd in self.targmax:
            return self.targmax[cmd]
        if "TARGMAX" not in self.tokens and cmd in ("JOIN", "PART"):
            return 0          # without TARGMAX, JOIN and PART take several channels (Modern IRC)
        return 1


def parse_modes(modestring: str, args: list[str], isupport: ISupport) -> list[tuple[bool, str, str | None]]:
    """Parse a channel mode change into (adding, mode, argument) tuples."""
    a_modes, b_modes, c_modes, _d = isupport.chanmodes
    result: list[tuple[bool, str, str | None]] = []
    adding = True
    args = list(args)
    for ch in modestring:
        if ch == "+":
            adding = True
            continue
        if ch == "-":
            adding = False
            continue
        param = None
        if ch in isupport.prefix_modes or ch in a_modes or ch in b_modes:
            param = args.pop(0) if args else None
        elif ch in c_modes and adding:
            param = args.pop(0) if args else None
        result.append((adding, ch, param))
    return result
