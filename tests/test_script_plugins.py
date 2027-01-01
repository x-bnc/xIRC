"""Lua and JavaScript plugins: same API, permissions and lifecycle as Python plugins."""
import asyncio
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication  # noqa: E402

from conftest import make_session  # noqa: E402
from fake_server import FakeServer  # noqa: E402
from test_extras import PluginHarness, connected  # noqa: E402
from xirc.core import events as ev  # noqa: E402
from xirc.core.commands import run_line  # noqa: E402
from xirc.core.plugins import PluginError  # noqa: E402
from xirc.core.script_plugins import lua_available  # noqa: E402

LUA = '''
plugin = {name = "PruebaLua", version = "2.0", description = "lua", permissions = {"commands", "read", "server", "timers", "send"}}
state = {raw = 0, ticks = 0, torn = false}
function setup(xirc)
  xirc.hook_command("eco", function(ctx, args) ctx.reply("eco: " .. args) end, "repite")
  xirc.hook_message(function(m) if m.text:find("secreto") then return xirc.EAT end end)
  xirc.hook_server(function(raw) state.raw = state.raw + 1 end, "PRIVMSG")
  xirc.hook_timer(0.1, function() state.ticks = state.ticks + 1 end)
  local cfg = xirc.config()
  cfg.veces = (cfg.veces or 0) + 1
  xirc.save_config(cfg)
  local n = xirc.networks()
  state.nets = #n
end
function teardown() state.torn = true end
'''

JS = '''
var plugin = {name: "PruebaJS", version: "3.0", description: "js", permissions: ["commands", "read", "server", "timers"]};
var state = {raw: 0, ticks: 0, torn: false};
function setup(xirc) {
  xirc.hook_command("ecojs", function (ctx, args) { ctx.reply("ecojs: " + args); }, "repite");
  xirc.hook_message(function (m) { if (m.text.indexOf("secreto") >= 0) return xirc.EAT; });
  xirc.hook_server(function (raw) { state.raw += 1; }, "PRIVMSG");
  xirc.hook_timer(0.1, function () { state.ticks += 1; });
  var c = xirc.config(); c.veces = (c.veces || 0) + 1; xirc.save_config(c);
}
function teardown() { state.torn = true; }
'''


@pytest.fixture(scope="module", autouse=True)
def core_app():
    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


async def _run(tmp_path, filename, source, cmd, reply):
    d = tmp_path / "plugins"
    d.mkdir()
    (d / filename).write_text(source, encoding="utf-8")
    h = PluginHarness(tmp_path)
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    s.emit = lambda e: (rec(e), h._emit(e))
    s.raw_hooks.append(h.plugins.on_raw)
    h.sessions[s.id] = s
    s.start()
    await connected(rec)
    assert h.plugins.autoload() == []
    name = Path(filename).stem
    p = h.plugins.plugins[name]
    run_line(h.commands, s, "", f"/{cmd} hola")
    assert any(isinstance(e, ev.ChatLine) and e.text == f"{reply}: hola" for e in h.events)
    await srv.send(":a!b@c PRIVMSG tester :esto es secreto")
    await srv.send(":a!b@c PRIVMSG tester :esto no")
    await rec.wait(lambda e: isinstance(e, ev.ChatLine) and e.text == "esto no")
    shown = [e.text for e in h.events if isinstance(e, ev.ChatLine)]
    assert "esto no" in shown and "esto es secreto" not in shown
    await asyncio.sleep(0.35)
    h.plugins.reload(name)
    assert h.plugins.plugins[name].data["veces"] == 2
    p2 = h.plugins.plugins[name]
    h.plugins.unload(name)
    assert cmd not in h.plugins.commands
    await s.disconnect()
    await srv.stop()
    return p, p2


@pytest.mark.skipif(not lua_available(), reason="lupa no instalado")
async def test_lua_plugin_lifecycle(tmp_path):
    p, p2 = await _run(tmp_path, "prueba_lua.lua", LUA, "eco", "eco")
    assert p.title == "PruebaLua" and p.version == "2.0" and p.language == "Lua"
    st = p.module.lua.globals()["state"]
    assert st["raw"] == 2 and st["ticks"] >= 2 and st["nets"] == 0
    assert p2.module.lua.globals()["state"]["torn"] is True


async def test_js_plugin_lifecycle(tmp_path):
    p, p2 = await _run(tmp_path, "prueba_js.js", JS, "ecojs", "ecojs")
    assert p.title == "PruebaJS" and p.language == "JavaScript"
    st = p.module.engine.globalObject().property("state")
    assert st.property("raw").toInt() == 2 and st.property("ticks").toInt() >= 2
    assert p2.module.engine.globalObject().property("state").property("torn").toBool()


@pytest.mark.skipif(not lua_available(), reason="lupa no instalado")
def test_lua_sandbox_and_permissions(tmp_path):
    d = tmp_path / "plugins"
    d.mkdir()
    (d / "malo.lua").write_text('function setup(x) os.execute("echo hola") end', encoding="utf-8")
    (d / "python.lua").write_text('function setup(x) local c = x.__class__ end', encoding="utf-8")
    (d / "sinpermiso.lua").write_text('plugin = {permissions = {"read"}}\n'
                                      'function setup(x) x.hook_command("z", function() end) end', encoding="utf-8")
    (d / "sintaxis.lua").write_text('function setup(x)', encoding="utf-8")
    (d / "nosetup.lua").write_text('x = 1', encoding="utf-8")
    h = PluginHarness(tmp_path)
    errors = h.plugins.autoload()
    assert len(errors) == 5 and not h.plugins.plugins
    assert any("permiso" in e for e in errors)


def test_js_sandbox(tmp_path):
    d = tmp_path / "plugins"
    d.mkdir()
    (d / "require.js").write_text("function setup(x) { require('fs'); }", encoding="utf-8")
    (d / "sinpermiso.js").write_text('var plugin = {permissions: ["read"]};\n'
                                     'function setup(x) { x.hook_command("z", function(){}); }', encoding="utf-8")
    (d / "sintaxis.js").write_text("function setup(x) {", encoding="utf-8")
    h = PluginHarness(tmp_path)
    errors = h.plugins.autoload()
    assert len(errors) == 3 and not h.plugins.plugins


@pytest.mark.skipif(not lua_available(), reason="lupa no instalado")
def test_lua_endless_loop_is_stopped(tmp_path, monkeypatch):
    from xirc.core import script_plugins
    monkeypatch.setattr(script_plugins, "CALL_LIMIT", 0.3)
    d = tmp_path / "plugins"
    d.mkdir()
    (d / "bucle.lua").write_text("function setup(x) while true do end end", encoding="utf-8")
    (d / "bucle_carga.lua").write_text("local i = 0 while true do i = i + 1 end", encoding="utf-8")
    h = PluginHarness(tmp_path)
    errors = h.plugins.autoload()
    assert len(errors) == 2 and all("se detuvo" in e for e in errors)


def test_example_script_plugins_load(tmp_path):
    examples = Path(__file__).resolve().parents[1] / "examples" / "plugins"
    h = PluginHarness(tmp_path)
    files = sorted(examples.glob("*.js")) + (sorted(examples.glob("*.lua")) if lua_available() else [])
    assert files
    for f in files:
        p = h.plugins.load(str(f))
        h.plugins.unload(p.name)


def test_plugin_catalog(tmp_path):
    """Index parsing, sha256 and permission checks, install."""
    import hashlib
    import json
    import threading
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from functools import partial
    from xirc.core.plugin_catalog import CatalogError, fetch_index, install, parse_index
    src = tmp_path / "srv"
    src.mkdir()
    good = 'plugin = {name = "D", version = "1.1", permissions = {"commands"}}\nfunction setup(x) end\n'
    (src / "dados.lua").write_text(good, encoding="utf-8")
    (src / "malo.lua").write_text('plugin = {permissions = {"commands", "send"}}\nfunction setup(x) end\n', encoding="utf-8")
    sha = lambda p: hashlib.sha256((src / p).read_bytes()).hexdigest()  # noqa: E731
    index = {"catalog": 1, "plugins": [
        {"id": "dados", "version": "1.1", "language": "lua", "url": "dados.lua", "sha256": sha("dados.lua"),
         "permissions": ["commands"]},
        {"id": "malo", "language": "lua", "url": "malo.lua", "sha256": sha("malo.lua"), "permissions": ["commands"]},
        {"id": "otro", "language": "lua", "url": "dados.lua", "sha256": "0" * 64, "permissions": ["commands"]},
        {"id": "futuro", "language": "lua", "url": "x.lua", "sha256": "0" * 64, "api": 99}]}
    (src / "index.json").write_text(json.dumps(index), encoding="utf-8")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(src)))
    srv.RequestHandlerClass.log_message = lambda *a: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        entries = {e.id: e for e in fetch_index(f"http://127.0.0.1:{srv.server_port}/index.json")}
        assert set(entries) == {"dados", "malo", "otro"}          # api 99 is not offered
        dest = install(entries["dados"], tmp_path / "plugins")
        assert dest.read_text(encoding="utf-8") == good
        with pytest.raises(CatalogError, match="permisos"):
            install(entries["malo"], tmp_path / "plugins")
        with pytest.raises(CatalogError, match="sha256"):
            install(entries["otro"], tmp_path / "plugins")
        assert not (tmp_path / "plugins" / "malo.lua").exists()
    finally:
        srv.shutdown()
    for bad in ('{"plugins": [{"id": "../x", "url": "u", "sha256": "' + "0" * 64 + '"}]}',
                '{"plugins": [{"id": "x", "url": "u", "sha256": "z"}]}', "no json"):
        with pytest.raises(CatalogError):
            parse_index(bad.encode())
    with pytest.raises(CatalogError):
        fetch_index("http://example.org/index.json")


def test_bundled_catalog_is_valid():
    import hashlib
    import json
    root = Path(__file__).resolve().parents[1] / "plugins-catalog"
    from xirc.core.plugin_catalog import declared_permissions, parse_index
    entries = parse_index((root / "index.json").read_bytes())
    assert len(entries) == len([p for p in root.iterdir() if p.suffix in (".py", ".lua", ".js")])
    for e in entries:
        f = root / e.file
        assert hashlib.sha256(f.read_bytes()).hexdigest() == e.sha256, f"regenera index.json ({e.file})"
        assert sorted(declared_permissions(f)) == sorted(e.permissions)


def test_plugin_updates_are_found_and_new_permissions_wait(tmp_path):
    """A newer version in the catalog is an update; it is automatic only without new permissions."""
    from xirc.core.plugin_catalog import CatalogEntry, updates_for, version_key
    assert version_key("1.10") > version_key("1.9") and version_key("2") > version_key("1.9.9")
    old = tmp_path / "dados.lua"
    old.write_text('plugin = {permissions = {"commands", "send"}}\nfunction setup(x) end\n', encoding="utf-8")

    def entry(pid, version, perms):
        return CatalogEntry(id=pid, name=pid.capitalize(), version=version, description="", author="",
                            language="lua", file=pid + ".lua", url="https://example.org/" + pid + ".lua",
                            sha256="0" * 64, permissions=perms)
    entries = [entry("dados", "1.2", ["commands"]), entry("eco", "2.0", ["commands", "server"]),
               entry("igual", "1.0", ["commands"]), entry("viejo", "0.9", ["commands"])]
    eco = tmp_path / "eco.lua"
    eco.write_text('plugin = {permissions = {"commands"}}\nfunction setup(x) end\n', encoding="utf-8")
    ups = {u.entry.id: u for u in updates_for(entries, {"dados": ("1.1", old), "eco": ("1.0", eco),
                                                          "igual": ("1.0", old), "viejo": ("1.0", old)})}
    assert set(ups) == {"dados", "eco"}                 # same or older version in the catalog: nothing to do
    assert ups["dados"].automatic and ups["dados"].installed == "1.1"
    assert not ups["eco"].automatic                     # it asks for "server": you decide
