"""Interface translations.

Texts are written in Spanish in the source code and wrapped in ``_()``. Other
languages live in ``xirc/locales/<code>.json`` as {"texto en español": "translation"}
(the format Weblate calls "JSON nested/simple"). Missing entries fall back to
Spanish, so a partial translation never breaks the interface.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)
LOCALES = Path(__file__).resolve().parent / "locales"
LANGUAGES = {"es": "Español", "en": "English", "fr": "Français", "de": "Deutsch", "pt": "Português",
             "it": "Italiano"}
_catalog: dict[str, str] = {}
_lang = "es"


def available() -> dict[str, str]:
    langs = {"es": LANGUAGES["es"]}
    for p in sorted(LOCALES.glob("*.json")):
        if p.stem != "template":
            langs[p.stem] = LANGUAGES.get(p.stem, p.stem)
    return langs


def set_language(code: str) -> None:
    global _catalog, _lang
    _lang = code or "es"
    _catalog = {}
    if _lang == "es":
        return
    # a text missing in a translation shows in English (complete), not in Spanish
    for code in (["en"] if _lang != "en" else []) + [_lang]:
        path = LOCALES / f"{code}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            _catalog.update({k: v for k, v in data.items() if isinstance(v, str) and v})
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("No se pudo cargar la traducción %s: %s", code, exc)


def language() -> str:
    return _lang


def _(text: str) -> str:
    return _catalog.get(text, text)


def N_(text: str) -> str:
    """Mark a text for translation without translating it yet (it is translated later with _())."""
    return text


def system_language() -> str:
    """Interface language for a first start: the system's, if xIRC has it, otherwise English."""
    import locale
    import os
    codes = []
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        if os.environ.get(var):
            codes.extend(os.environ[var].split(":"))
    try:
        loc = locale.getlocale()[0]
        if loc:
            codes.append(loc)
    except ValueError:
        pass
    have = available()
    for c in codes:
        short = c.split(".")[0].split("_")[0].lower()
        if short in have:
            return short
    return "en"


def localize_defaults(prefs) -> None:
    """Texts that other people see (away message, kick reasons) start in the interface language."""
    defaults = {"away_message": N_("Ausente")}
    for attr, text in defaults.items():
        if getattr(prefs, attr) == text:
            setattr(prefs, attr, _(text))
    reasons = [N_("Comportamiento inapropiado"), N_("Flood"), N_("Spam o publicidad"), N_("Fuera de tema"),
               N_("Lenguaje ofensivo")]
    if prefs.kick_reasons == reasons:
        prefs.kick_reasons = [_(r) for r in reasons]
