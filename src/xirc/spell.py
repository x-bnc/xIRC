"""Spell checking with pyspellchecker (pure Python, dictionaries included).

Dictionaries load in a background thread so start-up is not delayed. Words in
the personal dictionary, nicks, channels, URLs, commands and words with digits
are never flagged.
"""
from __future__ import annotations

import logging
import re
import threading
from pathlib import Path

log = logging.getLogger(__name__)

AVAILABLE_LANGUAGES = {"es": "Español", "en": "English", "fr": "Français", "de": "Deutsch", "pt": "Português",
                       "it": "Italiano", "nl": "Nederlands", "ru": "Русский", "eu": "Euskara",
                       "ar": "العربية", "fa": "فارسی", "lv": "Latviešu"}
# whole words made only of letters (tokens mixing letters and digits, like "pepe123", are skipped)
WORD_RE = re.compile(r"(?<![\w'’])[^\W\d_]+(?:['’][^\W\d_]+)*(?![\w'’])", re.UNICODE)


class SpellChecker:
    def __init__(self, languages: list[str], personal_path: Path | None = None):
        self.languages = [l for l in languages if l in AVAILABLE_LANGUAGES]
        self.personal_path = personal_path
        self.personal: set[str] = set()
        self.session_ignored: set[str] = set()
        self._checkers: list = []
        self._ready = threading.Event()
        self.error = ""
        self._cache: dict[str, bool] = {}
        if personal_path and personal_path.exists():
            try:
                self.personal = {w.strip().lower() for w in personal_path.read_text(encoding="utf-8").splitlines()
                                 if w.strip()}
            except OSError:
                pass

    @staticmethod
    def available() -> bool:
        try:
            import spellchecker  # noqa: F401
            return True
        except ImportError:
            return False

    def load_async(self, on_ready=None) -> None:
        def work():
            try:
                from spellchecker import SpellChecker as _SC
                self._checkers = [_SC(language=l) for l in self.languages]
            except Exception as exc:  # missing package or corrupt dictionary
                self.error = str(exc)
                log.warning("Corrector ortográfico no disponible: %s", exc)
            self._ready.set()
            if on_ready:
                on_ready()
        threading.Thread(target=work, name="xirc-spell", daemon=True).start()

    def load_sync(self) -> None:
        from spellchecker import SpellChecker as _SC
        self._checkers = [_SC(language=l) for l in self.languages]
        self._ready.set()

    @property
    def ready(self) -> bool:
        return self._ready.is_set() and bool(self._checkers)

    def is_correct(self, word: str, extra_ok: set[str] | None = None) -> bool:
        if not self.ready:
            return True
        w = word.lower().replace("’", "'")
        if len(w) < 2 or w in self.personal or w in self.session_ignored or (extra_ok and w in extra_ok):
            return True
        cached = self._cache.get(w)
        if cached is not None:
            return cached
        ok = any(w in c for c in self._checkers)
        if len(self._cache) > 20000:
            self._cache.clear()
        self._cache[w] = ok
        return ok

    def suggestions(self, word: str, limit: int = 6) -> list[str]:
        if not self.ready:
            return []
        w = word.lower()
        out: list[str] = []
        for c in self._checkers:
            cands = c.candidates(w) or set()
            best = c.correction(w)
            ordered = ([best] if best and best in cands else []) + sorted(cands - {best}, key=lambda x: -c.word_usage_frequency(x))
            for cand in ordered:
                if cand and cand != w and cand not in out:
                    out.append(cand)
        if word[:1].isupper():
            out = [o[:1].upper() + o[1:] for o in out]
        return out[:limit]

    def add_to_personal(self, word: str) -> None:
        self.personal.add(word.lower())
        self._cache.pop(word.lower(), None)
        if self.personal_path:
            try:
                self.personal_path.parent.mkdir(parents=True, exist_ok=True)
                self.personal_path.write_text("\n".join(sorted(self.personal)) + "\n", encoding="utf-8")
            except OSError as exc:
                log.error("No se pudo guardar el diccionario personal: %s", exc)

    def ignore(self, word: str) -> None:
        self.session_ignored.add(word.lower())
        self._cache.pop(word.lower(), None)


# Scripts without spaces between words (CJK, Thai...) cannot be checked word by word, and scripts with no
# dictionary loaded would be marked wrong entirely; such words are skipped.
_NO_SPACE_SCRIPTS = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL", "THAI", "LAO", "KHMER", "MYANMAR", "TIBETAN",
                     "BOPOMOFO", "YI ")
_SCRIPT_LANGS = {"ARABIC": {"ar", "fa"}, "HEBREW": {"he"}, "CYRILLIC": {"ru", "uk"}, "GREEK": {"el"}}


def _script_checkable(word: str, langs: set[str]) -> bool:
    import unicodedata
    for ch in word:
        if ch.isascii():
            continue
        name = unicodedata.name(ch, "")
        if name.startswith(_NO_SPACE_SCRIPTS):
            return False
        for script, ls in _SCRIPT_LANGS.items():
            if name.startswith(script):
                return bool(ls & langs)
    return True


def misspelled_ranges(text: str, checker: SpellChecker, extra_ok: set[str] | None = None) -> list[tuple[int, int]]:
    """(start, length) of misspelled words, skipping commands, URLs, channels and nicks."""
    if not text or text.startswith("/") and not text.startswith("//"):
        # commands: only check the free text of /me, /msg target ..., /say
        lower = text.lower()
        if lower.startswith("/me "):
            offset = 4
        elif lower.startswith(("/msg ", "/notice ", "/query ")):
            parts = text.split(" ", 2)
            if len(parts) < 3:
                return []
            offset = len(parts[0]) + len(parts[1]) + 2
        else:
            return []
    else:
        offset = 0
    out = []
    skip_spans = [(m.start(), m.end()) for m in re.finditer(r"\S*(?:://|www\.)\S*|[#&]\S+|\S+@\S+", text)]
    langs = set(getattr(checker, "languages", []) or [])
    for m in WORD_RE.finditer(text, offset):
        s, e = m.start(), m.end()
        if any(a <= s < b for a, b in skip_spans):
            continue
        if not _script_checkable(m.group(0), langs):
            continue
        if not checker.is_correct(m.group(0), extra_ok):
            out.append((s, e - s))
    return out
