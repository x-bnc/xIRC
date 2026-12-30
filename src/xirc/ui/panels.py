"""Side panels: network/channel tree, user list and chat view widgets."""
from __future__ import annotations

from PySide6.QtCore import QMimeData, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QIcon, QPainter, QPixmap, QPolygonF
from PySide6.QtWidgets import (QAbstractItemView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QStyle,
                               QStyledItemDelegate, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core.events import BufferKind, ConnState, UserEntry
from ..protocol.isupport import ISupport
from .buffers import ACTIVITY_EVENT, ACTIVITY_HIGHLIGHT, ACTIVITY_MESSAGE, Buffer
from .theme import Colors
from ..i18n import N_, _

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


RANK_NAMES = {"~": N_("fundador"), "&": N_("administrador"), "@": N_("operador"), "%": N_("semi-operador"), "+": N_("con voz")}


CHEVRON_X = 13       # centre of the fold arrow of a network, from the row's left edge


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
        if top and not selected and not self.tree.isExpanded(index):
            cur = self.tree.currentItem()        # you are in one of the windows of this folded network
            selected = bool(cur is not None and cur.parent() is not None
                            and cur.parent() is self.tree.itemFromIndex(index))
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
            cy = r.center().y() + 3
            # fold arrow: ▾ open, ▸ folded (click it, double-click the row, or ←/→)
            expanded = self.tree.isExpanded(index)
            ax, half = r.left() + CHEVRON_X, 3.5
            arrow = QPolygonF([QPointF(ax - half, cy - half / 2), QPointF(ax + half, cy - half / 2),
                               QPointF(ax, cy + half * 0.75)] if expanded else
                              [QPointF(ax - half / 2, cy - half), QPointF(ax - half / 2, cy + half),
                               QPointF(ax + half * 0.75, cy)])
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(c.text if hovered or selected else c.muted))
            painter.drawPolygon(arrow)
            dot = index.data(Qt.UserRole + 5) or "#7c8799"
            painter.setBrush(QColor(dot))
            painter.drawEllipse(QRectF(r.left() + 24, cy - 3.5, 7, 7))
            font.setBold(True)
            # folded: one badge with the unread messages of all its windows (red if one mentions you)
            badge = None
            if not expanded:
                unread, hl = self.tree.folded_unread(index)
                if unread:
                    bf = QFont(option.font)
                    bf.setPointSizeF(max(7.0, bf.pointSizeF() * 0.82))
                    bf.setBold(True)
                    label = str(unread) if unread < 1000 else "999+"
                    bfm = QFontMetrics(bf)
                    bw = max(bfm.horizontalAdvance(label) + 12, bfm.height() + 4)
                    bh = bfm.height() + 2
                    badge = (QRectF(row.right() - bw - 6, cy - bh / 2, bw, bh), label, hl, bf)
            nid = (index.data(ROLE_ID) or ("", ""))[0]
            pill = ""
            if self.tree.is_xbnc(nid):
                pill = "xBNC"
                if text.endswith(" (xBNC)"):
                    text = text[:-7]          # the badge says it; the name stays as you wrote it
            pill_w = 0
            if pill:
                pf = QFont(option.font)
                pf.setPointSizeF(max(6.5, pf.pointSizeF() * 0.72))
                pf.setBold(True)
                pfm = QFontMetrics(pf)
                pill_w = pfm.horizontalAdvance(pill) + 10
            painter.setFont(font)
            painter.setPen(QColor(c.text if selected else c.muted))
            badge_room = int(badge[0].width()) + 12 if badge else 0
            tr = QRect(r.left() + 38, r.top() + 6, r.width() - 46 - (pill_w + 6 if pill else 0) - badge_room,
                       r.height() - 6)
            shown = QFontMetrics(font).elidedText(text, Qt.ElideRight, tr.width())
            painter.drawText(tr, Qt.AlignVCenter | Qt.AlignLeft, shown)
            if pill:
                x = tr.left() + QFontMetrics(font).horizontalAdvance(shown) + 6
                ph = pfm.height() + 2
                pr = QRectF(x, tr.center().y() - ph / 2 + 1, pill_w, ph)
                painter.setPen(QColor(c.accent))
                painter.setBrush(Qt.NoBrush)
                painter.drawRoundedRect(pr, ph / 2, ph / 2)
                painter.setFont(pf)
                painter.drawText(pr, Qt.AlignCenter, pill)
            if badge:
                br, label, hl, bf = badge
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(c.error if hl else c.accent))
                painter.drawRoundedRect(br, br.height() / 2, br.height() / 2)
                painter.setFont(bf)
                painter.setPen(QColor("#ffffff" if hl else c.accent_text))
                painter.drawText(br, Qt.AlignCenter, label)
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
    folding_changed = Signal()                # a network was folded or unfolded (to remember it)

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
        # after folding, the list may point at the network while you are still in one of its channels:
        # a click on it must still take you to the server window
        self.itemClicked.connect(lambda it, _col: self._changed(it, None))
        self.items: dict[tuple[str, str], QTreeWidgetItem] = {}
        self.colors: Colors | None = None
        self._suspend = False
        self.is_xbnc = lambda nid: False          # set by the main window: draws an "xBNC" badge on the entry
        self.folded: set[str] = set()             # networks shown folded (their windows hidden)
        self.itemExpanded.connect(lambda it: self._folding(it, False))
        self.itemCollapsed.connect(lambda it: self._folding(it, True))

    # ------------------------------------------------------------ folding
    def _folding(self, item: QTreeWidgetItem, folded: bool) -> None:
        if item.parent() is not None:
            return
        nid = item.data(0, ROLE_ID)[0]
        if (nid in self.folded) != folded:
            (self.folded.add if folded else self.folded.discard)(nid)
            self._update_accessible(item)
            self.folding_changed.emit()

    def set_folded(self, nid: str, folded: bool) -> None:
        """Fold or unfold a network. The window you are in stays the one you are in."""
        item = self.items.get((nid, ""))
        if item is None or item.isExpanded() == (not folded):
            return
        self._suspend = True                     # Qt moves the current item to the network: not a switch
        try:
            item.setExpanded(not folded)
        finally:
            self._suspend = False

    def set_all_folded(self, folded: bool) -> None:
        for i in range(self.topLevelItemCount()):
            self.set_folded(self.topLevelItem(i).data(0, ROLE_ID)[0], folded)

    def folded_unread(self, index) -> tuple[int, bool]:
        """Unread messages of a network's windows, and whether one mentions you."""
        item = self.itemFromIndex(index)
        total, hl = 0, False
        for j in range(item.childCount() if item else 0):
            n, h = item.child(j).data(0, ROLE_UNREAD) or (0, False)
            total += n
            hl = hl or h
        return total, hl

    def _update_accessible(self, item: QTreeWidgetItem) -> None:
        name = item.text(0)
        if not item.isExpanded():
            unread, hl = self.folded_unread(self.indexFromItem(item))
            item.setData(0, Qt.AccessibleTextRole, accessible_label(_('{name}, plegada').format(name=name), unread, hl))
        else:
            item.setData(0, Qt.AccessibleTextRole, name)

    def mousePressEvent(self, event) -> None:
        item = self.itemAt(event.position().toPoint())
        if (item is not None and item.parent() is None and event.button() == Qt.LeftButton
                and event.position().x() < self.visualItemRect(item).left() + CHEVRON_X + 10):
            self.set_folded(item.data(0, ROLE_ID)[0], item.isExpanded())   # the arrow: fold, do not open
            event.accept()
            return
        super().mousePressEvent(event)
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
            item.setExpanded(nid not in self.folded)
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
        if not parent.isExpanded():
            self._update_accessible(parent)      # a folded network stays folded; its badge counts the new window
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
            hidden = cur.parent() is not None and not cur.parent().isExpanded()
            self.setAutoScroll(not hidden)       # scrolling to a window would unfold its folded network
            try:
                self.setCurrentItem(cur)
            finally:
                self.setAutoScroll(True)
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
            parent = item.parent()
            if parent is not None and not parent.isExpanded():
                self._update_accessible(parent)
                self.viewport().update(self.visualItemRect(parent))     # its badge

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
            parent = item.parent()
            if parent is not None and not parent.isExpanded():
                self.set_folded(nid, False)      # you went to one of its windows (a mention, Alt+A…): show it
            self.setCurrentItem(item)

    def ordered(self, visible_only: bool = False) -> list[tuple[str, str]]:
        """Every window in the order of the list; with *visible_only*, the windows of folded networks are
        left out (Ctrl+PgDown and Alt+1…9 go through what you see)."""
        out = []
        for i in range(self.topLevelItemCount()):
            top = self.topLevelItem(i)
            out.append(top.data(0, ROLE_ID))
            if visible_only and not top.isExpanded():
                continue
            for j in range(top.childCount()):
                out.append(top.child(j).data(0, ROLE_ID))
        return out


RANK_GROUPS = (("~&@", N_("Operadores")), ("%", N_("Semi-operadores")), ("+", N_("Con voz")), ("", N_("Usuarios")))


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
                tip.append(_("cuenta: {account}").format(account=u.account))
            if u.prefixes:
                tip.append("privilegios: " + u.prefixes)
            if u.away:
                tip.append(_("ausente"))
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
        if users:
            n = len(users)
            text = (_("1 usuario") if n == 1 else _("{n} usuarios").format(n=n)) + " · " + \
                (_("1 op") if ops == 1 else _("{n} ops").format(n=ops))
        else:
            text = ""
        self.header.setText(text.upper())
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
