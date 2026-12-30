# Contributing

**English** · [Español](CONTRIBUTING.es.md)

Thank you for helping to improve xIRC!

**Author:** y2k · © 2026 Luis P. (y2k) · GPL-3.0-or-later. Every contribution is reviewed by the author before
it goes in; it is published under the project's license, and you keep the credit for it in the history of the
repository.

## Setting up

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e .
QT_QPA_PLATFORM=offscreen python -m pytest
```

## Rules

1. **Nothing fake**: buttons, options or commands without a real function are not accepted.
2. **Tests are required**: every fix or new feature comes with tests. The protocol is tested against
   `tests/fake_server.py`; extend it if you need a new server reply. Cover the error cases too, not only the
   ideal scenario.
3. **Layer separation**: `protocol/` does no I/O; `core/` does not import Qt; `ui/` only uses events and the
   `Manager`. See [ARCHITECTURE.md](ARCHITECTURE.md).
4. **Security**: never log passwords; validate any data that goes to the server; escape everything that is
   shown. Do not add options that turn TLS verification off.
5. **Visible errors**: do not catch exceptions without telling the user or the log.
6. **Up-to-date documentation**: English is the main language and Spanish the second; change both versions
   (`X.md` and `X.es.md`, `docs/X.md` and `docs/es/X.md`). If you change commands, run
   `python scripts/gen_command_docs.py`; if you change options, update `docs/CONFIGURATION.md`; note the changes
   in `CHANGELOG.md` and `CHANGELOG.es.md`. `python scripts/check_links.py` checks the links.
7. **Translations**: interface texts are written in Spanish inside `_()`; run `python scripts/i18n_extract.py`
   and complete `src/xirc/locales/en.json` (see [docs/TRANSLATING.md](docs/TRANSLATING.md)).
8. **Style**: PEP 8, lines of up to 120 characters, type annotations, English names in the code.

## Workflow

1. Create a branch from `main`.
2. Make small commits with descriptive messages.
3. Make sure `python -m pytest` passes on Linux (and, if you can, on Windows/macOS).
4. Open a pull request explaining what and why.

## Versioning

Semantic versioning: `MAJOR.MINOR.PATCH`. The version is in `src/xirc/__init__.py`, `pyproject.toml` and the
files in `packaging/`; change it in all of them at once.
