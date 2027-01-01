"""The state of an xBNC account read from its panel with a read-only API token (GET /api/v1/dashboard)."""
from __future__ import annotations

import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from xirc.core import xbnc

trustme = pytest.importorskip("trustme")
TOKEN = "xbnc_" + "A" * 43
DASHBOARD = {"version": "1.1.12", "uptime_seconds": 93784, "networks_connected": 1, "networks": [
    {"name": "ExampleNet", "state": "connected", "nick": "alice", "channels": 4, "clients": 2, "last_error": None},
    {"name": "SecondNet", "state": "disconnected", "nick": "alice", "channels": 0, "clients": 0,
     "last_error": "Connection refused"}]}


@pytest.fixture
def panel():
    ca = trustme.CA()
    cert = ca.issue_cert("127.0.0.1")
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen.append((self.path, self.headers.get("Authorization")))
            if self.headers.get("Authorization") != "Bearer " + TOKEN:
                self.send_response(401)
                self.end_headers()
                return
            body = json.dumps(DASHBOARD).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    cert.configure_cert(ctx)
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    client = ssl.create_default_context()
    ca.configure_trust(client)
    yield f"https://127.0.0.1:{httpd.server_port}/", client, seen
    httpd.shutdown()


def test_reads_the_account_state(panel):
    url, ctx, seen = panel
    st = xbnc.panel_status(url, TOKEN, context=ctx)
    assert st.version == "1.1.12" and st.uptime_seconds == 93784
    assert [n.name for n in st.networks] == ["ExampleNet", "SecondNet"]
    assert st.networks[0].clients == 2 and st.networks[1].last_error == "Connection refused"
    assert seen == [("/api/v1/dashboard", "Bearer " + TOKEN)]


def test_refuses_what_is_not_safe_or_valid(panel):
    url, ctx, _seen = panel
    with pytest.raises(xbnc.PanelError, match="token"):
        xbnc.panel_status(url, "xbnc_" + "B" * 43, context=ctx)          # the panel says 401
    with pytest.raises(xbnc.PanelError, match="formato"):
        xbnc.panel_status(url, "not-a-token", context=ctx)
    with pytest.raises(xbnc.PanelError, match="https"):
        xbnc.panel_status(url.replace("https", "http"), TOKEN, context=ctx)
    with pytest.raises(xbnc.PanelError, match="certificado"):
        xbnc.panel_status(url, TOKEN)                                      # not trusted by the system


def test_a_self_signed_panel_needs_the_fingerprint_the_user_trusted(panel):
    """Like the IRC connection: an xBNC with its own certificate works with the fingerprint you trusted, and the
    token is never sent to a server that shows another certificate."""
    import socket
    from xirc.core.certs import fingerprint
    url, _ctx, seen = panel
    host, port = "127.0.0.1", int(url.rsplit(":", 1)[1].strip("/"))
    raw = ssl.create_default_context()
    raw.check_hostname, raw.verify_mode = False, ssl.CERT_NONE
    with socket.create_connection((host, port)) as s, raw.wrap_socket(s) as tls:
        fp = fingerprint(tls.getpeercert(binary_form=True))
    seen.clear()
    with pytest.raises(xbnc.PanelError, match="certificado"):
        xbnc.panel_status(url, TOKEN, pinned=["AA:" * 31 + "AA"])        # another certificate
    assert seen == []                                                        # the token did not leave
    st = xbnc.panel_status(url, TOKEN, pinned=[fp])
    assert st.version == "1.1.12" and seen == [("/api/v1/dashboard", "Bearer " + TOKEN)]
