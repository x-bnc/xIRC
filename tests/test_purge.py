"""`xirc --purge` removes the settings, history, logs and every saved secret, and only after confirming."""
from __future__ import annotations

from xirc import app
from xirc.config.paths import Paths
from xirc.config.secrets import SecretStore
from xirc.config.settings import ConfigStore, NetworkConfig, ServerEntry
from xirc.core.purge import purge, secret_owners


def _profile(tmp_path):
    paths = Paths.portable(tmp_path)
    paths.ensure()
    store = ConfigStore(paths.config)
    cfg = store.load()
    net = NetworkConfig(name="Example", servers=[ServerEntry("irc.example.net", 6697, True)], nick="alice")
    net.fish_targets = ["#Secret"]
    cfg.networks = [net]
    cfg.preferences.upload_services = [{"name": "myhost"}]
    store.save(cfg)
    (paths.logs / "chat.log").write_text("hola", encoding="utf-8")
    return paths, cfg, net


def test_purge_deletes_secrets_and_folders(tmp_path):
    paths, cfg, net = _profile(tmp_path)
    secrets = SecretStore(use_keyring=False)
    secrets.set(net.id, "server_password", "s3cret-pass")
    secrets.set(f"fish:{net.id}:#secret", "fish_key", "cbc:abcdefgh")
    secrets.set("upload:myhost", "upload_token", "tok")
    assert set(secret_owners(cfg)) == {net.id, f"fish:{net.id}:#secret", "upload:myhost"}
    asked, removed = purge(paths, cfg, secrets)
    assert asked == 3
    assert secrets.get(net.id, "server_password") is None and secrets.get("upload:myhost", "upload_token") is None
    assert not paths.config.exists() and not paths.data.exists()


def test_purge_command_asks_first(tmp_path, monkeypatch, capsys):
    paths, _cfg, _net = _profile(tmp_path)
    monkeypatch.setattr("builtins.input", lambda _prompt: "no")
    assert app.main(["--purge", "--portable", str(tmp_path), "--no-keyring"]) == 1
    assert paths.config.exists() and "Nothing was deleted" in capsys.readouterr().out
    assert app.main(["--purge", "--yes", "--portable", str(tmp_path), "--no-keyring"]) == 0
    assert not paths.config.exists() and not paths.data.exists()


def test_purge_keeps_the_environment_it_runs_from(tmp_path, monkeypatch):
    """install.sh and install.ps1 put the program's environment in the same folder as the data."""
    paths, cfg, _net = _profile(tmp_path)
    venv = paths.data / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").write_text("", encoding="utf-8")
    monkeypatch.setattr("sys.prefix", str(venv))
    purge(paths, cfg, SecretStore(use_keyring=False))
    assert (venv / "bin" / "python").exists()
    assert not paths.logs.exists() and not paths.config.exists()
    assert [p.name for p in paths.data.iterdir()] == ["venv"]


def test_portable_edition_keeps_its_data_next_to_it(tmp_path, monkeypatch):
    """The Windows portable .zip: a portable.txt next to xirc.exe keeps everything in its xirc-data folder."""
    import sys
    from xirc.config import paths as paths_mod
    exe = tmp_path / "xIRC" / "xirc.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.delenv("XIRC_HOME", raising=False)
    assert paths_mod.portable_root() is None                      # no marker: the user's profile
    (exe.parent / "portable.txt").write_text("portable", encoding="utf-8")
    p = paths_mod.Paths.default()
    assert p.config == exe.parent / "xirc-data" / "config" and p.data == exe.parent / "xirc-data" / "data"


def test_purge_also_deletes_the_xbnc_panel_tokens(tmp_path):
    from xirc.core.xbnc import panel_token_owner
    paths, cfg, net = _profile(tmp_path)
    bnc = NetworkConfig(name="ExampleNet (xBNC)", kind="xbnc", bnc_user="Alice", bnc_network="ExampleNet",
                        bnc_device="xirc", servers=[ServerEntry("BNC.example.com", 6697, True)])
    cfg.networks.append(bnc)
    secrets = SecretStore(use_keyring=False)
    owner = panel_token_owner("bnc.example.com", "alice")
    assert owner == "xbnc:alice@bnc.example.com"
    secrets.set(owner, "panel_token", "xbnc_" + "A" * 43)
    assert owner in secret_owners(cfg)
    purge(paths, cfg, secrets)
    assert secrets.get(owner, "panel_token") is None
