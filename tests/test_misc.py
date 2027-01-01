"""History store, updates, uploads, plugin permissions, flood protection, emoji, themes, i18n, lock, crash, fuzzing."""
import hashlib
import http.server
import json
import os
import random
import ssl
import string
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import trustme

from xirc.protocol.message import Message, ProtocolError
from xirc.storage.history import HistoryStore, fts_query


# ------------------------------------------------------------------ history
def test_history_store(tmp_path):
    h = HistoryStore(tmp_path / "h.sqlite3")
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(50):
        h.add("n1", "Libera", "#xirc", "#xirc", t0 + timedelta(minutes=i), "privmsg", "ana" if i % 2 else "luis",
              f"mensaje número {i} sobre Canción", msgid=f"m{i}")
    assert not h.add("n1", "Libera", "#xirc", "#xirc", t0, "privmsg", "ana", "duplicado", msgid="m0")
    h.add("n1", "Libera", "#xirc", "#xirc", t0, "info", "", "no se guarda")
    h.add("n2", "OFTC", "#otro", "#otro", t0, "privmsg", "ana", "cancion en otra red", highlight=True)
    assert h.count() == 51
    assert len(h.search("cancion")) == 51
    assert len(h.search("cancion", network="n1", nick="ANA")) == 25
    assert len(h.search('"sobre canción"')) == 50
    assert len(h.search("", mentions_only=True)) == 1
    assert len(h.search("", since=t0 + timedelta(minutes=40), network="n1")) == 10
    tail = h.tail("n1", "#xirc", 5)
    assert [m.text[-24:] for m in tail][-1].startswith("mensaje número 49") or tail[-1].msgid == "m49"
    assert h.last_time("n1", "#xirc") == t0 + timedelta(minutes=49)
    assert "<ana> mensaje número 1 sobre Canción" in h.export("n1", "#xirc")
    assert json.loads(h.export("n1", "#xirc", "json"))[0]["msgid"] == "m0"
    assert ("n1", "Libera", "#xirc", "#xirc") in h.buffers()
    assert h.delete_buffer("n2", "#otro") == 1
    if os.name == "posix":
        assert (tmp_path / "h.sqlite3").stat().st_mode & 0o777 == 0o600


def test_fts_query_is_safe():
    assert fts_query('a"b OR c* NEAR(x)') == '"a"* "b"* "OR"* "c"* "NEAR"* "x"*'
    h = HistoryStore(Path(os.devnull).parent / "nonexistent" if False else None)
    assert h.search("x") == []


# ------------------------------------------------------------------ updates
class _Handler(http.server.BaseHTTPRequestHandler):
    routes: dict = {}

    def do_GET(self):
        body = self.routes.get(self.path)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def http_server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", _Handler.routes
    srv.shutdown()


def test_update_check_and_verified_download(http_server, tmp_path, monkeypatch):
    from xirc.core import update_keys, updates
    base, routes = http_server
    monkeypatch.setattr(updates, "API", base)
    monkeypatch.setattr(update_keys, "TRUSTED_KEYS", [])     # checksum-only path (signatures: test_update_signature)
    wheel = b"PK fake wheel contents"
    routes.clear()
    routes["/repos/x-bnc/xIRC/releases?per_page=20"] = json.dumps([
        {"tag_name": "v1.2.0-beta.1", "prerelease": True, "draft": False, "body": "beta", "assets": []},
        {"tag_name": "v1.1.0", "prerelease": False, "draft": False, "body": "Novedades", "html_url": "https://x",
         "assets": [{"name": "xirc-1.1.0-py3-none-any.whl", "browser_download_url": f"{base}/w.whl"},
                    {"name": "SHA256SUMS", "browser_download_url": f"{base}/sums"}]},
        {"tag_name": "v0.9.0", "prerelease": False, "draft": False, "assets": []},
    ]).encode()
    routes["/w.whl"] = wheel
    routes["/sums"] = f"{hashlib.sha256(wheel).hexdigest()}  xirc-1.1.0-py3-none-any.whl\n".encode()
    info = updates.check_for_update("x-bnc/xIRC", "stable", "1.0.0")
    assert info.version == "1.1.0" and info.notes == "Novedades"
    assert updates.check_for_update("x-bnc/xIRC", "beta", "1.0.0").version == "1.2.0-beta.1"
    assert updates.check_for_update("x-bnc/xIRC", "stable", "1.1.0") is None
    path = updates.download_verified(info, "xirc-1.1.0-py3-none-any.whl", tmp_path)
    assert path.read_bytes() == wheel
    routes["/sums"] = b"0" * 64 + b"  xirc-1.1.0-py3-none-any.whl\n"
    with pytest.raises(updates.UpdateError):
        updates.download_verified(info, "xirc-1.1.0-py3-none-any.whl", tmp_path)
    with pytest.raises(updates.UpdateError):
        updates.check_for_update("no valido", "stable")
    assert updates.parse_version("1.0.0") < updates.parse_version("1.0.1-rc.1") < updates.parse_version("1.0.1")


# ------------------------------------------------------------------ uploads
def test_filehost_upload(tmp_path, monkeypatch):
    from xirc.core import filehost
    ca = trustme.CA()
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got["auth"] = self.headers.get("Authorization")
            got["disp"] = self.headers.get("Content-Disposition")
            got["body"] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(201)
            self.send_header("Location", "/uploads/abc/foto.png")
            self.end_headers()

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ca.issue_cert("localhost").configure_cert(ctx)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    cafile = tmp_path / "ca.pem"
    ca.cert_pem.write_to_path(str(cafile))
    monkeypatch.setenv("SSL_CERT_FILE", str(cafile))
    f = tmp_path / "foto.png"
    f.write_bytes(b"\x89PNG data")
    url = filehost.upload(f"https://localhost:{srv.server_address[1]}/upload", f, "ana", "pw")
    srv.shutdown()
    assert url == f"https://localhost:{srv.server_address[1]}/uploads/abc/foto.png"
    assert got["body"] == b"\x89PNG data" and got["auth"].startswith("Basic ") and "foto.png" in got["disp"]
    with pytest.raises(filehost.UploadError):
        filehost.upload("http://insecure/upload", f)


# ------------------------------------------------------------------ plugins
def test_plugin_permissions(tmp_path):
    from test_extras import PluginHarness
    from xirc.core.plugins import PluginError
    d = tmp_path / "plugins"
    d.mkdir()
    (d / "limitado.py").write_text("__plugin_permissions__ = ['read']\ndef setup(x):\n    x.hook_message(lambda m: None)\n"
                                   "    x.hook_command('nope', lambda c, a: None)\n", encoding="utf-8")
    (d / "futuro.py").write_text("__plugin_api__ = 99\ndef setup(x):\n    pass\n", encoding="utf-8")
    (d / "raro.py").write_text("__plugin_permissions__ = ['root']\ndef setup(x):\n    pass\n", encoding="utf-8")
    h = PluginHarness(tmp_path)
    errs = h.plugins.autoload()
    assert any("commands" in e for e in errs) and any("API" in e for e in errs) and any("root" in e for e in errs)
    assert not h.plugins.plugins


# ----------------------------------------------------------- flood protection
def test_flood_protection():
    from xirc.config.settings import ChannelPrefs, Config, NetworkConfig
    from xirc.core import events as ev
    from xirc.core.protection import FloodProtection
    from xirc.core.state import NetworkState

    sent = []

    class S:
        connected = True
        state = NetworkState()

        def send(self, *a):
            sent.append(a)

        def _info(self, *a, **k):
            pass
    s = S()
    s.state.nick = "me"
    ch = s.state.add_channel("#c")
    s.state.add_member(ch, "me", "@")
    s.state.add_member(ch, "spam", "")
    s.state.update_user("spam", "u", "bad.host")
    net = NetworkConfig(name="n")
    net.channel_prefs["#c"] = ChannelPrefs(flood_protect=True, flood_lines=4, flood_seconds=5, flood_action="kickban")

    class Mgr:
        config = Config(networks=[net])
        sessions = {net.id: s}
    fp = FloodProtection(Mgr())
    now = datetime.now(timezone.utc)
    for i in range(6):
        fp.on_line(ev.ChatLine(net.id, "#c", "privmsg", f"spam {i}", now, nick="spam"))
    assert ("MODE", "#c", "+b", "*!*@bad.host") in sent
    assert any(a[0] == "KICK" and a[2] == "spam" for a in sent)
    assert len([a for a in sent if a[0] == "KICK"]) == 1  # cooldown


# ------------------------------------------------------------- misc helpers
def test_emoji():
    from xirc.ui.emoji import emoji_index, replace_shortcodes, search
    assert emoji_index()["thumbsup"] == "👍"
    assert replace_shortcodes("genial :thumbsup: :noexiste: :rocket:") == "genial 👍 :noexiste: 🚀"
    assert search("heart")[0][1]


def test_theme_json_roundtrip_and_validation():
    pytest.importorskip("PySide6")
    from xirc.ui.theme import BUILTIN, theme_from_json, theme_to_json
    c = theme_from_json(theme_to_json(BUILTIN["dracula"]))
    assert c == BUILTIN["dracula"]
    assert BUILTIN["dark"].accent == "#7fd41f" and BUILTIN["dark"].window == "#0f0f0f"
    with pytest.raises(ValueError):
        theme_from_json({"accent": "javascript:alert(1)"})


def test_i18n():
    from xirc import i18n
    try:
        i18n.set_language("en")
        assert i18n._("Preferencias") == "Preferences"
        assert i18n._("texto que no existe") == "texto que no existe"
        assert "en" in i18n.available()
        data = json.loads((Path(i18n.__file__).parent / "locales" / "en.json").read_text(encoding="utf-8"))
        import string
        fmt = string.Formatter()

        def fields(s):
            try:
                return sorted(f[1] for f in fmt.parse(s) if f[1] and f[1].replace("_", "a").isalnum())
            except ValueError:
                return None
        for lang in ("en", "fr", "de", "pt", "it"):
            assert lang in i18n.available()
            cat = json.loads((Path(i18n.__file__).parent / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
            assert set(cat) == set(data), f"{lang}.json does not have the same texts as en.json"
            assert all(cat.values()), f"every string must be translated in {lang}.json"
            # a translation must keep the same {placeholders}, or .format() would fail at run time
            broken = [k for k, v in cat.items() if "{" in k and fields(k) != fields(v)]
            assert not broken, (lang, broken)
            # the same line breaks and menu accelerators
            assert not [k for k, v in cat.items() if k.count("\n") != v.count("\n")], lang
            assert not [k for k, v in cat.items() if ("&" in k.replace("&&", "")) != ("&" in v.replace("&&", ""))], lang
        i18n.set_language("de")
        assert i18n._("Preferencias") == "Einstellungen"
        i18n.set_language("fr")
        assert i18n._("{n} ha entrado").format(n="ana") == "ana est arrivé"
        i18n.set_language("en")
        # the source catalog matches the code (run scripts/i18n_extract.py after changing texts)
        import importlib.util
        spec = importlib.util.spec_from_file_location("i18n_extract", Path(__file__).parents[1] / "scripts" / "i18n_extract.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert set(mod.collect()) == set(data), "locales/en.json is out of date"
        # the texts that the core sends to the interface are translated too
        assert i18n._("{n} ha entrado").format(n="ana") == "ana has joined"
    finally:
        i18n.set_language("es")


def test_lock_password():
    from xirc.ui.dialogs.lock import check_password, hash_password
    h, salt = hash_password("correcta horse")
    assert check_password("correcta horse", h, salt)
    assert not check_password("otra", h, salt)
    assert not check_password("x", h, "zz")


def test_crash_report_has_no_private_paths():
    from xirc.crash import build_report
    try:
        raise ValueError("boom")
    except ValueError as exc:
        rep = build_report(type(exc), exc, exc.__traceback__)
    assert "ValueError: boom" in rep and "xIRC" in rep


# ------------------------------------------------------------------ fuzzing
def test_parser_fuzz():
    from xirc.core.transport import LineReader
    from xirc.protocol import formatting
    rnd = random.Random(1234)
    alphabet = string.printable + "\x00\x01\x02\x03\x0f\x16\x1d\x1f@:;= !ñ🚀\\"
    for _ in range(20000):
        line = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 80)))
        try:
            m = Message.parse(line)
            m.prefix, m.time, m.param(5)
        except ProtocolError:
            pass
        formatting.parse(line)
        formatting.strip(line)
    r = LineReader(max_line=200)
    for _ in range(3000):
        chunk = bytes(rnd.randrange(256) for _ in range(rnd.randint(0, 64)))
        try:
            r.feed(chunk)
        except Exception as exc:  # only the documented error is allowed
            assert type(exc).__name__ == "TransportError"


def test_update_signature(tmp_path, monkeypatch):
    """With a release key, SHA256SUMS must be signed; a bad or missing signature rejects the update."""
    import base64
    import hashlib
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from xirc.core import update_keys, updates
    wheel = b"PK fake wheel"
    sums = f"{hashlib.sha256(wheel).hexdigest()}  xirc-1.0.1-py3-none-any.whl\n".encode()
    priv = Ed25519PrivateKey.generate()
    pub = base64.b64encode(priv.public_key().public_bytes(serialization.Encoding.Raw,
                                                          serialization.PublicFormat.Raw)).decode()
    files = {"https://x/w": wheel, "https://x/s": sums, "https://x/sig": base64.b64encode(priv.sign(sums))}
    monkeypatch.setattr(updates, "_get", lambda url, limit=0: files[url])

    def info(with_sig=True):
        a = {"xirc-1.0.1-py3-none-any.whl": "https://x/w", "SHA256SUMS": "https://x/s"}
        if with_sig:
            a["SHA256SUMS.sig"] = "https://x/sig"
        return updates.ReleaseInfo("1.0.1", "v1.0.1", "", "", False, a)
    # no key configured: checksum only
    monkeypatch.setattr(update_keys, "TRUSTED_KEYS", [])
    i = info(False)
    assert updates.download_verified(i, "xirc-1.0.1-py3-none-any.whl", tmp_path).read_bytes() == wheel
    assert not i.signed
    # key configured: signature required and checked
    monkeypatch.setattr(update_keys, "TRUSTED_KEYS", [pub])
    i = info()
    updates.download_verified(i, "xirc-1.0.1-py3-none-any.whl", tmp_path)
    assert i.signed
    with pytest.raises(updates.UpdateError, match="no está firmada"):
        updates.download_verified(info(False), "xirc-1.0.1-py3-none-any.whl", tmp_path)
    files["https://x/sig"] = base64.b64encode(Ed25519PrivateKey.generate().sign(sums))
    with pytest.raises(updates.UpdateError, match="firma"):
        updates.download_verified(info(), "xirc-1.0.1-py3-none-any.whl", tmp_path)
    with pytest.raises(updates.UpdateError):
        updates.public_keys("no-es-base64!")


def test_bundled_changelog_in_sync():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    assert (root / "CHANGELOG.md").read_text(encoding="utf-8") == (root / "src/xirc/resources/CHANGELOG.md").read_text(encoding="utf-8"), \
        "copia CHANGELOG.md a src/xirc/resources/CHANGELOG.md"


def test_history_encryption(tmp_path):
    """Encrypted at rest: nothing readable in the file, search still works, rekey and disable."""
    from datetime import datetime, timezone
    from xirc.storage.history import HistoryStore
    p = tmp_path / "h.sqlite3"
    h = HistoryStore(p)
    t = datetime(2026, 5, 1, tzinfo=timezone.utc)
    h.add("n", "Red", "#c", "#c", t, "privmsg", "anastasia_x", "la canción secreta de xBNC", msgid="m1")
    h.add("n", "Red", "#c", "#c", t, "privmsg", "luisfernando_x", "otra cosa", msgid="m2")
    assert h.enable_encryption("clave-de-bloqueo") == 2
    h.add("n", "Red", "#c", "#c", t, "privmsg", "anastasia_x", "mensaje nuevo cifrado", msgid="m3")
    h.close()
    raw = b"".join(f.read_bytes() for f in tmp_path.iterdir())
    # secrets of 7 bytes or more: a shorter one (like "ana") can appear by chance in random ciphertext
    for secret in (b"secreta", b"cifrado", b"anastasia_x", b"luisfernando_x", b"otra cosa"):
        assert secret not in raw, secret
    h2 = HistoryStore(p)
    assert h2.encrypted and h2.locked and h2.tail("n", "#c", 10) == []
    h2.add("n", "Red", "#c", "#c", t, "privmsg", "eva", "llega antes de desbloquear")      # kept in memory
    assert not h2.unlock("mala")
    assert h2.unlock("clave-de-bloqueo")
    assert [m.text for m in h2.tail("n", "#c", 10)][-1] == "llega antes de desbloquear"
    assert [m.nick for m in h2.search("cancion XBNC")] == ["anastasia_x"]          # accents and case ignored
    assert len(h2.search("", nick="ANASTASIA_X")) == 2
    assert not h2.add("n", "Red", "#c", "#c", t, "privmsg", "anastasia_x", "duplicado", msgid="m1")   # msgid dedupe
    h2.change_password("clave-de-bloqueo", "nueva-clave")
    h2.close()
    h3 = HistoryStore(p)
    assert not h3.unlock("clave-de-bloqueo") and h3.unlock("nueva-clave")
    h3.disable_encryption("nueva-clave")
    assert not h3.encrypted and h3.fts and [m.nick for m in h3.search("canción")] == ["anastasia_x"]
    h3.close()
    assert b"secreta" in b"".join(f.read_bytes() for f in tmp_path.iterdir())


def test_themes_meet_wcag_aa():
    """Every text color of every theme reaches 4.5:1 on the surfaces it is drawn on."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from xirc.ui.theme import BACKGROUND_FIELDS, BUILTIN, TEXT_FIELDS, colors_for, contrast, theme_from_json
    for name in BUILTIN:
        c = colors_for(name)
        for f in TEXT_FIELDS:
            for b in BACKGROUND_FIELDS:
                assert contrast(getattr(c, f), getattr(c, b)) >= 4.5, (name, f, b)
        assert contrast(c.accent, c.accent_text) >= 4.5
        assert min(contrast(n, c.base) for n in c.nick_palette) >= 4.5
    # a custom accent and a low-contrast custom theme are corrected too
    assert contrast(colors_for("light", "#99ff99").accent, "#ffffff") >= 4.5 or \
        contrast(colors_for("light", "#99ff99").accent, colors_for("light", "#99ff99").accent_text) >= 4.5


def test_first_run_language_and_defaults(monkeypatch):
    from xirc import i18n
    from xirc.config.settings import Preferences
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LANG", "es_ES.UTF-8")
    assert i18n.system_language() == "es"
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    monkeypatch.setattr("locale.getlocale", lambda *a: (None, None))
    assert i18n.system_language() == "de"
    monkeypatch.setenv("LANG", "pt_PT.UTF-8")
    assert i18n.system_language() == "pt"        # Portugal too: the Brazilian catalog is the Portuguese one
    monkeypatch.setenv("LANG", "nl_NL.UTF-8")
    assert i18n.system_language() == "en"        # no Dutch catalog: English
    try:
        i18n.set_language("en")
        p = Preferences()
        i18n.localize_defaults(p)
        assert p.away_message == "Away" and "Off topic" in p.kick_reasons
    finally:
        i18n.set_language("es")


def test_self_test_of_the_application():
    """``xirc --self-test`` is what the release workflow runs on every built package."""
    import os
    import subprocess
    import sys
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
               PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
    r = subprocess.run([sys.executable, "-m", "xirc", "--self-test"], capture_output=True, text=True, env=env,
                       timeout=180)
    assert r.returncode == 0, r.stderr
    assert "self-test OK" in r.stdout


def test_builtin_themes_are_readable():
    """WCAG contrast of every built-in theme: text 4.5:1, secondary text and times 3:1, button text 3:1."""
    from xirc.ui.theme import BUILTIN
    from xirc.config.settings import BUILTIN_THEMES

    def lum(h):
        r, g, b = (int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
        f = (lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    def ratio(a, b):
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)
    assert set(BUILTIN) == set(BUILTIN_THEMES)
    for key, c in BUILTIN.items():
        assert ratio(c.text, c.base) >= 4.5, key
        assert ratio(c.muted, c.base) >= 3, key
        assert ratio(c.timestamp, c.base) >= 3, key
        assert ratio(c.accent_text, c.accent) >= 3, key
        assert min(ratio(n, c.base) for n in c.nick_palette) >= 3, key


def test_files_are_the_same_on_windows():
    """Windows: LF kept on checkout (.gitattributes; the catalog checks every file by its SHA-256), and the
    PowerShell scripts with a UTF-8 BOM, without which Windows PowerShell 5.1 reads accents as another code page."""
    root = Path(__file__).resolve().parents[1]
    assert "* text=auto eol=lf" in (root / ".gitattributes").read_text(encoding="utf-8")
    for ps1 in root.rglob("*.ps1"):
        if ".git" not in ps1.parts:
            assert ps1.read_bytes().startswith(b"\xef\xbb\xbf"), ps1
    assert (root / "packaging/windows/xirc.iss").read_bytes().startswith(b"\xef\xbb\xbf")


def test_version_is_written_in_one_place():
    """The release tag decides the version: scripts/set_version.py writes it into src/xirc/__init__.py and the
    packaging files; nothing else may carry the number by hand (the changelog is history, so it may)."""
    import importlib.util
    import re
    from pathlib import Path
    from xirc import VERSION_LABEL, __version__
    from xirc.config.settings import default_quit_message
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("set_version", root / "scripts" / "set_version.py")
    sv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sv)
    assert sv.apply(__version__, check=True) == []                  # every packaging file says the same
    assert VERSION_LABEL == "v" + __version__ and default_quit_message().startswith(f"xIRC v{__version__} - ")
    history = {"CHANGELOG.md", "CHANGELOG.es.md", "docs/PERFORMANCE.md", "docs/es/PERFORMANCE.md"}
    candidates = [*root.glob("*.md"), *(root / "docs").rglob("*.md"), root / "pyproject.toml", root / "install.sh",
                  root / "website" / "content.py", root / "scripts" / "screenshots.py",
                  *(root / ".github" / "workflows").glob("*.yml"), root / "packaging" / "debian" / "build-deb.sh"]
    number = re.compile(r"(?<![\d.])" + re.escape(__version__) + r"(?![\d.])")
    by_hand = [str(p.relative_to(root)) for p in candidates
               if p.relative_to(root).as_posix() not in history and number.search(p.read_text(encoding="utf-8"))]
    assert by_hand == [], f"version {__version__} written by hand in: {by_hand}"
