"""A scriptable fake IRC server used by the integration tests."""
from __future__ import annotations

import asyncio
import base64
import ssl
from dataclasses import dataclass, field

from xirc.protocol.message import Message


@dataclass
class Client:
    reader: asyncio.StreamReader
    writer: asyncio.StreamWriter
    nick: str = "*"
    user: str = ""
    registered: bool = False
    cap_negotiating: bool = False
    caps: set = field(default_factory=set)
    sasl_mech: str | None = None
    password: str = ""
    bound: str = ""
    xbnc_network: str = ""      # network chosen at login (xbnc_accounts mode)
    xbnc_client: str = ""       # device name given at login
    xbnc_control: bool = False  # soju.im/bouncer-networks control connection


class FakeServer:
    def __init__(self, *, caps: dict[str, str] | None = None, sasl_user: str = "alice",
                 sasl_password: str = "secret", nicks_in_use: set[str] | None = None,
                 isupport: str = "PREFIX=(qaohv)~&@%+ CHANTYPES=# CHANMODES=beI,k,l,imnpst NETWORK=FakeNet CASEMAPPING=rfc1459 MONITOR=100",
                 ssl_context: ssl.SSLContext | None = None, host: str = "127.0.0.1",
                 fragment: bool = False, cap_multiline: bool = False, accept_external: bool = False,
                 bnc_networks: dict[str, str] | None = None, history_targets: list[str] | None = None,
                 big_channels: dict[str, int] | None = None,
                 xbnc_accounts: dict[str, tuple[str, list[str]]] | None = None):
        self.caps = caps            # None => server does not understand CAP
        self.join_topic = "Welcome to {channel}"   # the topic sent when someone joins (screenshots translate it)
        self.metadata_sets: list[tuple[str, str, str]] = []     # (nick, key, value) of METADATA SET
        self.sasl_user = sasl_user
        self.sasl_password = sasl_password
        self.nicks_in_use = {n.lower() for n in (nicks_in_use or set())}
        self.isupport = isupport
        self.ssl_context = ssl_context
        self.host = host
        self.fragment = fragment
        self.cap_multiline = cap_multiline
        self.accept_external = accept_external
        self.bnc_networks = bnc_networks or {}
        self.history_targets = history_targets or []
        self.big_channels = {k.lower(): v for k, v in (big_channels or {}).items()}   # channel -> extra users
        # Behave like xBNC's login (crates/xbncd/src/downstream.rs::finish): user -> (password, networks)
        self.xbnc_accounts = xbnc_accounts
        self.received: list[str] = []
        self.clients: list[Client] = []
        self.channels: dict[str, set[str]] = {}
        self.port = 0
        self._server: asyncio.base_events.Server | None = None
        self._new_line = asyncio.Event()
        self.connections = 0

    async def start(self) -> "FakeServer":
        self._server = await asyncio.start_server(self._handle, self.host, 0, ssl=self.ssl_context)
        if not self._server.sockets:
            self._server.close()
            raise OSError("no se pudo abrir el socket de escucha")
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def stop(self) -> None:
        for c in self.clients:
            c.writer.close()
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    # -------------------------------------------------------------- utils
    @property
    def client(self) -> Client:
        return self.clients[-1]

    async def send(self, line: str, client: Client | None = None) -> None:
        c = client or self.client
        data = (line + "\r\n").encode("utf-8")
        if self.fragment:
            for i in range(0, len(data), 7):
                c.writer.write(data[i:i + 7])
                await c.writer.drain()
                await asyncio.sleep(0)
        else:
            c.writer.write(data)
            await c.writer.drain()

    async def send_raw_bytes(self, data: bytes) -> None:
        self.client.writer.write(data)
        await self.client.writer.drain()

    async def drop(self) -> None:
        c = self.client
        c.writer.close()

    async def wait_for(self, prefix: str, timeout: float = 5.0) -> str:
        async def _w() -> str:
            idx = 0
            while True:
                for line in self.received[idx:]:
                    if line.startswith(prefix):
                        return line
                idx = len(self.received)
                self._new_line.clear()
                await self._new_line.wait()
        return await asyncio.wait_for(_w(), timeout)

    def count(self, prefix: str) -> int:
        return sum(1 for l in self.received if l.startswith(prefix))

    # ------------------------------------------------------------ handler
    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        c = Client(reader, writer)
        self.clients.append(c)
        self.connections += 1
        try:
            while True:
                raw = await reader.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                self.received.append(line)
                self._new_line.set()
                await self._process(c, Message.parse(line))
        except (ConnectionError, ssl.SSLError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    @staticmethod
    def parse_xbnc_login(s: str) -> tuple[str, str, str]:
        """Same rules as xBNC's auth::parse_login: user, /network and @client in any order."""
        import re
        user = re.split(r"[/@]", s, maxsplit=1)[0]
        network = client = ""
        for sep, value in re.findall(r"([/@])([^/@]*)", s[len(user):]):
            if value:
                if sep == "/":
                    network = value
                else:
                    client = value
        return user, network, client

    async def _xbnc_login(self, c: Client) -> bool:
        async def refuse(text: str, numeric: str | None = "464") -> bool:
            await self.send(f":fake.server NOTICE {c.nick} :{text}", c)
            if numeric:
                await self.send(f":fake.server {numeric} {c.nick} :{text}", c)
            await self.send(f"ERROR :{text}", c)
            c.writer.close()
            return False
        if not c.password:
            return await refuse("You need to send your password.")
        login, sep, pw = c.password.partition(":")
        if not sep or not login:
            login, pw = c.user, c.password
        user, network, client = self.parse_xbnc_login(login)
        account = self.xbnc_accounts.get(user)
        if pw.strip("<>\"'").lower() in ("your_password", "password"):
            return await refuse(f'"{pw}" is the example: write your password after the colon.')
        if not account or account[0] != pw:
            return await refuse(f'Wrong user or password (user "{user}").')
        nets = account[1]
        c.xbnc_client = client
        if c.bound:
            if c.bound not in {str(i + 1) for i in range(len(nets))}:
                await self.send(f":fake.server FAIL BOUNCER INVALID_NETID BIND {c.bound} :Unknown network", c)
                return await refuse("Unknown network", None)
            c.xbnc_network = nets[int(c.bound) - 1]
            return True
        if not network and "soju.im/bouncer-networks" in c.caps:
            c.xbnc_control = True
            return True
        if network:
            found = next((n for n in nets if n.lower() == network.lower()), None)
            if not found:
                return await refuse(f'There is no network called "{network}" in your account. '
                                    f'Your networks: {", ".join(nets)}', None)
        elif len(nets) == 1:
            found = nets[0]
        else:
            return await refuse(f"Say which network to use in the server password: {', '.join(nets)}. "
                                f"Example: {user}/{nets[0]}@hexchat", None)
        c.xbnc_network = found
        return True

    async def _welcome(self, c: Client) -> None:
        if c.registered:
            return
        if self.xbnc_accounts is not None and not await self._xbnc_login(c):
            return
        c.registered = True
        await self.send(f":fake.server 001 {c.nick} :Welcome to FakeNet {c.nick}", c)
        await self.send(f":fake.server 002 {c.nick} :Your host is fake.server", c)
        await self.send(f":fake.server 005 {c.nick} {self.isupport} :are supported by this server", c)
        await self.send(f":fake.server 375 {c.nick} :- MOTD -", c)
        await self.send(f":fake.server 372 {c.nick} :- Hola ñandú 🚀", c)
        await self.send(f":fake.server 372 {c.nick} :-  __  __ _ ___  ___", c)       # figlet, as many servers use
        await self.send(f":fake.server 372 {c.nick} :-  \\ \\/ /| | _ \\/ __|", c)
        await self.send(f":fake.server 376 {c.nick} :End of MOTD", c)

    async def _process(self, c: Client, m: Message) -> None:
        cmd = m.command
        if cmd == "CAP":
            if self.caps is None:
                await self.send(f":fake.server 421 {c.nick} CAP :Unknown command", c)
                return
            sub = m.param(0).upper()
            if sub == "LS":
                c.cap_negotiating = True
                items = [k if not v else f"{k}={v}" for k, v in self.caps.items()]
                if self.cap_multiline and len(items) > 1:
                    half = len(items) // 2
                    await self.send(f":fake.server CAP * LS * :{' '.join(items[:half])}", c)
                    await self.send(f":fake.server CAP * LS :{' '.join(items[half:])}", c)
                else:
                    await self.send(f":fake.server CAP * LS :{' '.join(items)}", c)
            elif sub == "REQ":
                req = m.param(1).split()
                if all(r.lstrip("-") in self.caps for r in req):
                    c.caps.update(r for r in req if not r.startswith("-"))
                    await self.send(f":fake.server CAP {c.nick} ACK :{m.param(1)}", c)
                else:
                    await self.send(f":fake.server CAP {c.nick} NAK :{m.param(1)}", c)
            elif sub == "END":
                c.cap_negotiating = False
                if c.nick != "*" and c.user:
                    await self._welcome(c)
            return
        if cmd == "AUTHENTICATE":
            arg = m.param(0)
            if c.sasl_mech is None:
                c.sasl_mech = arg.upper()
                await self.send("AUTHENTICATE +", c)
                return
            if arg == "*":
                await self.send(f":fake.server 906 {c.nick} :SASL authentication aborted", c)
                return
            ok = False
            if c.sasl_mech == "PLAIN":
                try:
                    authz, authc, pw = base64.b64decode(arg).decode().split("\0")
                    ok = authc == self.sasl_user and pw == self.sasl_password
                except Exception:
                    ok = False
            elif c.sasl_mech == "EXTERNAL":
                ok = self.accept_external and arg == "+"
            if ok:
                await self.send(f":fake.server 900 {c.nick} {c.nick}!u@h {self.sasl_user} :You are now logged in", c)
                await self.send(f":fake.server 903 {c.nick} :SASL authentication successful", c)
            else:
                await self.send(f":fake.server 904 {c.nick} :SASL authentication failed", c)
            c.sasl_mech = None
            return
        if cmd == "PASS":
            c.password = m.param(0)
            return
        if cmd == "BOUNCER":
            sub = m.param(0).upper()
            if sub == "LISTNETWORKS":
                await self.send(":fake.server BATCH +bn soju.im/bouncer-networks", c)
                for nid, attrs in self.bnc_networks.items():
                    await self.send(f"@batch=bn :fake.server BOUNCER NETWORK {nid} {attrs}", c)
                await self.send(":fake.server BATCH -bn", c)
            elif sub == "BIND":
                c.bound = m.param(1)
            elif sub == "ADDNETWORK":
                nid = str(len(self.bnc_networks) + 1)
                self.bnc_networks[nid] = m.param(1)
                await self.send(f":fake.server BOUNCER ADDNETWORK {nid}", c)
                await self.send(f":fake.server BOUNCER NETWORK {nid} {m.param(1)}", c)
            return
        if cmd == "MARKREAD":
            if len(m.params) > 1:
                await self.send(f":fake.server MARKREAD {m.param(0)} {m.param(1)}", c)
            return
        if cmd == "CHATHISTORY" and m.param(0).upper() == "TARGETS":
            await self.send(":fake.server BATCH +ht draft/chathistory-targets", c)
            for t in self.history_targets:
                await self.send(f"@batch=ht :fake.server CHATHISTORY TARGETS {t} 2026-01-01T00:00:00.000Z", c)
            await self.send(":fake.server BATCH -ht", c)
            return
        if cmd == "NICK":
            new = m.param(0)
            if new.lower() in self.nicks_in_use:
                await self.send(f":fake.server 433 {c.nick} {new} :Nickname is already in use", c)
                return
            old = c.nick
            c.nick = new
            if c.registered:
                await self.send(f":{old}!u@host NICK {new}", c)
            elif c.user and (self.caps is None or not c.cap_negotiating):
                await self._welcome(c)
            return
        if cmd == "USER":
            c.user = m.param(0)
            if c.nick != "*" and (self.caps is None or not c.cap_negotiating):
                await self._welcome(c)
            return
        if cmd == "PING":
            await self.send(f":fake.server PONG fake.server :{m.param(0)}", c)
            return
        if cmd == "JOIN":
            for ch in m.param(0).split(","):
                members = self.channels.setdefault(ch.lower(), set())
                members.add(c.nick)
                ext = " * :Real Name" if "extended-join" in c.caps else ""
                await self.send(f":{c.nick}!u@host JOIN {ch}{ext}", c)
                await self.send(f":fake.server 332 {c.nick} {ch} :{self.join_topic.format(channel=ch)}", c)
                names = " ".join(["@op", "+voiced", "%half", "plain", c.nick])
                await self.send(f":fake.server 353 {c.nick} = {ch} :{names}", c)
                extra = self.big_channels.get(ch.lower(), 0)
                for start in range(0, extra, 50):
                    chunk = " ".join(("+" if i % 20 == 0 else "") + f"user{i}" for i in range(start, min(extra, start + 50)))
                    await self.send(f":fake.server 353 {c.nick} = {ch} :{chunk}", c)
                await self.send(f":fake.server 366 {c.nick} {ch} :End of /NAMES list.", c)
            return
        if cmd in ("PRIVMSG", "NOTICE"):
            if "echo-message" in c.caps:
                tags = "@time=2026-01-01T12:00:00.000Z " if "server-time" in c.caps else ""
                await self.send(f"{tags}:{c.nick}!u@host {cmd} {m.param(0)} :{m.param(1)}", c)
            return
        if cmd == "METADATA" and "draft/metadata-2" in c.caps:     # IRCv3 metadata (profile pictures)
            target, sub = m.param(0), m.param(1).upper()
            if sub == "SUB":
                await self.send(f":fake.server 770 {c.nick} {' '.join(m.params[2:])}", c)
            elif sub == "SET":
                self.metadata_sets.append((c.nick, m.param(2), m.param(3) if len(m.params) > 3 else ""))
                if len(m.params) > 3:
                    await self.send(f":fake.server 761 {c.nick} * {m.param(2)} * :{m.param(3)}", c)
                else:
                    await self.send(f":fake.server 766 {c.nick} * {m.param(2)} :key not set", c)
            return
        if cmd == "QUIT":
            await self.send(f"ERROR :Closing Link: {c.nick} (Quit: {m.param(0)})", c)
            c.writer.close()
            return
