"""Minimal SOCKS5 and HTTP CONNECT proxies for tests (relay to a local target)."""
import asyncio
import base64
import struct


async def _relay(r1, w1, r2, w2):
    async def pipe(r, w):
        try:
            while True:
                d = await r.read(65536)
                if not d:
                    break
                w.write(d)
                await w.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            try:
                w.close()
            except Exception:
                pass
    await asyncio.gather(pipe(r1, w2), pipe(r2, w1))


class FakeSocks5:
    def __init__(self, username: str = "", password: str = ""):
        self.username, self.password = username, password
        self.requests: list[tuple[str, int]] = []
        self.port = 0

    async def start(self):
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def stop(self):
        self.server.close()

    async def _handle(self, r, w):
        try:
            ver, n = await r.readexactly(2)
            methods = await r.readexactly(n)
            if self.username:
                if 2 not in methods:
                    w.write(b"\x05\xff")
                    return w.close()
                w.write(b"\x05\x02")
                await r.readexactly(1)
                u = await r.readexactly((await r.readexactly(1))[0])
                p = await r.readexactly((await r.readexactly(1))[0])
                ok = u.decode() == self.username and p.decode() == self.password
                w.write(b"\x01" + (b"\x00" if ok else b"\x01"))
                if not ok:
                    return w.close()
            else:
                w.write(b"\x05\x00")
            _v, cmd, _r, atyp = await r.readexactly(4)
            if atyp == 3:
                host = (await r.readexactly((await r.readexactly(1))[0])).decode()
            elif atyp == 1:
                host = ".".join(str(b) for b in await r.readexactly(4))
            else:
                raise ValueError("atyp")
            (port,) = struct.unpack(">H", await r.readexactly(2))
            self.requests.append((host, port))
            target = "127.0.0.1" if host == "localhost" else host
            try:
                tr, tw = await asyncio.open_connection(target, port)
            except OSError:
                w.write(b"\x05\x05\x00\x01" + bytes(6))
                return w.close()
            w.write(b"\x05\x00\x00\x01" + bytes(4) + struct.pack(">H", 0))
            await w.drain()
            await _relay(r, w, tr, tw)
        except (asyncio.IncompleteReadError, ConnectionError):
            w.close()


class FakeHttpProxy:
    def __init__(self, username: str = "", password: str = ""):
        self.username, self.password = username, password
        self.requests: list[str] = []
        self.port = 0

    async def start(self):
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def stop(self):
        self.server.close()

    async def _handle(self, r, w):
        head = await r.readuntil(b"\r\n\r\n")
        lines = head.decode().split("\r\n")
        self.requests.append(lines[0])
        if self.username:
            want = "Basic " + base64.b64encode(f"{self.username}:{self.password}".encode()).decode()
            if f"Proxy-Authorization: {want}" not in lines:
                w.write(b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n")
                await w.drain()
                return w.close()
        target = lines[0].split()[1]
        host, _, port = target.rpartition(":")
        host = "127.0.0.1" if host == "localhost" else host
        tr, tw = await asyncio.open_connection(host, int(port))
        w.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await w.drain()
        await _relay(r, w, tr, tw)
