"""Load test: many networks and channels, a channel with thousands of users, a burst of messages.

    QT_QPA_PLATFORM=offscreen python scripts/loadtest.py [--networks 50] [--channels 10] [--users 5000]
                                                         [--messages 3000] [--check]

Runs the real Manager and main window against local fake IRC servers (no internet needed) and
prints: time to connect and join everything, memory, time to open the big channel, message
throughput and the longest pause of the interface. --check fails (exit 1) when a limit is exceeded.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import random
import resource
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

LIMITS = {"join_s": 90.0, "rss_mb": 1500.0, "open_big_s": 3.0, "msgs_per_s": 150.0, "max_pause_ms": 1500.0}


def rss_mb() -> float:
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
    except OSError:
        pass
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return r / (1024 * 1024) if sys.platform == "darwin" else r / 1024


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--networks", type=int, default=50)
    ap.add_argument("--channels", type=int, default=10)
    ap.add_argument("--users", type=int, default=5000)
    ap.add_argument("--messages", type=int, default=3000)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    from PySide6.QtCore import QCoreApplication, Qt, QTimer
    from PySide6.QtWidgets import QApplication
    from fake_server import FakeServer
    from xirc.config.paths import Paths
    from xirc.config.secrets import SecretStore
    from xirc.config.settings import ConfigStore, NetworkConfig, ServerEntry
    from xirc.core.events import ConnState
    from xirc.core.manager import Manager
    from xirc.ui.main_window import Bridge, MainWindow

    app = QApplication.instance() or QApplication([])
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()

    def run(coro, timeout=10):
        return asyncio.run_coroutine_threadsafe(coro, loop).result(timeout)
    caps = {"multi-prefix": "", "server-time": "", "message-tags": "", "batch": ""}
    servers = [run(FakeServer(caps=caps, big_channels={"#big": a.users} if i == 0 else None).start())
               for i in range(a.networks)]
    tmp = Path(tempfile.mkdtemp(prefix="xirc-load-"))
    paths = Paths.portable(tmp)
    paths.ensure()
    store = ConfigStore(paths.config)
    cfg = store.load()
    cfg.preferences.tray_icon = False
    cfg.preferences.check_updates = False
    cfg.preferences.flood_burst = 1000
    chans = [f"#c{j}" for j in range(a.channels)]
    cfg.networks = []
    for i, s in enumerate(servers):
        cfg.networks.append(NetworkConfig(name=f"Red{i}", servers=[ServerEntry("127.0.0.1", s.port, False)],
                                          nick="carga", reconnect=False, autoconnect=True,
                                          autojoin=chans + (["#big"] if i == 0 else [])))
    bridge = Bridge()
    manager = Manager(cfg, store, SecretStore(use_keyring=False), bridge.event.emit, paths.logs,
                      paths.data / "sts.json", data_dir=paths.data, script_dir=paths.config / "scripts")
    win = MainWindow(manager, paths, app)
    bridge.event.connect(win.on_event, Qt.QueuedConnection)
    base_rss = rss_mb()

    # interface responsiveness: a 10 ms timer; the longest gap between ticks is the worst freeze
    gaps = {"last": time.perf_counter(), "max": 0.0}

    def tick():
        now = time.perf_counter()
        gaps["max"] = max(gaps["max"], now - gaps["last"])
        gaps["last"] = now
    t = QTimer()
    t.timeout.connect(tick)
    t.start(10)

    def wait(pred, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            if pred():
                return True
            time.sleep(0.005)
        return False

    results: dict[str, float] = {}
    start = time.perf_counter()
    manager.start()
    win.show()
    for n in cfg.networks:
        win.connect_network(n.id)
    total = a.networks * a.channels + 1
    ok = wait(lambda: sum(1 for b in win.buffers.values() if b.users) >= total, LIMITS["join_s"] * 2)
    results["join_s"] = time.perf_counter() - start
    connected = sum(1 for n in cfg.networks if win.net_state.get(n.id, {}).get("state") == ConnState.CONNECTED)
    print(f"Redes conectadas: {connected}/{a.networks}; canales con lista de usuarios: "
          f"{sum(1 for b in win.buffers.values() if b.users)}/{total}" + ("" if ok else "  (¡incompleto!)"))
    print(f"Tiempo hasta conectar y entrar en todo: {results['join_s']:.1f} s")

    big = win.buffers.get((cfg.networks[0].id, "#big"))
    wait(lambda: big is not None and len(big.users) >= a.users, 30)
    t0 = time.perf_counter()
    win.select_buffer(cfg.networks[0].id, "#big")
    QCoreApplication.processEvents()
    results["open_big_s"] = time.perf_counter() - t0
    print(f"Abrir el canal de {len(big.users) if big else 0} usuarios (lista incluida): {results['open_big_s']:.2f} s")

    gaps["max"], gaps["last"] = 0.0, time.perf_counter()
    rnd = random.Random(1)
    t0 = time.perf_counter()
    lines = []
    for k in range(a.messages):
        i = rnd.randrange(a.networks)
        lines.append((i, f":user{k % 300}!u@h PRIVMSG {rnd.choice(chans)} :mensaje {k} con un enlace https://xbnc.org"))
    async def burst():                     # the servers send it; the interface thread only receives
        for i, line in lines:
            await servers[i].send(line)
    asyncio.run_coroutine_threadsafe(burst(), loop)

    def received():
        return sum(1 for b in win.buffers.values() for r in b.records if r.text.startswith("mensaje "))
    wait(lambda: received() >= a.messages, 120)
    dt = time.perf_counter() - t0
    results["msgs_per_s"] = received() / dt
    results["max_pause_ms"] = gaps["max"] * 1000
    results["rss_mb"] = rss_mb()
    print(f"Mensajes procesados y mostrados: {received()}/{a.messages} en {dt:.1f} s "
          f"({results['msgs_per_s']:.0f}/s)")
    print(f"Pausa más larga de la interfaz durante la ráfaga: {results['max_pause_ms']:.0f} ms")
    print(f"Memoria: {results['rss_mb']:.0f} MB (al arrancar {base_rss:.0f} MB)")
    manager.shutdown("bye")
    win._quitting = True
    win.close()
    for s in servers:
        run(s.stop())
    if a.check:
        bad = [k for k, lim in LIMITS.items()
               if (results[k] < lim if k == "msgs_per_s" else results[k] > lim)]
        if bad or not ok:
            print("LÍMITES SUPERADOS:", ", ".join(f"{k}={results[k]:.1f} (límite {LIMITS[k]})" for k in bad))
            return 1
        print("Todos los límites se cumplen.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
