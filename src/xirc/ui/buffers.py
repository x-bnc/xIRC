"""Per-buffer UI data (document, unread state, users, topic)."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from PySide6.QtGui import QFont, QTextBlockFormat, QTextCursor, QTextDocument

from ..core.events import BufferKind, UserEntry

ACTIVITY_NONE, ACTIVITY_EVENT, ACTIVITY_MESSAGE, ACTIVITY_HIGHLIGHT = range(4)


@dataclass
class Buffer:
    network_id: str
    key: str
    name: str
    kind: BufferKind
    document: QTextDocument
    unread: int = 0
    activity: int = ACTIVITY_NONE
    topic: str = ""
    modes: str = ""
    users: tuple[UserEntry, ...] = ()
    joined: bool = True
    last_spoke: dict[str, float] = field(default_factory=dict)
    lines: int = 0
    records: deque = field(default_factory=lambda: deque(maxlen=5000))
    jp_events: list = field(default_factory=list)        # consecutive joins/parts being summarised
    last_group: tuple | None = None                       # (nick, time, kind) of the last message block
    marker_pending: bool = False                          # add "new messages" line before the next one
    stale: bool = False                                   # must be re-rendered (style changed) when shown
    expanded: bool = False                                # older history loaded above the normal limit
    oldest_loaded: object = None                          # time of the oldest line loaded from history
    history_exhausted: bool = False                       # nothing older left in the local history
    read_ts: object = None                                # draft/read-marker timestamp
    typing: dict = field(default_factory=dict)            # nick -> (state, monotonic time)
    messages: dict = field(default_factory=dict)          # msgid -> (nick, text) for replies/reactions
    motd_block: str | None = None                         # introduction whose lines are the last drawn
    motd_groups: dict = field(default_factory=dict)       # introduction id -> its lines drawn so far
    motd_prescan: dict | None = None                      # while redrawing: introduction id -> all its lines
    motd_open: set = field(default_factory=set)           # ids of server introductions the user opened

    @property
    def is_channel(self) -> bool:
        return self.kind == BufferKind.CHANNEL

    def prepend_html(self, htmls: list[str]) -> None:
        """Insert lines (oldest first) above everything else, keeping each paragraph's format."""
        doc = self.document
        for html in reversed(htmls):
            cur = QTextCursor(doc)
            cur.movePosition(QTextCursor.Start)
            first = doc.firstBlock()
            if not doc.isEmpty():
                state = first.userState()
                cur.insertBlock(first.blockFormat())      # the old first line keeps its own format...
                doc.findBlockByNumber(1).setUserState(state)
                doc.firstBlock().setUserState(-1)
                cur.movePosition(QTextCursor.Start)
            cur.setBlockFormat(_block_format(html))       # ...and the new line gets its own
            cur.insertHtml(html)
            self.lines += 1

    def append_html(self, html: str) -> None:
        cur = QTextCursor(self.document)
        cur.movePosition(QTextCursor.End)
        fmt = _block_format(html)
        if self.lines > 0 or not self.document.isEmpty():
            cur.insertBlock(fmt)
        else:
            cur.setBlockFormat(fmt)
        cur.insertHtml(html)
        self.lines += 1

    def clear(self) -> None:
        self.document.clear()
        self.lines = 0
        self.jp_events = []
        self.last_group = None
        self.motd_block = None
        self.motd_groups = {}

    def replace_last(self, html: str) -> None:
        """Replace the content of the last block (used to grow join/part summaries)."""
        block = self.document.lastBlock()
        cur = QTextCursor(self.document)
        cur.setPosition(block.position())
        cur.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
        cur.removeSelectedText()
        cur.setBlockFormat(_block_format(html))
        cur.insertHtml(html)

    def remember(self, msgid: str, nick: str, text: str) -> None:
        if msgid:
            self.messages[msgid] = (nick, text)
            if len(self.messages) > 2000:
                for k in list(self.messages)[:500]:
                    del self.messages[k]

    def remove_markers(self) -> None:
        block = self.document.firstBlock()
        cur = QTextCursor(self.document)
        to_remove = []
        while block.isValid():
            if block.userState() == 1:
                to_remove.append(block.position())
            block = block.next()
        for pos in reversed(to_remove):
            b = self.document.findBlock(pos)
            cur.setPosition(b.position())
            cur.select(QTextCursor.BlockUnderCursor)
            cur.removeSelectedText()
            if b.blockNumber() == 0:
                cur.deleteChar()
            self.lines = max(0, self.lines - 1)

    def append_marker(self, html: str) -> None:
        self.append_html(html)
        self.document.lastBlock().setUserState(1)

    def note_speaker(self, nick: str) -> None:
        self.last_spoke[nick.lower()] = time.monotonic()
        if len(self.last_spoke) > 300:
            oldest = sorted(self.last_spoke, key=self.last_spoke.get)[:100]
            for k in oldest:
                del self.last_spoke[k]


_fmt_doc: QTextDocument | None = None


def _block_format(html: str) -> QTextBlockFormat:
    """Block format (margins, indent, alignment, background) of the first paragraph of *html*.

    QTextCursor.insertHtml() into an existing empty block keeps that block's format, so the
    paragraph styles of each line are applied explicitly."""
    global _fmt_doc
    if not html.startswith("<p"):
        return QTextBlockFormat()
    if _fmt_doc is None:
        _fmt_doc = QTextDocument()
    end = html.find(">")
    _fmt_doc.setHtml(html[:end + 1] + "x</p>")
    return _fmt_doc.firstBlock().blockFormat()


def new_document(parent, font: QFont, max_blocks: int) -> QTextDocument:
    doc = QTextDocument(parent)
    doc.setDefaultFont(font)
    doc.setMaximumBlockCount(max(200, max_blocks))
    doc.setDocumentMargin(6)
    doc.setUndoRedoEnabled(False)
    return doc
