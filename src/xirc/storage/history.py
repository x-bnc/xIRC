"""Conversation history in SQLite with full-text search (FTS5).

One database per profile (``history.sqlite3``). Messages that carry an IRCv3
``msgid`` are stored only once, so history replayed by xBNC or by the server
never creates duplicates. Each thread gets its own connection (WAL mode), so
the network thread writes while the interface searches.

Optional encryption at rest: the text and nick of every message are encrypted with
AES-256-GCM, using a key derived (scrypt) from the xIRC lock password and bound to its
conversation. Network and channel names and the dates stay readable so the history can be
organised; the full-text index is removed (it would contain the words in clear) and the
search decrypts and compares instead.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os
import unicodedata
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from ..i18n import _

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    network TEXT NOT NULL,
    network_name TEXT NOT NULL,
    buffer TEXT NOT NULL,
    buffer_name TEXT NOT NULL,
    ts REAL NOT NULL,
    kind TEXT NOT NULL,
    nick TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    self INTEGER NOT NULL DEFAULT 0,
    highlight INTEGER NOT NULL DEFAULT 0,
    msgid TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_messages_buffer ON messages(network, buffer, ts);
CREATE INDEX IF NOT EXISTS idx_messages_ts ON messages(ts);
CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_msgid ON messages(network, buffer, msgid) WHERE msgid <> '';
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

FTS = """
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    text, nick, content='messages', content_rowid='id', tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
    INSERT INTO messages_fts(rowid, text, nick) VALUES (new.id, new.text, new.nick);
END;
CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, text, nick) VALUES ('delete', old.id, old.text, old.nick);
END;
"""

DROP_FTS = """
DROP TRIGGER IF EXISTS messages_ai;
DROP TRIGGER IF EXISTS messages_ad;
DROP TABLE IF EXISTS messages_fts;
"""
ENC_PREFIX = "e1:"
SEARCH_SCAN_LIMIT = 300_000      # rows decrypted at most per encrypted search


class HistoryLocked(Exception):
    """The history is encrypted and the password has not been given yet."""


def derive_key(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 15, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in t if not unicodedata.combining(c))


STORED_KINDS = {"privmsg", "action", "notice", "join", "part", "quit", "kick", "nick", "mode", "topic", "invite"}


@dataclass(frozen=True)
class StoredMessage:
    id: int
    network: str
    network_name: str
    buffer: str
    buffer_name: str
    time: datetime
    kind: str
    nick: str
    text: str
    self_msg: bool
    highlight: bool
    msgid: str


def _row(r) -> StoredMessage:
    return StoredMessage(r[0], r[1], r[2], r[3], r[4], datetime.fromtimestamp(r[5], tz=timezone.utc), r[6], r[7],
                         r[8], bool(r[9]), bool(r[10]), r[11])


COLS = "id, network, network_name, buffer, buffer_name, ts, kind, nick, text, self, highlight, msgid"


def fts_query(text: str) -> str:
    """Turn user input into a safe FTS5 query: words are prefix matches, "quoted phrases" stay phrases."""
    import re
    terms = []
    for phrase, word in re.findall(r'"([^"]*)"|(\S+)', text):
        if phrase:
            clean = " ".join(re.findall(r"\w+", phrase))
            if clean:
                terms.append(f'"{clean}"')
        else:
            for w in re.findall(r"\w+", word):
                terms.append(f'"{w}"*')
    return " ".join(terms)


class HistoryStore:
    def __init__(self, path: Path | None):
        self.path = path
        self._local = threading.local()
        self._all: list[sqlite3.Connection] = []     # one per thread; close() closes them all
        self._all_lock = threading.Lock()
        self.enabled = path is not None
        self.fts = True
        self._aead = None
        self._pending: list[tuple] = []
        self.encrypted = False
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            con = self._con()
            self.encrypted = self._meta("enc") == "1"
            if self.encrypted:
                self.fts = False
            else:
                try:
                    con.executescript(FTS)
                except sqlite3.OperationalError as exc:
                    self.fts = False
                    log.warning("SQLite sin FTS5 (%s): la búsqueda será más lenta", exc)
            if os.name == "posix":
                for p in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm")):
                    try:
                        os.chmod(p, 0o600)
                    except OSError:
                        pass

    def _con(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            # check_same_thread=False only so that close() can close the connection of a thread that has ended;
            # each thread still uses its own connection
            con = sqlite3.connect(str(self.path), timeout=10, check_same_thread=False)
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            con.executescript(SCHEMA)
            self._local.con = con
            with self._all_lock:
                self._all.append(con)
        return con

    # ------------------------------------------------------------ encryption
    def _meta(self, key: str) -> str | None:
        r = self._con().execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else None

    def _set_meta(self, key: str, value: str | None) -> None:
        if value is None:
            self._con().execute("DELETE FROM meta WHERE key=?", (key,))
        else:
            self._con().execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?,?)", (key, value))

    @property
    def locked(self) -> bool:
        return self.encrypted and self._aead is None

    @staticmethod
    def _aad(network: str, buffer: str) -> bytes:
        return f"{network}\0{buffer}".encode()

    def _enc(self, aead, network: str, buffer: str, value: str) -> str:
        nonce = os.urandom(12)
        return ENC_PREFIX + base64.b64encode(nonce + aead.encrypt(nonce, value.encode(), self._aad(network, buffer))).decode()

    def _dec(self, aead, network: str, buffer: str, value: str) -> str:
        if not value.startswith(ENC_PREFIX):
            return value
        raw = base64.b64decode(value[len(ENC_PREFIX):])
        return aead.decrypt(raw[:12], raw[12:], self._aad(network, buffer)).decode()

    @staticmethod
    def _aead_for(key: bytes):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM(key)

    def unlock(self, password: str) -> bool:
        """Give the password of an encrypted history. False if it is wrong."""
        if not self.encrypted:
            return True
        from cryptography.exceptions import InvalidTag
        aead = self._aead_for(derive_key(password, bytes.fromhex(self._meta("enc_salt") or "")))
        try:
            if self._dec(aead, "", "", self._meta("enc_check") or "") != "xirc":
                return False
        except (InvalidTag, ValueError):
            return False
        self._aead = aead
        pending, self._pending = self._pending, []
        for args in pending:
            self.add(*args)
        return True

    def _rewrite(self, transform) -> None:
        con = self._con()
        rows = con.execute("SELECT id, network, buffer, nick, text FROM messages").fetchall()
        for start in range(0, len(rows), 2000):
            con.executemany("UPDATE messages SET nick=?, text=? WHERE id=?",
                            [(*transform(r[1], r[2], r[3], r[4]), r[0]) for r in rows[start:start + 2000]])

    def _compact(self) -> None:
        con = self._con()
        con.commit()
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.execute("VACUUM")
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def enable_encryption(self, password: str) -> int:
        """Encrypt every stored message; returns how many. The plain-text search index is removed."""
        if self.encrypted:
            raise ValueError(_("El historial ya está cifrado"))
        salt = os.urandom(16)
        aead = self._aead_for(derive_key(password, salt))
        con = self._con()
        con.execute("PRAGMA secure_delete=ON")
        con.executescript(DROP_FTS)
        self._rewrite(lambda n, b, nick, text: (self._enc(aead, n, b, nick), self._enc(aead, n, b, text)))
        self._set_meta("enc_salt", salt.hex())
        self._set_meta("enc_check", self._enc(aead, "", "", "xirc"))
        self._set_meta("enc", "1")
        self._compact()
        self.encrypted, self._aead, self.fts = True, aead, False
        return self.count()

    def disable_encryption(self, password: str) -> None:
        if not self.encrypted:
            return
        if not self.unlock(password):
            raise ValueError(_("Contraseña incorrecta"))
        aead = self._aead
        self._rewrite(lambda n, b, nick, text: (self._dec(aead, n, b, nick), self._dec(aead, n, b, text)))
        for k in ("enc", "enc_salt", "enc_check"):
            self._set_meta(k, None)
        con = self._con()
        try:
            con.executescript(FTS)
            con.execute("INSERT INTO messages_fts(messages_fts) VALUES ('rebuild')")
            self.fts = True
        except sqlite3.OperationalError:
            self.fts = False
        self._compact()
        self.encrypted, self._aead = False, None

    def change_password(self, old: str, new: str) -> None:
        """Re-encrypt with a key from the new lock password."""
        if not self.encrypted:
            return
        if not self.unlock(old):
            raise ValueError(_("Contraseña incorrecta"))
        old_aead = self._aead
        salt = os.urandom(16)
        new_aead = self._aead_for(derive_key(new, salt))
        self._rewrite(lambda n, b, nick, text: (self._enc(new_aead, n, b, self._dec(old_aead, n, b, nick)),
                                                 self._enc(new_aead, n, b, self._dec(old_aead, n, b, text))))
        self._set_meta("enc_salt", salt.hex())
        self._set_meta("enc_check", self._enc(new_aead, "", "", "xirc"))
        self._compact()
        self._aead = new_aead

    def _plain(self, r) -> StoredMessage:
        m = _row(r)
        if not self.encrypted:
            return m
        if self._aead is None:
            raise HistoryLocked()
        from dataclasses import replace
        return replace(m, nick=self._dec(self._aead, m.network, m.buffer, m.nick),
                       text=self._dec(self._aead, m.network, m.buffer, m.text))

    # ------------------------------------------------------------ write
    def add(self, network: str, network_name: str, buffer: str, buffer_name: str, when: datetime, kind: str,
            nick: str, text: str, self_msg: bool = False, highlight: bool = False, msgid: str = "") -> bool:
        if not self.enabled or kind not in STORED_KINDS:
            return False
        if self.encrypted:
            if self._aead is None:
                if len(self._pending) < 5000:     # kept until the password is given
                    self._pending.append((network, network_name, buffer, buffer_name, when, kind, nick, text,
                                          self_msg, highlight, msgid))
                return False
            nick = self._enc(self._aead, network, buffer, nick)
            text = self._enc(self._aead, network, buffer, text)
        try:
            cur = self._con().execute(
                "INSERT OR IGNORE INTO messages(network, network_name, buffer, buffer_name, ts, kind, nick, text, "
                "self, highlight, msgid) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (network, network_name, buffer, buffer_name, when.timestamp(), kind, nick, text, int(self_msg),
                 int(highlight), msgid))
            self._con().commit()
            return cur.rowcount > 0
        except sqlite3.Error as exc:
            log.error("No se pudo guardar en el historial: %s", exc)
            return False

    def has_msgid(self, network: str, buffer: str, msgid: str) -> bool:
        if not self.enabled or not msgid:
            return False
        r = self._con().execute("SELECT 1 FROM messages WHERE network=? AND buffer=? AND msgid=?",
                                (network, buffer, msgid)).fetchone()
        return r is not None

    def delete_buffer(self, network: str, buffer: str) -> int:
        cur = self._con().execute("DELETE FROM messages WHERE network=? AND buffer=?", (network, buffer))
        self._con().commit()
        return cur.rowcount

    def prune(self, older_than_days: int) -> int:
        if older_than_days <= 0:
            return 0
        cutoff = datetime.now(timezone.utc).timestamp() - older_than_days * 86400
        cur = self._con().execute("DELETE FROM messages WHERE ts < ?", (cutoff,))
        self._con().commit()
        return cur.rowcount

    # ------------------------------------------------------------- read
    def tail(self, network: str, buffer: str, limit: int) -> list[StoredMessage]:
        if not self.enabled or limit <= 0:
            return []
        if self.locked:
            return []
        rows = self._con().execute(f"SELECT {COLS} FROM messages WHERE network=? AND buffer=? "  # nosec B608
                                   "ORDER BY ts DESC, id DESC LIMIT ?", (network, buffer, limit)).fetchall()
        return [self._plain(r) for r in reversed(rows)]

    def before(self, network: str, buffer: str, when: datetime, limit: int) -> list[StoredMessage]:
        """Up to *limit* messages older than *when*, oldest first (for scrolling back)."""
        if not self.enabled or self.locked or limit <= 0:
            return []
        rows = self._con().execute(f"SELECT {COLS} FROM messages WHERE network=? AND buffer=? AND ts<? "  # nosec B608
                                   "ORDER BY ts DESC, id DESC LIMIT ?",
                                   (network, buffer, when.timestamp() - 1e-6, limit)).fetchall()
        return [self._plain(r) for r in reversed(rows)]

    def last_time(self, network: str, buffer: str | None = None) -> datetime | None:
        if not self.enabled:
            return None
        if buffer is None:
            r = self._con().execute("SELECT MAX(ts) FROM messages WHERE network=?", (network,)).fetchone()
        else:
            r = self._con().execute("SELECT MAX(ts) FROM messages WHERE network=? AND buffer=?",
                                    (network, buffer)).fetchone()
        return datetime.fromtimestamp(r[0], tz=timezone.utc) if r and r[0] else None

    def search(self, text: str = "", *, network: str | None = None, buffer: str | None = None,
               nick: str | None = None, since: datetime | None = None, until: datetime | None = None,
               mentions_only: bool = False, limit: int = 300) -> list[StoredMessage]:
        if not self.enabled or self.locked:
            return []
        if self.encrypted:
            return self._search_encrypted(text, network, buffer, nick, since, until, mentions_only, limit)
        where, args = [], []
        if text.strip():
            if self.fts:
                q = fts_query(text)
                if q:
                    where.append("id IN (SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?)")
                    args.append(q)
            else:
                where.append("text LIKE ?")
                args.append(f"%{text}%")
        if network:
            where.append("network=?")
            args.append(network)
        if buffer:
            where.append("buffer=?")
            args.append(buffer)
        if nick:
            where.append("lower(nick)=lower(?)")
            args.append(nick)
        if since:
            where.append("ts>=?")
            args.append(since.timestamp())
        if until:
            where.append("ts<=?")
            args.append(until.timestamp())
        if mentions_only:
            where.append("highlight=1")
        # Only constant columns and conditions; every value goes as a parameter.
        cond = " WHERE " + " AND ".join(where) if where else ""
        sql = f"SELECT {COLS} FROM messages{cond} ORDER BY ts DESC LIMIT ?"  # nosec B608
        args.append(limit)
        try:
            return [_row(r) for r in self._con().execute(sql, args).fetchall()]
        except sqlite3.OperationalError as exc:
            log.warning("Búsqueda no válida: %s", exc)
            return []

    def _search_encrypted(self, text, network, buffer, nick, since, until, mentions_only, limit):
        import re
        words = [_norm(w) for w in re.findall(r"\w+", text)]
        where, args = [], []
        for col, val in (("network=?", network), ("buffer=?", buffer)):
            if val:
                where.append(col)
                args.append(val)
        if since:
            where.append("ts>=?")
            args.append(since.timestamp())
        if until:
            where.append("ts<=?")
            args.append(until.timestamp())
        if mentions_only:
            where.append("highlight=1")
        # Only constant columns and conditions; every value goes as a parameter.
        cond = " WHERE " + " AND ".join(where) if where else ""
        sql = f"SELECT {COLS} FROM messages{cond} ORDER BY ts DESC LIMIT ?"  # nosec B608
        out = []
        for r in self._con().execute(sql, (*args, SEARCH_SCAN_LIMIT)):
            m = self._plain(r)
            if nick and m.nick.lower() != nick.lower():
                continue
            if words:
                hay = _norm(m.text + " " + m.nick)
                if not all(w in hay for w in words):
                    continue
            out.append(m)
            if len(out) >= limit:
                break
        return out

    def buffers(self) -> list[tuple[str, str, str, str]]:
        """(network, network_name, buffer, buffer_name) of every stored conversation."""
        if not self.enabled:
            return []
        return self._con().execute("SELECT network, MAX(network_name), buffer, MAX(buffer_name) FROM messages "
                                   "GROUP BY network, buffer ORDER BY 2, 4").fetchall()

    def count(self) -> int:
        return self._con().execute("SELECT COUNT(*) FROM messages").fetchone()[0] if self.enabled else 0

    def export(self, network: str, buffer: str, fmt: str = "txt") -> str:
        rows = self.tail(network, buffer, 10_000_000)
        if fmt == "json":
            import json
            return json.dumps([{"time": m.time.isoformat(), "kind": m.kind, "nick": m.nick, "text": m.text,
                                "msgid": m.msgid} for m in rows], ensure_ascii=False, indent=1)
        lines = []
        for m in rows:
            t = m.time.astimezone().strftime("%Y-%m-%d %H:%M:%S")
            if m.kind == "privmsg":
                lines.append(f"[{t}] <{m.nick}> {m.text}")
            elif m.kind == "action":
                lines.append(f"[{t}] * {m.nick} {m.text}")
            elif m.kind == "notice":
                lines.append(f"[{t}] -{m.nick}- {m.text}")
            else:
                lines.append(f"[{t}] *** {m.text}")
        return "\n".join(lines) + "\n"

    def import_text_logs(self, logger, network_id: str, network_name: str) -> int:
        """One-time import of the plain-text logs written by earlier versions."""
        from .logs import safe_filename
        root = logger.root / safe_filename(network_name)
        if not root.is_dir():
            return 0
        n = 0
        for f in root.glob("*.log"):
            buffer_name = f.stem if f.stem != "server" else ""
            for e in logger.tail(network_name, buffer_name, 10_000_000):
                n += self.add(network_id, network_name, buffer_name.lower(), buffer_name, e.time, e.kind, e.nick, e.text)
        return n

    def close(self) -> None:
        """Close the database in every thread (on Windows an open file cannot be deleted or moved)."""
        with self._all_lock:
            cons, self._all = self._all, []
        for con in cons:
            try:
                con.close()
            except sqlite3.Error:
                pass
        self._local = threading.local()
