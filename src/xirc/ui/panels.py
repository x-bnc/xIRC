"""Side panels: network/channel tree, user list and chat view widgets."""
from __future__ import annotations

from PySide6.QtCore import QMimeData, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QStyle,
                               QStyledItemDelegate, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core.events import BufferKind, ConnState, UserEntry
from ..protocol.isupport import ISupport
from .buffers import ACTIVITY_EVENT, ACTIVITY_HIGHLIGHT, ACTIVITY_MESSAGE, Buffer
from .theme import Colors
from ..i18n import _

ROLE_ID = Qt.UserRole + 1
ROLE_UNREAD = Qt.UserRole + 3    # (unread count, highlighted)
ROLE_GROUP = Qt.UserRole + 4     # user list: section title shown above this item
STATE_COLORS = {ConnState.CONNECTED: "#3fb37f", ConnState.CONNECTING: "#d1b62f", ConnState.REGISTERING: "#d1b62f",
                ConnState.RECONNECTING: "#d9822b", ConnState.DISCONNECTED: "#7c8799"}


def dot_icon(color: str, size: int = 10) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)


def accessible_label(name: str, unread: int, mention: bool) -> str:
    """What a screen reader says for a window in the list (the counter is drawn, not written)."""
    if not unread:
        return name
    text = _("{name}, {n} sin leer").format(name=name, n=unread)
    return text + (_(", con mención") if mention else "")


RANK_NAMES = {"~": "fundador", "&": "administrador", "@": "operador", "%": "semi-operador", "+": "con voz"}


class NetworkDelegate(QStyledItemDelegate):
    """Networks as small section headers with a status dot; channels as rounded rows with an unread badge."""

    def __init__(self, tree: "NetworkTree"):
        super().__init__(tree)
        self.tree = tree

    def sizeHint(self, option, index):
        h = QFontMetrics(option.font).height()
        compact = getattr(self.tree, "compact", False)
        if not index.parent().isValid():
            return QSize(10, h + (12 if compact else 20))
        return QSize(10, h + (6 if compact else 12))

    def paint(self, painter: QPainter, option, index) -> None:
        c = self.tree.colors
        if c is None:
            return super().paint(painter, option, index)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = option.rect
        top = not index.parent().isValid()
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        row = QRectF(r.adjusted(6, 1, -6, -1))
        if selected or hovered:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(c.selection if selected else c.alt_base))
            painter.drawRoundedRect(row, 7, 7)
        if option.state & QStyle.State_HasFocus and self.tree.hasFocus():
            painter.setPen(QColor(c.accent))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(row.adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
        text = index.data(Qt.DisplayRole) or ""
        font = QFont(option.font)
        if top:
            dot = index.data(Qt.UserRole + 5) or "#7c8799"
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(dot))
            cy = r.center().y() + 3
            painter.drawEllipse(QRectF(r.left() + 14, cy - 3.5, 7, 7))
            font.setPointSizeF(max(7.0, font.pointSizeF() * 0.85))
            font.setBold(True)
            font.setLetterSpacing(QFont.PercentageSpacing, 106)
            painter.setFont(font)
            painter.setPen(QColor(c.text if selected else c.muted))
            tr = QRect(r.left() + 28, r.top() + 6, r.width() - 36, r.height() - 6)
            painter.drawText(tr, Qt.AlignVCenter | Qt.AlignLeft,
                             QFontMetrics(font).elidedText(text.upper(), Qt.ElideRight, tr.width()))
            painter.restore()
            return
        unread, hl = index.data(ROLE_UNREAD) or (0, False)
        fg = index.data(Qt.ForegroundRole)
        color = fg.color() if isinstance(fg, QBrush) else QColor(c.text)
        if selected:
            color = QColor(c.text)
        f = index.data(Qt.FontRole)
        if isinstance(f, QFont):
            font = QFont(f)
        if selected:
            font.setBold(True)
        painter.setFont(font)
        badge_w = 0
        if unread:
            bf = QFont(option.font)
            bf.setPointSizeF(max(7.0, bf.pointSizeF() * 0.82))
            bf.setBold(True)
            label = str(unread) if unread < 1000 else "999+"
            fm = QFontMetrics(bf)
            badge_w = max(fm.horizontalAdvance(label) + 12, fm.height() + 4)
            bh = fm.height() + 2
            br = QRectF(row.right() - badge_w - 6, row.center().y() - bh / 2, badge_w, bh)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(c.error if hl else c.accent))
            painter.drawRoundedRect(br, bh / 2, bh / 2)
            painter.setFont(bf)
            painter.setPen(QColor("#ffffff" if hl else c.accent_text))
            painter.drawText(br, Qt.AlignCenter, label)
            painter.setFont(font)
            badge_w += 10
        painter.setPen(color)
        tr = QRect(r.left() + 22, r.top(), r.width() - 34 - badge_w, r.height())
        painter.drawText(tr, Qt.AlignVCenter | Qt.AlignLeft,
                         QFontMetrics(font).elidedText(text, Qt.ElideRight, tr.width()))
        painter.restore()


class NetworkTree(QTreeWidget):
    buffer_selected = Signal(str, str)        # network_id, key
    context_requested = Signal(str, str, object)  # network_id, key, global pos

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setAccessibleName(_("Redes y canales"))
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setObjectName("networkTree")
        self.setIndentation(0)
        self.setRootIsDecorated(False)
        self.setMouseTracking(True)
        self.compact = False
        self.setItemDelegate(NetworkDelegate(self))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._ctx)
        self.currentItemChanged.connect(self._changed)
        self.items: dict[tuple[str, str], QTreeWidgetItem] = {}
        self.colors: Colors | None = None
        self._suspend = False

    def _ctx(self, pos) -> None:
        item = self.itemAt(pos)
        if item:
            nid, key = item.data(0, ROLE_ID)
            self.context_requested.emit(nid, key, self.viewport().mapToGlobal(pos))

    def _changed(self, cur, _prev) -> None:
        if cur is not None and not self._suspend:
            nid, key = cur.data(0, ROLE_ID)
            self.buffer_selected.emit(nid, key)

    def network_item(self, nid: str, name: str) -> QTreeWidgetItem:
        item = self.items.get((nid, ""))
        if item is None:
            item = QTreeWidgetItem([name])
            item.setData(0, ROLE_ID, (nid, ""))
            f = item.font(0)
            f.setBold(True)
            item.setFont(0, f)
            item.setData(0, Qt.UserRole + 5, STATE_COLORS[ConnState.DISCONNECTED])
            self.addTopLevelItem(item)
            item.setExpanded(True)
            self.items[(nid, "")] = item
        return item

    def add_buffer(self, buf: Buffer, net_name: str, favorite: bool) -> QTreeWidgetItem:
        parent = self.network_item(buf.network_id, net_name)
        item = self.items.get((buf.network_id, buf.key))
        if item is None:
            item = QTreeWidgetItem()
            item.setData(0, ROLE_ID, (buf.network_id, buf.key))
            self.items[(buf.network_id, buf.key)] = item
            parent.addChild(item)
        self.refresh(buf, favorite)
        self.sort_children(parent)
        parent.setExpanded(True)
        return item

    def sort_children(self, parent: QTreeWidgetItem) -> None:
        cur = self.currentItem()
        self._suspend = True
        children = [parent.takeChild(0) for _u in range(parent.childCount())]

        def key(it: QTreeWidgetItem):
            return it.data(0, Qt.UserRole + 2) or (9, "")
        children.sort(key=key)
        parent.addChildren(children)
        if cur is not None:
            self.setCurrentItem(cur)
        self._suspend = False

    def refresh(self, buf: Buffer, favorite: bool) -> None:
        item = self.items.get((buf.network_id, buf.key))
        if item is None:
            return
        if buf.kind == BufferKind.SERVER:
            return
        label = ("★ " if favorite else "") + buf.name
        if not buf.joined and buf.kind == BufferKind.CHANNEL:
            label = f"({buf.name})" if not favorite else f"★ ({buf.name})"
        item.setText(0, label)
        item.setData(0, ROLE_UNREAD, (buf.unread, buf.activity >= ACTIVITY_HIGHLIGHT))
        item.setData(0, Qt.AccessibleTextRole, accessible_label(label, buf.unread, buf.activity >= ACTIVITY_HIGHLIGHT))
        item.setData(0, Qt.UserRole + 2, (0 if favorite else 1, 0 if buf.kind == BufferKind.CHANNEL else 1, buf.name.lower()))
        self._paint(item, buf.activity)
        item.setToolTip(0, buf.topic or buf.name)

    def set_activity(self, nid: str, key: str, activity: int, unread: int, name: str) -> None:
        item = self.items.get((nid, key))
        if item:
            item.setData(0, ROLE_UNREAD, (unread, activity >= ACTIVITY_HIGHLIGHT))
            item.setData(0, Qt.AccessibleTextRole, accessible_label(item.text(0), unread, activity >= ACTIVITY_HIGHLIGHT))
            self._paint(item, activity)

    def _paint(self, item: QTreeWidgetItem, activity: int) -> None:
        c = self.colors
        if c is None:
            return
        f = item.font(0)
        f.setBold(activity >= ACTIVITY_MESSAGE)
        item.setFont(0, f)
        color = {ACTIVITY_HIGHLIGHT: c.error, ACTIVITY_MESSAGE: c.text, ACTIVITY_EVENT: c.text}.get(
            activity, c.muted)
        item.setForeground(0, QBrush(QColor(color)))

    def set_network_state(self, nid: str, name: str, state: ConnState, tooltip: str) -> None:
        item = self.network_item(nid, name)
        item.setText(0, name)
        item.setData(0, Qt.UserRole + 5, STATE_COLORS.get(state, "#7c8799"))
        item.setToolTip(0, tooltip)

    def remove(self, nid: str, key: str) -> None:
        item = self.items.pop((nid, key), None)
        if item is None:
            return
        if key == "":
            for k in [k for k in self.items if k[0] == nid]:
                self.items.pop(k)
            self.takeTopLevelItem(self.indexOfTopLevelItem(item))
        else:
            parent = item.parent()
            if parent:
                parent.removeChild(item)

    def rekey(self, nid: str, old: str, new: str) -> None:
        item = self.items.pop((nid, old), None)
        if item:
            item.setData(0, ROLE_ID, (nid, new))
            self.items[(nid, new)] = item

    def select(self, nid: str, key: str) -> None:
        item = self.items.get((nid, key))
        if item and self.currentItem() is not item:
            self.setCurrentItem(item)

    def ordered(self) -> list[tuple[str, str]]:
        out = []
        for i in range(self.topLevelItemCount()):
            top = self.topLevelItem(i)
            out.append(top.data(0, ROLE_ID))
            for j in range(top.childCount()):
                out.append(top.child(j).data(0, ROLE_ID))
        return out


RANK_GROUPS = (("~&@", "Operadores"), ("%", "Semi-operadores"), ("+", "Con voz"), ("", "Usuarios"))


def rank_group(sym: str) -> str:
    for chars, title in RANK_GROUPS:
        if chars and sym and sym in chars:
            return title
    return RANK_GROUPS[-1][1]


class UserDelegate(QStyledItemDelegate):
    """User rows with a section title above the first user of each rank."""

    def __init__(self, owner: "UserList"):
        super().__init__(owner.list)
        self.owner = owner

    def _head_h(self, option) -> int:
        return QFontMetrics(option.font).height() + 12

    def sizeHint(self, option, index):
        h = QFontMetrics(option.font).height() + (6 if self.owner.compact else 10)
        if index.data(ROLE_GROUP):
            h += self._head_h(option)
        return QSize(10, h)

    def paint(self, painter: QPainter, option, index) -> None:
        c = self.owner.colors
        if c is None:
            return super().paint(painter, option, index)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = option.rect
        group = index.data(ROLE_GROUP)
        if group:
            hf = QFont(option.font)
            hf.setPointSizeF(max(7.0, hf.pointSizeF() * 0.8))
            hf.setBold(True)
            hf.setLetterSpacing(QFont.PercentageSpacing, 106)
            painter.setFont(hf)
            painter.setPen(QColor(c.muted))
            hh = self._head_h(option)
            painter.drawText(QRect(r.left() + 12, r.top() + 4, r.width() - 16, hh - 4), Qt.AlignVCenter, group.upper())
            r = QRect(r.left(), r.top() + hh, r.width(), r.height() - hh)
        row = QRectF(r.adjusted(4, 1, -4, -1))
        if option.state & (QStyle.State_Selected | QStyle.State_MouseOver):
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(c.selection if option.state & QStyle.State_Selected else c.alt_base))
            painter.drawRoundedRect(row, 7, 7)
        if option.state & QStyle.State_HasFocus and self.owner.list.hasFocus():
            painter.setPen(QColor(c.accent))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(row.adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
        font = index.data(Qt.FontRole)
        font = QFont(font) if isinstance(font, QFont) else QFont(option.font)
        painter.setFont(font)
        fm = QFontMetrics(font)
        x = r.left() + 12
        sym = index.data(Qt.UserRole + 6) or ""
        nick = index.data(ROLE_ID) or ""
        fg = index.data(Qt.ForegroundRole)
        if sym:
            painter.setPen(fg.color() if isinstance(fg, QBrush) else QColor(c.muted))
            painter.drawText(QRect(x, r.top(), 14, r.height()), Qt.AlignVCenter | Qt.AlignLeft, sym)
        x += 14
        away = index.data(Qt.UserRole + 7)
        painter.setPen(QColor(c.muted if away else c.text))
        painter.drawText(QRect(x, r.top(), r.right() - x - 6, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                         fm.elidedText(nick, Qt.ElideRight, r.right() - x - 6))
        painter.restore()


class UserList(QWidget):
    user_activated = Signal(str)
    context_requested = Signal(list, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.header = QLabel("")
        self.header.setObjectName("muted")
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(_("Filtrar usuarios…"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        self.list = QListWidget()
        self.list.setObjectName("userList")
        self.list.setMouseTracking(True)
        self.list.setAccessibleName(_("Usuarios del canal"))
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._ctx)
        self.list.itemDoubleClicked.connect(lambda it: self.user_activated.emit(it.data(ROLE_ID)))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.header.setObjectName("sideHeader")
        lay.addWidget(self.header)
        lay.addWidget(self.filter)
        lay.addWidget(self.list)
        self.colors: Colors | None = None
        self.prefix_colors: dict[str, str] = {}
        self.compact = False
        self.list.setItemDelegate(UserDelegate(self))

    def _ctx(self, pos) -> None:
        nicks = [it.data(ROLE_ID) for it in self.list.selectedItems()]
        if not nicks:
            it = self.list.itemAt(pos)
            if it:
                nicks = [it.data(ROLE_ID)]
        if nicks:
            self.context_requested.emit(nicks, self.list.viewport().mapToGlobal(pos))

    def set_users(self, users: tuple[UserEntry, ...], isupport: ISupport | None = None) -> None:
        self.list.setUpdatesEnabled(False)
        selected = {it.data(ROLE_ID) for it in self.list.selectedItems()}
        self.list.clear()
        ops = 0
        c = self.colors
        last_group = None
        for u in users:
            sym = u.prefixes[:1]
            group = rank_group(sym)
            if sym and sym in "~&@":
                ops += 1
            item = QListWidgetItem(f"{sym}{u.nick}" if sym else f" {u.nick}")
            item.setData(ROLE_ID, u.nick)
            item.setData(Qt.UserRole + 6, sym)
            item.setData(Qt.UserRole + 7, bool(u.away))
            spoken = u.nick + (f", {_(RANK_NAMES[sym])}" if sym in RANK_NAMES else "") + (f", {_('ausente')}" if u.away else "")
            item.setData(Qt.AccessibleTextRole, spoken)
            if group != last_group:
                item.setData(ROLE_GROUP, _(group))
                last_group = group
            tip = [u.nick]
            if u.user or u.host:
                tip.append(f"{u.user or '?'}@{u.host or '?'}")
            if u.realname:
                tip.append(u.realname)
            if u.account:
                tip.append(f"cuenta: {u.account}")
            if u.prefixes:
                tip.append("privilegios: " + u.prefixes)
            if u.away:
                tip.append("ausente")
            item.setToolTip("\n".join(tip))
            if c:
                color = self.prefix_colors.get(sym) if sym else None
                if u.away:
                    color = c.muted
                if color:
                    item.setForeground(QBrush(QColor(color)))
            if u.away:
                f = item.font()
                f.setItalic(True)
                item.setFont(f)
            self.list.addItem(item)
            if u.nick in selected:
                item.setSelected(True)
        self.header.setText((f"{len(users)} usuarios · {ops} ops" if users else "").upper())
        self._apply_filter()
        self.list.setUpdatesEnabled(True)

    def _apply_filter(self) -> None:
        t = self.filter.text().lower()
        last_group = None
        for i in range(self.list.count()):
            it = self.list.item(i)
            hidden = bool(t) and t not in it.data(ROLE_ID).lower()
            it.setHidden(hidden)
            if not hidden:
                g = rank_group(it.data(Qt.UserRole + 6) or "")
                it.setData(ROLE_GROUP, _(g) if g != last_group else None)
                last_group = g


class ChatView(QTextBrowser):
    text_dropped = Signal(str)
    files_dropped = Signal(list)
    top_reached = Signal()          # the user scrolled to the very top: load older history
    bottom_reached = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setObjectName("chat")
        self.setAccessibleName(_("Conversación"))
        self.setUndoRedoEnabled(False)
        self.setAcceptDrops(True)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard | Qt.LinksAccessibleByMouse
                                     | Qt.LinksAccessibleByKeyboard)
        sb = self.verticalScrollBar()
        sb.actionTriggered.connect(lambda _a: QTimer.singleShot(0, self._check_edges))
        sb.valueChanged.connect(lambda v: self.bottom_reached.emit() if v >= sb.maximum() - 4 else None)

    def _check_edges(self) -> None:
        sb = self.verticalScrollBar()
        if sb.maximum() > 0 and sb.value() <= sb.minimum():
            self.top_reached.emit()

    def wheelEvent(self, e) -> None:
        sb = self.verticalScrollBar()
        at_top = sb.value() <= sb.minimum()
        super().wheelEvent(e)
        if e.angleDelta().y() > 0 and (at_top or sb.value() <= sb.minimum()):
            self.top_reached.emit()

    def keyPressEvent(self, e) -> None:
        super().keyPressEvent(e)
        if e.key() in (Qt.Key_PageUp, Qt.Key_Home, Qt.Key_Up) and self.verticalScrollBar().value() <= 0:
            self.top_reached.emit()

    def at_bottom(self) -> bool:
        sb = self.verticalScrollBar()
        return sb.value() >= sb.maximum() - 4

    def scroll_to_bottom(self) -> None:
        sb = self.verticalScrollBar()
        sb.setValue(sb.maximum())

    def createMimeDataFromSelection(self) -> QMimeData:
        """Copy without the invisible bidi isolation marks added around messages."""
        md = super().createMimeDataFromSelection()
        text = md.text().replace("\u2068", "").replace("\u2069", "")
        out = QMimeData()
        out.setText(text)
        if md.hasHtml():
            out.setHtml(md.html().replace("\u2068", "").replace("\u2069", ""))
        return out

    def canInsertFromMimeData(self, source: QMimeData) -> bool:
        return source.hasText() or source.hasUrls()

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasText() or e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e) -> None:
        e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        md = e.mimeData()
        files = [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []
        if files:
            self.files_dropped.emit(files)
            e.acceptProposedAction()
            return
        if md.hasUrls():
            text = " ".join(u.toString() for u in md.urls())
        else:
            text = md.text()
        if text:
            self.text_dropped.emit(text)
        e.acceptProposedAction()
