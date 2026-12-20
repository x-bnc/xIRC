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
LANGUAGES = {"es": "Español", "en": "English"}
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
    path = LOCALES / f"{_lang}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        _catalog = {k: v for k, v in data.items() if isinstance(v, str) and v}
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("No se pudo cargar la traducción %s: %s", _lang, exc)


def language() -> str:
    return _lang


def _(text: str) -> str:
    return _catalog.get(text, text)
