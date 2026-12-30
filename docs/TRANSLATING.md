# Translating xIRC

**English** · [Español](es/TRANSLATING.md)

The interface is written in Spanish and translated into English, French, German, Brazilian Portuguese and
Italian. Any other language is welcome. The
documentation is written in English (the main language) and Spanish.

## How it works

- The visible texts of the code are inside `_("...")` (`xirc.i18n`). Texts with values use named
  placeholders: `_("{nick} ha entrado en {channel}").format(nick=…, channel=…)`.
- Texts defined at import time (command help, action names, tables of labels) are marked with `N_("...")` and
  translated with `_()` where they are shown.
- Each language is a JSON file in `src/xirc/locales/<code>.json` with `"Spanish text": "translation"` pairs.
- An untranslated text (empty or missing value) is shown in English (in Spanish only in the English catalog
  itself), so a partial translation never mixes in Spanish.
- Qt's own texts (the Yes, No and Cancel buttons of the system dialogs) follow the interface language with Qt's
  translations (`qtbase_<code>`; Portuguese uses `pt_BR`).
- On the first start xIRC uses the system's language if it has a catalog for it, and English otherwise. It can
  be changed in *Preferences → Appearance → Interface language* and applies after a restart.
- Texts that other people see (the away message and the kick reasons) start in the interface language on the
  first start; after that they are your own settings.

## Adding a language

```sh
python scripts/i18n_extract.py                 # updates locales/template.json with every text
cp src/xirc/locales/template.json src/xirc/locales/fr.json
# translate the values of fr.json
python -m pytest tests/test_misc.py -k i18n       # checks that the JSON is valid
```

Keep the placeholders `{name}` exactly as they are, `%s`, the line breaks, `&` (menu accelerator) and the
command names (`/join`); the test checks the placeholders, the line breaks and the accelerators of every catalog.
Add the language's name to `LANGUAGES` in `src/xirc/i18n.py`, to the list in `tests/test_misc.py::test_i18n`,
and its messages to the `[Languages]` and `[CustomMessages]` sections of `packaging/windows/xirc.iss`.

## For programmers

- Write new texts in Spanish inside `_()`, with `.format()` for values (never an f-string inside `_()`).
- At module or class level use `N_()` and translate where the text is shown.
- `scripts/i18n_fstrings.py FILE…` turns old literals and f-strings into translatable texts; review the diff,
  because it cannot tell an interface text from data such as protocol tokens.
- Run `scripts/i18n_extract.py` and complete every catalog (`en`, `fr`, `de`, `pt`, `it`) in the same change.
  The test fails if a text is not translated, if a catalog is out of date or if a translation changes the
  placeholders, the line breaks or the accelerators.

## Documentation

Each document has an English file and a Spanish one (`README.md` / `README.es.md`, `docs/X.md` /
`docs/es/X.md`). To add another language, create `docs/<code>/` and `*.<code>.md` files and add a link to the
language switch at the top of each document.

## Weblate

The key-value JSON format works with Weblate ("JSON file", template `template.json`). The project does not have a
Weblate instance set up yet.
