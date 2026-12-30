"""Ignore rules and highlight detection."""
from __future__ import annotations

import re

from ..config.settings import IgnoreRule
from ..protocol.isupport import casefold
from ..i18n import _

IGNORE_TYPES = ("all", "msg", "notice", "ctcp", "invite", "joinpart")


def _mask_matches(mask: str, hostmask: str) -> bool:
    mask = casefold(mask, "ascii")
    hostmask = casefold(hostmask, "ascii")
    if "!" not in mask and "@" not in mask:
        mask = mask + "!*@*"
    elif "!" not in mask:
        mask = "*!" + mask
    elif "@" not in mask:
        mask = mask + "@*"
    pattern = "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in mask)
    return re.fullmatch(pattern, hostmask, re.DOTALL) is not None


class IgnoreList:
    def __init__(self, rules: list[IgnoreRule] | None = None):
        self.rules: list[IgnoreRule] = rules if rules is not None else []

    def is_ignored(self, network_id: str, hostmask: str, kind: str) -> bool:
        for r in self.rules:
            if r.network_id and r.network_id != network_id:
                continue
            if "all" not in r.types and kind not in r.types:
                continue
            if _mask_matches(r.mask, hostmask):
                return True
        return False

    def add(self, mask: str, types: list[str], network_id: str = "") -> IgnoreRule:
        bad = [t for t in types if t not in IGNORE_TYPES]
        if bad:
            raise ValueError(_('Tipo de ignorado desconocido: {x}').format(x=', '.join(bad)))
        if not mask or any(c in mask for c in " \r\n\0"):
            raise ValueError(_("Máscara no válida"))
        for r in self.rules:
            if r.mask.lower() == mask.lower() and r.network_id == network_id:
                r.types = types
                return r
        rule = IgnoreRule(mask, types, network_id)
        self.rules.append(rule)
        return rule

    def remove(self, mask: str) -> bool:
        before = len(self.rules)
        self.rules[:] = [r for r in self.rules if r.mask.lower() != mask.lower()]
        return len(self.rules) != before


class Highlighter:
    def __init__(self, words: list[str], use_nick: bool = True):
        self.words = [w for w in words if w.strip()]
        self.use_nick = use_nick
        self._cache_key: tuple | None = None
        self._regex: re.Pattern | None = None

    def matches(self, text: str, nick: str) -> bool:
        terms = list(self.words)
        if self.use_nick and nick:
            terms.append(nick)
        key = tuple(terms)
        if key != self._cache_key:
            self._cache_key = key
            if terms:
                alts = "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
                # word boundaries that also respect IRC nick characters
                self._regex = re.compile(
                    rf"(?<![\w\[\]\\`^{{|}}-])(?:{alts})(?![\w\[\]\\`^{{|}}-])", re.IGNORECASE)
            else:
                self._regex = None
        return bool(self._regex and self._regex.search(text))
