# Developer guide

**English** · [Español](es/DEVELOPER_GUIDE.md)

## Repository layout

```
src/xirc/
  __init__.py          version
  app.py               entry point, arguments, logging, first-start language
  protocol/            pure IRC parsing (message, isupport, ctcp, formatting)
  core/                session, transport, proxy, state, commands, manager, events, filters, STS,
                       irc:// URLs, dcc, plugins, mscript (scripts), certs, protection, updates, filehost,
                       xbnc (xBNC login format and panel lines)
  spell.py             spell checker
  i18n.py, locales/    translations
  crash.py             error report
  tui.py               terminal interface
  config/              settings (JSON, network presets), paths, secrets (keyring)
  storage/             history.py (SQLite + FTS5), logs.py (text)
  ui/                  main_window, features, panels, input_line, buffers, render, theme, emoji, previews,
                       actions, dialogs/ (network_edit, xbnc_setup, wizard, preferences…)
  resources/           logos (logo-dark/light.png, mark.png), icons, CHANGELOG copies for "What's new"
tests/                 fake_server.py, fake_proxy.py, conftest.py and the tests
examples/plugins/      example plugins (tested in tests/test_extras.py)
packaging/             linux, debian, fedora, arch, pyinstaller, windows, macos, icons
scripts/               build, icons, screenshots, UI review, command docs, i18n, link check, website
docs/                  documentation in English; docs/es/ in Spanish
website/               the website irc.xbnc.org: texts, css/, js/, images/, fonts/, nginx/Apache (docs/WEBSITE.md)
```

## Run and debug

```sh
pip install -r requirements-dev.txt && pip install -e .
xirc --portable /tmp/xirc-dev --debug      # isolated settings and detailed log
```

The diagnostic log (`xirc.log`) shows the traffic (`<<`/`>>`) with credentials hidden.

## Tests

```sh
QT_QPA_PLATFORM=offscreen python -m pytest            # everything
python -m pytest tests/test_session.py -k sasl         # a subset
```

- `tests/fake_server.py`: a configurable asynchronous IRC server (`caps=None` simulates a server without IRCv3;
  `fragment=True` sends byte by byte; `ssl_context` for TLS; `nicks_in_use`, `sasl_user/password`, …).
  `srv.send(line)` injects traffic and `srv.wait_for(prefix)` waits for what the client sends.
  With `xbnc_accounts={"user": ("password", ["Net1", "Net2"])}` it logs clients in exactly like xBNC does
  (the same rules as `crates/xbncd/src/downstream.rs`): `user/network@device:password` in any order, the
  same error messages, control connections only with `soju.im/bouncer-networks` and no network.
- `conftest.make_session()` creates a real `Session` with an event `Recorder` (`rec.wait(predicate)`).
- TLS tests use `trustme` to create a temporary CA.
- `tests/test_ui.py` starts the whole window in `offscreen` mode with the simulated server in another thread.
- `tests/test_connect.py`: services logins, Login on Connect, user modes, waiting for the login before joining,
  wrong passwords, local address, network presets, xBNC panel lines and `/server host +port`.
- `tests/test_xbnc.py`: xBNC login format, refused logins, all-networks mode, history, read markers.
- `tests/test_fuzz.py`: Hypothesis fuzzing of every parser (`XIRC_FUZZ_EXAMPLES=20000` for more cases). It
  found, for example, that a lone CR could stay inside a message.
- `tests/test_fish.py`, `tests/test_script_plugins.py`: FiSH encryption and Lua/JavaScript plugins.
- `scripts/loadtest.py --check`: a load test with limits (see [PERFORMANCE.md](PERFORMANCE.md)).

## Visual review

```sh
QT_QPA_PLATFORM=offscreen python scripts/ui_review.py /tmp/review en   # or es
```

It renders every menu (and its submenus), the network editor tabs, the xBNC form, the assistant and every
preferences tab, in the dark and light themes, to PNG files. Look at them after changing the interface or the
theme. `scripts/screenshots.py docs/images` makes the README screenshots.

`tests/test_ui.py::test_no_window_squashes_its_fields` opens every dialog with every *More options* open and on
every page, and fails if a field, button or check box is lower than its text needs or a wrapped label is cut.
Two pieces keep it that way: `theme.keep_height()` gives every such control the minimum height of its text, and a
dialog that can grow puts its content in `fit.FitScrollArea` and calls `fit.fit_window()` when something opens.

## Adding a command

In `core/commands.py`:

```python
@command("slap", N_("/slap nick"), N_("Golpea a alguien con una trucha"))
def c_slap(self, s: Session, key: str, args: str, raw: str) -> None:
    if not args:
        raise CommandError(_("Uso: /slap nick"))
    s.say(self._target_name(s, key), _("golpea a {nick} con una trucha").format(nick=_clean(args)),
          action=True, origin=key)
```

- The usage and the help of `@command` use `N_()` (they are evaluated at import time) and are translated when
  shown.
- Raise `CommandError` for usage errors (they are shown in the window).
- Use `_clean()` on any text from the user (it rejects CR/LF/NUL).
- Pass `origin=key` to `send()`/`say()` so that *labeled-response* brings the replies to that window.
- Add a test in `tests/test_units.py`, regenerate the reference with `python scripts/gen_command_docs.py`
  (it writes `docs/COMMANDS.md` and `docs/es/COMMANDS.md`) and translate the new texts.

## Handling a server command or numeric

Add `_on_<command>` (lower case) in `Session`, or a branch in `_on_numeric`. Update `NetworkState`, emit events
and call `_mark_dirty(channel)` if the user list changes. Add the case to the simulated server if needed, and an
integration test.

## Adding an event

1. Define a `@dataclass(frozen=True)` in `core/events.py` inheriting from `Event`.
2. Emit it from the session with `self.emit(...)`.
3. In `MainWindow`, write `_ev_<ClassName>(self, e)`: it is called automatically.

## Adding a preference or a network option

1. A field with a default in `Preferences` or `NetworkConfig` (`config/settings.py`); loading tolerates wrong
   types. Validate it in `NetworkConfig.validate()` if it can be wrong.
2. A control in `ui/dialogs/preferences.py` or `ui/dialogs/network_edit.py` (creation and `_save`).
3. The real effect in `MainWindow.apply_preferences`, the session or wherever it is used. **Do not add options
   that do nothing.**
4. Document it in `docs/CONFIGURATION.md` and `docs/es/CONFIGURATION.md`, and test that it persists.

## Adding a known network

Add a `NetworkPreset` to `NETWORK_PRESETS` in `config/settings.py` only with data checked on the network's own
pages: server, port, TLS **only if its certificate is valid**, login method and services bot. Add it to the table
in `docs/NETWORKS.md` and `docs/es/NETWORKS.md` with the source. `tests/test_connect.py` checks that every
preset is valid.

## Threads

- Qt thread: the whole interface.
- `xirc-core` thread: an asyncio loop with all the sessions.
- From the UI to the core: `Manager.call(fn)` / `Manager.execute(...)` (they use `call_soon_threadsafe`).
- From the core to the UI: events through `Bridge.event` (queued connection).
- Never call `Session` methods directly from the UI.

## Documentation

English is the main language of the documentation and Spanish the second one. Every document exists in both:
`README.md` / `README.es.md` and the other root files with `.es.md`, and `docs/X.md` / `docs/es/X.md`. Change
both in the same commit. `python scripts/check_links.py` checks that every relative link points to an existing
file. The changelog shown in *Help → What's new* is a copy in `src/xirc/resources/` (`CHANGELOG.md` and
`CHANGELOG.es.md`), made by `scripts/build.sh`.

## Publishing a release

Maintainers publish with `xirc-admin` (a separate tool, not in the .zip). Releases are **built by GitHub**,
never on a personal computer, and nothing is published unless every check passes:

1. `xirc-admin publish` checks the folder, pushes `main` and the tag `vX.Y.Z`.
2. `.github/workflows/release.yml` runs in this order, and stops at the first failure:
   - `version`: the tag `vX.Y.Z` is valid and the CHANGELOG has its section. Every build job then runs
     `scripts/set_version.py` with the tag, which writes the version into `src/xirc/__init__.py` (the one place the
     code reads it from; `pyproject.toml` takes it from there) and the packaging files.
   - `tests` (the reusable `tests.yml`): unit and interface tests on Linux, Windows and macOS with Python 3.10
     and 3.13, tests against real IRC servers, fuzzing and the load test.
   - `security` (the reusable `security.yml`): `pip-audit --strict` on the dependencies, `bandit -r src -ll`,
     `gitleaks` over the whole git history, `scripts/check_links.py`, the website with
     `scripts/build_site.py --check`, and the translation catalog up to date.
   - `build`, on `ubuntu-22.04`, `windows-latest` and `macos-latest`: builds each package, **installs it and
     runs `xirc --self-test`** from the installed copy (wheel in a clean virtual environment, `.deb` with apt,
     the Linux executable, the Windows installer in silent mode, the app inside the mounted `.dmg`).
   - `draft`: checks every expected file, writes `SHA256SUMS`, has GitHub sign the **build provenance** of each
     file (`actions/attest-build-provenance`, public repositories or GitHub Enterprise Cloud) and creates the
     release as a **draft**.
3. `xirc-admin` downloads the draft and verifies it (files, `SHA256SUMS`, version inside the wheel,
   `gh attestation verify` for each file), signs `SHA256SUMS` with the Ed25519 release key
   (`SHA256SUMS.sig`), checks the signature against `core/update_keys.py` and only then publishes the draft. If
   any step fails it deletes the draft and the tag.
4. Publishing the release starts `.github/workflows/website.yml`, which updates <https://irc.xbnc.org> with the
   documentation of that release ([The xIRC website](WEBSITE.md)).

Anyone can check that a downloaded file was built by GitHub from this repository:

```sh
gh attestation verify xIRC-<version>-setup.exe --repo x-bnc/xIRC
```

`xirc --self-test` starts xIRC without a window (offscreen, temporary profile) and checks its resources, the
translations, the main window in the dark and light themes, TLS validation, the history database with search,
and the scripting engine. It prints `xIRC X.Y.Z self-test OK` and exits with 0, or lists what failed and exits
with 1.

By hand, without GitHub (for testing the packaging):

1. Update the version in `src/xirc/__init__.py`, `pyproject.toml`, `packaging/*`, `CHANGELOG.md` and
   `CHANGELOG.es.md`.
2. `sh scripts/build.sh` (the tests must pass).
3. Build the packages on each platform (see [INSTALL.md](../INSTALL.md)).
4. Regenerate the screenshots if the interface changed: `python scripts/screenshots.py docs/images`.
5. Signing: `packaging/signing/sign-release.sh dist` signs the binaries (if there are certificates), writes
   `SHA256SUMS` and, with `XIRC_UPDATE_SIGNING_KEY`, `SHA256SUMS.sig` for the updater. The first time, create
   the keys with `python scripts/release_sign.py keygen`, keep the private one as a GitHub secret and put the
   public one in `src/xirc/core/update_keys.py`.
6. Plugin catalog: `python scripts/build_catalog.py plugins-catalog <base url> > plugins-catalog/index.json`.

## Translations

See [TRANSLATING.md](TRANSLATING.md). Interface texts are written in Spanish inside `_()`.

## Tests against real servers

`tests/integration/` starts Ergo and InspIRCd with `docker compose` and runs the real session against them:

```sh
docker compose -f tests/integration/docker-compose.yml up -d
XIRC_IT_SERVERS=ergo=127.0.0.1:6667,inspircd=127.0.0.1:6668 python -m pytest tests/integration
```

Without `XIRC_IT_SERVERS` these tests are skipped. In GitHub Actions the `real-servers` job runs them.

## Performance

`python scripts/benchmark.py` (see [PERFORMANCE.md](PERFORMANCE.md)).
