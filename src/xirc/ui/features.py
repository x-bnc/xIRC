"""MainWindow features added on top of the base window: modern message rendering, xBNC
integration, read markers, typing, replies/reactions, link previews, history search, command
palette, detachable windows, operator tools, scripts, themes, app lock and updates."""
from __future__ import annotations

import html
import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, unquote

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QAction, QColor, QDesktopServices, QGuiApplication, QImage, QKeySequence, QPainter, \
    QPixmap, QShortcut, QTextDocument
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..core import events as ev
from ..core.events import BufferKind, ConnState
from ..core.session import ACTIVE, SERVER
from ..protocol import formatting
from .buffers import ACTIVITY_HIGHLIGHT, ACTIVITY_MESSAGE, ACTIVITY_NONE, Buffer
from .emoji import QUICK_REACTIONS, ColorPicker, EmojiPicker, replace_shortcodes, search as emoji_search
from ..config.settings import GROUPED_STYLES
from .render import (AVATAR_D, AVATAR_W, URL_RE, _trim_url, avatar_indent, motd_block_id, render_joinpart_summary,
                     render_line, render_motd_summary)
from .theme import logo_path, mix, nick_color
from ..i18n import _

log = logging.getLogger(__name__)

JOINPART_KINDS = {"join", "part", "quit"}
MESSAGE_KINDS = {"privmsg", "action", "notice"}
GROUP_WINDOW = timedelta(minutes=5)



def changelog_section(text: str, version: str) -> str:
    """The part of a changelog about *version*: from its "## [version]" heading to the next "## [" heading."""
    import re
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
    return m.group(0).strip() if m else ""

class FeaturesMixin:
    # ------------------------------------------------------------------ init
    def _init_features(self) -> None:
        from .previews import PreviewFetcher
        self.previews = PreviewFetcher(self)
        self.previews.ready.connect(self._preview_ready)
        self.pending_register: dict[str, str] = {}
        self.reply_to: tuple[str, str, str] | None = None   # (msgid, nick, text)
        self.detached: list[QMainWindow] = []
        self._avatar_cache: dict[tuple[str, str], QImage] = {}
        from .avatars import AvatarFetcher
        self.avatar_fetcher = AvatarFetcher(self)
        self.avatar_fetcher.ready.connect(self._avatar_ready, Qt.QueuedConnection)
        self.avatar_networks: set[str] = set()                 # networks that share profile pictures
        self.avatar_urls: dict[tuple[str, str], str] = {}      # (network, nick lower) -> picture URL
        self._avatar_redraw = QTimer(self)                     # pictures arrive one by one: redraw once
        self._avatar_redraw.setSingleShot(True)
        self._avatar_redraw.setInterval(400)
        self._avatar_redraw.timeout.connect(self._redraw_avatars)
        self._avatar_dirty: set[str] = set()
        self._typing_timer = QTimer(self)
        self._typing_timer.setInterval(1000)
        self._typing_timer.timeout.connect(self._refresh_typing)
        self._typing_timer.start()
        self._last_typing_text = ""
        self.input.textChanged.connect(self._input_changed)
        for i, w in enumerate((self.tree, self.chat, self.input, self.userlist.list)):
            w.setFocusPolicy(Qt.StrongFocus)
        sc = QShortcut(QKeySequence("F6"), self)
        sc.activated.connect(self._cycle_focus)

    def _build_input_extras(self, input_row: QHBoxLayout) -> None:
        """Emoji, colors, file upload buttons and the reply banner."""
        self.reply_banner = QWidget()
        rb = QHBoxLayout(self.reply_banner)
        rb.setContentsMargins(4, 0, 4, 0)
        self.reply_label = QLabel("")
        self.reply_label.setObjectName("muted")
        cancel = QToolButton()
        cancel.setText("✕")
        cancel.setToolTip(_("Cancelar la respuesta"))
        cancel.clicked.connect(self._cancel_reply)
        rb.addWidget(self.reply_label, 1)
        rb.addWidget(cancel)
        self.reply_banner.hide()
        self.emoji_button = QToolButton()
        self.emoji_button.setObjectName("inputButton")
        self.emoji_button.setText("😊")
        self.emoji_button.setToolTip(_("Emoji"))
        self.emoji_button.setAccessibleName(_("Insertar emoji"))
        self.emoji_button.clicked.connect(self._show_emoji)
        self.color_button = QToolButton()
        self.color_button.setObjectName("inputButton")
        self.color_button.setText("🎨")
        self.color_button.setToolTip(_("Colores y formato IRC"))
        self.color_button.setAccessibleName(_("Insertar color o formato"))
        self.color_button.clicked.connect(self._show_colors)
        self.upload_button = QToolButton()
        self.upload_button.setObjectName("inputButton")
        self.upload_button.setText("📎")
        self.upload_button.setToolTip(_("Subir un archivo al servidor y enviar el enlace"))
        self.upload_button.setAccessibleName(_("Subir archivo"))
        self.upload_button.clicked.connect(self._upload_file)
        self.upload_button.hide()
        input_row.addWidget(self.emoji_button)
        input_row.addWidget(self.color_button)
        input_row.addWidget(self.upload_button)

    # --------------------------------------------------------------- render
    def avatars_shown(self, network_id: str) -> bool:
        """Profile pictures go next to messages only where the network shares them (IRCv3 metadata):
        elsewhere nobody has one, and the column would only take room."""
        return self.pictures_wanted() and network_id in self.avatar_networks

    def pictures_wanted(self) -> bool:
        """Pictures are shown (and so downloaded) only in the modern style with the option on."""
        return self.prefs.show_avatars and self.prefs.message_style == "modern"

    def _rprefs(self, buf: Buffer):
        """The preferences as this buffer is drawn (pictures on only where the network has them)."""
        shown = self.avatars_shown(buf.network_id)
        if shown == self.prefs.show_avatars:
            return self.prefs
        cached = getattr(self, "_rprefs_cache", None)
        if cached is None or cached[0] is not self.prefs or cached[1] != shown:
            from dataclasses import replace
            cached = self._rprefs_cache = (self.prefs, shown, replace(self.prefs, show_avatars=shown))
        return cached[2]

    def _avatar_for(self, network_id: str, nick: str) -> QImage:
        """The person's picture when they have one and it downloaded; otherwise their initial."""
        url = self.avatar_urls.get((network_id, nick.lower()))
        if url:
            img = self.avatar_fetcher.done.get(url)
            if img is not None:
                key = (url, "photo")
                drawn = self._avatar_cache.get(key)
                if drawn is None:
                    from .avatars import circle
                    drawn = self._avatar_cache[key] = circle(img, AVATAR_D, AVATAR_W)
                return drawn
            if url not in self.avatar_fetcher.done:
                self.avatar_fetcher.request(url)
        return self._avatar(nick)

    def _avatar_ready(self, url: str, img) -> None:
        self.avatar_fetcher.finished(url, img)
        if img is None:
            return
        for (nid, _nick), u in self.avatar_urls.items():
            if u == url:
                self._avatar_dirty.add(nid)
        self._avatar_redraw.start()

    def _redraw_avatars(self) -> None:
        nets, self._avatar_dirty = self._avatar_dirty, set()
        for (nid, _key), buf in list(self.buffers.items()):
            if nid in nets and buf.kind != BufferKind.SERVER:
                self._redraw_buffer(buf)

    def _redraw_buffer(self, buf: Buffer) -> None:
        if self.current == (buf.network_id, buf.key):
            sb = self.chat.verticalScrollBar()
            at_bottom = sb.value() >= sb.maximum() - 4
            pos = sb.value()
            self._rerender_all(buf)
            sb.setValue(sb.maximum() if at_bottom else pos)
        else:
            buf.stale = True

    def _ev_AvatarSupport(self, e) -> None:
        had = e.network_id in self.avatar_networks
        if e.supported:
            self.avatar_networks.add(e.network_id)
        else:
            self.avatar_networks.discard(e.network_id)
            for k in [k for k in self.avatar_urls if k[0] == e.network_id]:
                del self.avatar_urls[k]
        if had != e.supported and self.pictures_wanted():
            for (nid, _key), buf in list(self.buffers.items()):
                if nid == e.network_id:
                    self._redraw_buffer(buf)

    def _ev_AvatarChanged(self, e) -> None:
        key = (e.network_id, e.nick.lower())
        if e.url:
            self.avatar_urls[key] = e.url
            if self.pictures_wanted():
                self.avatar_fetcher.request(e.url)
        elif self.avatar_urls.pop(key, None) is not None and self.avatars_shown(e.network_id):
            self._avatar_dirty.add(e.network_id)
            self._avatar_redraw.start()

    def _avatar(self, nick: str) -> QImage:
        color = nick_color(nick, self.colors)
        key = (nick.lower(), color)
        img = self._avatar_cache.get(key)
        if img is None:
            # Drawn at 2x; the transparent area to the right of the circle is the gap before the nick,
            # so the message text lines up exactly with the nick.
            k = 2
            d = AVATAR_D * k
            img = QImage(AVATAR_W * k, d, QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(QColor(color))
            p.setPen(Qt.NoPen)
            p.drawEllipse(0, 0, d, d)
            p.setPen(QColor("#0b0b0b") if QColor(color).lightnessF() > 0.55 else QColor("#ffffff"))
            f = p.font()
            f.setPixelSize(int(d * 0.46))
            f.setBold(True)
            p.setFont(f)
            letter = next((c for c in nick if c.isalnum()), nick[:1] or "?").upper()
            p.drawText(0, 0, d, d, Qt.AlignCenter, letter)
            p.end()
            self._avatar_cache[key] = img
        return img

    def _render_event(self, buf: Buffer, e: ev.ChatLine, grouped: bool = False) -> str:
        reply = None
        if e.reply_to:
            reply = buf.messages.get(e.reply_to)
            if reply is None:
                reply = ("?", _("mensaje anterior"))
        preview_link = ""
        if self.prefs.link_previews == "click" and e.kind in MESSAGE_KINDS and not e.history:
            m = URL_RE.search(formatting.strip(e.text))
            if m:
                preview_link = _trim_url(m.group(1))[0]
        prefs = self._rprefs(buf)
        if avatar_indent(prefs) and e.nick and e.kind in ("privmsg", "action"):
            url = QUrl("avatar:" + quote(e.nick.lower(), safe=""))
            buf.document.addResource(QTextDocument.ImageResource, url, self._avatar_for(buf.network_id, e.nick))
        return render_line(kind=e.kind, text=e.text, nick=e.nick, prefix=e.prefix, time=e.time, self_msg=e.self_msg,
                           highlight=e.highlight, history=e.history, prefs=prefs, colors=self.colors,
                           msgid=e.msgid, reply=reply, grouped=grouped, preview_link=preview_link,
                           encrypted=e.encrypted)

    def _append_line(self, buf: Buffer, e: ev.ChatLine, live: bool = True) -> None:
        """Add one line to a buffer, applying join/part summaries, grouping and unread markers."""
        if e.msgid and e.kind in MESSAGE_KINDS:
            buf.remember(e.msgid, e.nick, e.text)
        if live and buf.marker_pending and not e.self_msg and e.kind in MESSAGE_KINDS:
            buf.marker_pending = False
            buf.remove_markers()
            c = self.colors
            band = mix(c.base, c.accent, 0.12)
            buf.append_marker(f'<p align="center" style="background-color:{band};color:{c.accent};'
                              f'font-weight:600;margin-top:6px;margin-bottom:6px">{_("Mensajes nuevos")}</p>')
            buf.jp_events = []
            buf.last_group = None
        if e.kind in JOINPART_KINDS and self.prefs.collapse_joinpart:
            buf.motd_block = None
            buf.jp_events.append(e)
            buf.last_group = None
            if len(buf.jp_events) == 1:
                buf.append_html(self._render_event(buf, e))
            else:
                buf.replace_last(render_joinpart_summary(buf.jp_events, self.colors, self._rprefs(buf)))
            return
        buf.jp_events = []
        if e.kind == "motd_end":
            return                                   # the session closes the block; nothing to draw
        if e.kind == "motd" and self.prefs.motd_display != "full":
            if self.prefs.motd_display == "hidden":
                return
            self._append_motd(buf, e)
            return
        buf.motd_block = None
        grouped = False
        if self.prefs.message_style in GROUPED_STYLES and e.kind in ("privmsg", "action") and e.nick:
            lg = buf.last_group
            grouped = bool(lg and lg[0] == e.nick.lower() and abs(e.time - lg[1]) <= GROUP_WINDOW and not e.reply_to)
            buf.last_group = (e.nick.lower(), e.time)
        else:
            buf.last_group = None
        buf.append_html(self._render_event(buf, e, grouped))
        if (self.prefs.link_previews == "auto" and live and e.kind in MESSAGE_KINDS and not e.history
                and self._preview_trusted(buf, e)):
            for m in URL_RE.finditer(formatting.strip(e.text)):
                self._request_preview(buf, _trim_url(m.group(1))[0])
                break

    # -------------------------------------------------------- long history
    HISTORY_PAGE = 200

    def _load_older(self) -> None:
        """Scrolled to the top: show the previous page of the local history above, keeping the view."""
        from collections import deque
        buf = self.buffers.get(self.current) if self.current else None
        h = self.manager.history
        if buf is None or buf.history_exhausted or not h.enabled or h.locked or getattr(self, "_loading_older", False):
            return
        oldest = buf.oldest_loaded or next((r.time for r in buf.records), None)
        if oldest is None:
            return
        rows = h.before(buf.network_id, buf.key, oldest, self.HISTORY_PAGE)
        if not rows:
            buf.history_exhausted = True
            self.status_text.setText(_("No hay mensajes más antiguos en el historial de este equipo"))
            return
        self._loading_older = True
        try:
            lines = [ev.ChatLine(buf.network_id, buf.key, m.kind, m.text, m.time, nick=m.nick, history=True,
                                 self_msg=m.self_msg, msgid=m.msgid) for m in rows]
            htmls, last = [], None
            for e in lines:
                if not self._visible_line(buf, e):
                    continue
                grouped = False
                if self.prefs.message_style in GROUPED_STYLES and e.kind in ("privmsg", "action") and e.nick:
                    grouped = bool(last and last[0] == e.nick.lower() and abs(e.time - last[1]) <= GROUP_WINDOW)
                    last = (e.nick.lower(), e.time)
                else:
                    last = None
                htmls.append(self._render_event(buf, e, grouped))
            sb = self.chat.verticalScrollBar()
            from_bottom = sb.maximum() - sb.value()
            buf.document.setMaximumBlockCount(0)          # nothing is trimmed while reading old history
            buf.expanded = True
            buf.prepend_html(htmls)
            buf.records = deque(lines + list(buf.records), maxlen=len(buf.records) + len(lines) + 5000)
            buf.oldest_loaded = rows[0].time
            QApplication.processEvents()
            sb.setValue(sb.maximum() - from_bottom)
            self.status_text.setText(_("Cargados {n} mensajes anteriores ({date})").format(
                n=len(rows), date=rows[0].time.astimezone().strftime("%d/%m/%Y %H:%M")))
        finally:
            self._loading_older = False

    def _collapse_history(self) -> None:
        """Back at the bottom: return to the normal size, dropping the old pages loaded."""
        from collections import deque
        buf = self.buffers.get(self.current) if self.current else None
        if buf is None or not buf.expanded or getattr(self, "_loading_older", False):
            return
        limit = max(200, self.prefs.max_scrollback)
        buf.expanded = False
        buf.history_exhausted = False
        buf.oldest_loaded = None
        buf.records = deque(buf.records, maxlen=limit)
        buf.document.setMaximumBlockCount(limit)
        QTimer.singleShot(0, self.chat.scroll_to_bottom)

    def _rerender_all(self, buf: Buffer) -> None:
        buf.stale = False
        buf.clear()
        # the lines of each server introduction, so it is drawn whole where it started even when other
        # lines (a notice, a status line) came in between
        buf.motd_prescan = {}
        for e in buf.records:
            if e.kind == "motd":
                buf.motd_prescan.setdefault(motd_block_id(e), []).append(e)
        try:
            for e in buf.records:
                if self._visible_line(buf, e):
                    self._append_line(buf, e, live=False)
        finally:
            buf.motd_prescan = None

    def _append_motd(self, buf: Buffer, e) -> None:
        """A line of the server introduction: one line stands for the whole block until it is opened."""
        block_id = motd_block_id(e)
        is_open = block_id in buf.motd_open
        if buf.motd_prescan is not None:                     # redrawing: the whole block at once
            if block_id in buf.motd_groups:
                return
            members = buf.motd_groups[block_id] = list(buf.motd_prescan.get(block_id, [e]))
            buf.append_html(render_motd_summary(members, self.colors, self._rprefs(buf), is_open))
            if is_open:
                for m in members:
                    buf.append_html(self._render_event(buf, m))
            buf.motd_block = block_id
            return
        members = buf.motd_groups.get(block_id)
        if members is None:
            members = buf.motd_groups[block_id] = [e]
            buf.last_group = None
            buf.append_html(render_motd_summary(members, self.colors, self._rprefs(buf), is_open))
            if is_open:
                buf.append_html(self._render_event(buf, e))
            buf.motd_block = block_id
            return
        members.append(e)
        if buf.motd_block != block_id:
            # other lines came after the block: draw it again so it stays whole, with the right count
            sb = self.chat.verticalScrollBar() if self.current == (buf.network_id, buf.key) else None
            at_bottom = sb is not None and sb.value() >= sb.maximum() - 4
            self._rerender_all(buf)
            if at_bottom:
                sb.setValue(sb.maximum())
            return
        if is_open:
            buf.append_html(self._render_event(buf, e))
        else:
            buf.replace_last(render_motd_summary(members, self.colors, self._rprefs(buf), False))

    # ------------------------------------------------------------- previews
    def _preview_trusted(self, buf: Buffer, e) -> bool:
        """Automatic previews download from the link's server, revealing your IP address. With
        "only from people I know", they load automatically only for your own messages, nicks you watch,
        private conversations you have open, and channel operators/voiced users; otherwise on click."""
        if not self.prefs.preview_auto_known_only or e.self_msg or not e.nick:
            return True
        nick = e.nick.lower()
        net = self.manager.config.network(buf.network_id)
        if net is not None and nick in {m.lower() for m in net.monitor}:
            return True
        if (buf.network_id, nick) in self.buffers and buf.kind != BufferKind.QUERY:
            return True                      # you have a private window with them
        if buf.kind == BufferKind.QUERY:
            return False
        for u in buf.users:
            if u.nick.lower() == nick:
                return bool(u.prefixes)
        return False

    def _request_preview(self, buf: Buffer, url: str) -> None:
        self.previews.request(url, (buf.network_id, buf.key), self.prefs.preview_max_kb, self.prefs.image_previews)

    def _preview_ready(self, context, p) -> None:
        buf = self.buffers.get(context)
        if buf is None or (not p.title and p.image is None):
            return
        c = self.colors
        img_html = ""
        if p.image is not None:
            name = QUrl("preview:" + quote(p.url, safe=""))
            buf.document.addResource(QTextDocument.ImageResource, name, p.image)
            img_html = (f'<br/><a href="{html.escape(p.video, quote=True)}"><img src="{name.toString()}"/></a>'
                        if p.video else f'<br/><img src="{name.toString()}"/>')
        title = html.escape(p.title or p.url)
        desc = html.escape(p.description[:200]) if p.description else ""
        indent = avatar_indent(self._rprefs(buf))
        block = (f'<p style="margin-left:{indent + 4}px;margin-top:4px;margin-bottom:6px;'
                 f'background-color:{c.alt_base};color:{c.muted}">'
                 f'<span style="color:{c.timestamp};font-size:small">{html.escape(p.site)}</span><br/>'
                 f'<a href="{html.escape(p.url, quote=True)}" style="color:{c.link};font-weight:600;'
                 f'text-decoration:none">{title}</a>' + (f"<br/>{desc}" if desc else "") + img_html
                 + (f'<br/><a href="{html.escape(p.video, quote=True)}" style="color:{c.accent};font-weight:600;'
                    f'text-decoration:none">▶ {_("Reproducir")}</a>' if p.video else "") + "</p>")
        follow = self.current == context and self.chat.at_bottom()
        buf.append_html(block)
        buf.last_group = None
        if follow:
            QTimer.singleShot(50, self.chat.scroll_to_bottom)

    # ---------------------------------------------------------- read marker
    def _mark_current_read(self) -> None:
        if not self.current:
            return
        buf = self.buffers.get(self.current)
        if buf is None or buf.kind not in (BufferKind.CHANNEL, BufferKind.QUERY):
            return
        last = next((r for r in reversed(buf.records) if r.kind in MESSAGE_KINDS), None)
        if last is None:
            return
        if buf.read_ts is not None and last.time <= buf.read_ts:
            return
        buf.read_ts = last.time
        self.manager.session_call(buf.network_id, "mark_read", buf.name, last.time)

    def _ev_ReadMarker(self, e: ev.ReadMarker) -> None:
        buf = self.buffers.get((e.network_id, e.key))
        if buf is None or e.timestamp is None:
            return
        buf.read_ts = e.timestamp
        if self.current == (e.network_id, e.key):
            return
        unread = [r for r in buf.records if r.kind in MESSAGE_KINDS and not r.self_msg and r.time > e.timestamp]
        buf.unread = len(unread)
        if not unread:
            buf.activity = ACTIVITY_NONE
        self.tree.refresh(buf, self._is_favorite(buf))
        self._update_activity_label()

    # --------------------------------------------------------------- typing
    def _input_changed(self) -> None:
        if not self.prefs.send_typing or not self.current:
            return
        buf = self.buffers.get(self.current)
        if buf is None or buf.kind not in (BufferKind.CHANNEL, BufferKind.QUERY):
            return
        text = self.input.text()
        if text.startswith("/"):
            return
        if text and text != self._last_typing_text:
            self.manager.session_call(buf.network_id, "send_typing", buf.name, "active")
        elif not text and self._last_typing_text:
            self.manager.session_call(buf.network_id, "send_typing", buf.name, "done")
        self._last_typing_text = text

    def _ev_Typing(self, e: ev.Typing) -> None:
        buf = self.buffers.get((e.network_id, e.key))
        if buf is None:
            return
        if e.state in ("active", "paused"):
            buf.typing[e.nick] = (e.state, time.monotonic())
        else:
            buf.typing.pop(e.nick, None)
        if self.current == (e.network_id, e.key):
            self._refresh_typing()

    def _refresh_typing(self) -> None:
        buf = self.buffers.get(self.current) if self.current else None
        text = ""
        if buf is not None and self.prefs.show_typing:
            now = time.monotonic()
            for nick in [n for n, (st, t) in buf.typing.items() if now - t > (30 if st == "paused" else 6)]:
                buf.typing.pop(nick, None)
            active = [n for n, (st, _t) in buf.typing.items() if st == "active"]
            if len(active) == 1:
                text = _('{x} está escribiendo…').format(x=active[0])
            elif 1 < len(active) <= 3:
                text = _('{x} están escribiendo…').format(x=', '.join(active))
            elif len(active) > 3:
                text = _("Varias personas están escribiendo…")
        self.typing_label.setText(text)

    # ------------------------------------------------- replies and reactions
    def _message_menu(self, msgid: str, pos) -> None:
        buf = self.buffers.get(self.current) if self.current else None
        if buf is None:
            return
        nick, text = buf.messages.get(msgid, ("", ""))
        menu = QMenu(self)
        if buf.kind in (BufferKind.CHANNEL, BufferKind.QUERY):
            menu.addAction(_("Responder"), lambda: self._start_reply(msgid, nick, text))
            react = menu.addMenu(_("Reaccionar"))
            for emo in QUICK_REACTIONS:
                react.addAction(emo, lambda e=emo: self.manager.session_call(buf.network_id, "send_reaction",
                                                                             buf.name, msgid, e))
        menu.addAction(_("Copiar texto"), lambda: QGuiApplication.clipboard().setText(formatting.strip(text)))
        if nick:
            menu.addAction(_('Copiar nick ({nick})').format(nick=nick), lambda: QGuiApplication.clipboard().setText(nick))
        menu.exec(pos)

    def _start_reply(self, msgid: str, nick: str, text: str) -> None:
        self.reply_to = (msgid, nick, text)
        short = formatting.strip(text)
        self.reply_label.setText(_('↪ Respondiendo a {nick}: «{x}»').format(nick=nick, x=short[:60] + ('…' if len(short) > 60 else '')))
        self.reply_banner.show()
        self.input.setFocus()

    def _cancel_reply(self) -> None:
        self.reply_to = None
        self.reply_banner.hide()

    def _ev_Reaction(self, e: ev.Reaction) -> None:
        buf = self.buffers.get((e.network_id, e.key))
        if buf is None:
            return
        nick, text = buf.messages.get(e.msgid, ("", ""))
        short = formatting.strip(text)
        short = short if len(short) <= 50 else short[:47] + "…"
        line = ev.ChatLine(e.network_id, e.key, "reaction",
                           _('{nick} ha reaccionado {reaction}').format(nick=e.nick, reaction=e.reaction) + (_(' a «{short}» de {nick}').format(short=short, nick=nick) if text else ""),
                           datetime.now(timezone.utc))
        buf.records.append(line)
        self._append_line(buf, line)

    # ------------------------------------------------------- chat context
    def _chat_context(self, pos) -> None:
        anchor = self.chat.anchorAt(pos)
        gpos = self.chat.viewport().mapToGlobal(pos)
        if anchor.startswith("xmsg:"):
            self._message_menu(unquote(anchor[5:]), gpos)
            return
        if anchor.startswith("xnick:") and self.current:
            nick = unquote(anchor[6:])
            buf = self.buffers.get(self.current)
            if buf and buf.is_channel:
                self._user_menu([nick], gpos)
                return
        menu = self.chat.createStandardContextMenu(pos)
        menu.addSeparator()
        sel = self.chat.textCursor().selectedText().replace("\u2068", "").replace("\u2069", "")
        if sel:
            menu.addAction(_("Buscar en el historial"), lambda: self.show_history_search(sel))
        menu.addAction(_("Separar ventana"), self.detach_current)
        menu.addAction(_("Limpiar"), self._clear_current)
        menu.exec(gpos)

    # ---------------------------------------------------------- emoji & colors
    def _show_emoji(self) -> None:
        p = EmojiPicker(self)
        p.picked.connect(lambda ch: (self.input.insert(ch), self.input.setFocus()))
        p.move(self.emoji_button.mapToGlobal(self.emoji_button.rect().topLeft()) - p.rect().bottomLeft())
        p.show()
        p.search.setFocus()

    def _show_colors(self) -> None:
        p = ColorPicker(self)
        p.picked.connect(lambda code: (self.input.insert(code), self.input.setFocus()))
        p.adjustSize()
        p.move(self.color_button.mapToGlobal(self.color_button.rect().topLeft()) - p.rect().bottomLeft())
        p.show()

    def _emoji_completions(self, word: str) -> list[str]:
        if not self.prefs.emoji_completion or not word.startswith(":") or len(word) < 3:
            return []
        return [ch for _name, ch in emoji_search(word[1:], 12)]

    # ------------------------------------------------------------- uploads
    def _filehost(self, nid: str) -> str:
        s = self.manager.sessions.get(nid)
        return s.filehost if s is not None and s.connected else ""

    def _upload_targets(self, nid: str) -> list[tuple[str, object]]:
        """("label", target): the server's file host (soju.im/FILEHOST) and the configured services."""
        from ..core.upload_services import UploadService
        out: list[tuple[str, object]] = []
        if self._filehost(nid):
            out.append((_("Servidor IRC (cuenta de la red)"), "filehost"))
        for d in self.prefs.upload_services:
            s = UploadService.from_dict(d)
            if not s.validate():
                out.append((s.name, s))
        return out

    def _upload_file(self) -> None:
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QMenu
        if not self.current:
            return
        targets = self._upload_targets(self.current[0])
        if not targets:
            QMessageBox.information(self, APP_NAME, _("Este servidor no ofrece subida de archivos y no tienes "
                                                      "servicios de subida configurados (Preferencias → Archivos)."))
            return
        if len(targets) == 1:
            self._upload_to(targets[0][1])
            return
        m = QMenu(self)
        for label, target in targets:
            m.addAction(_("Subir a: {name}").format(name=label), lambda t=target: self._upload_to(t))
        m.exec(QCursor.pos())

    def _upload_to(self, target) -> None:
        from PySide6.QtWidgets import QFileDialog
        if not self.current:
            return
        nid, key = self.current
        path, _u = QFileDialog.getOpenFileName(self, _("Subir archivo"))
        if not path:
            return
        from concurrent.futures import ThreadPoolExecutor
        from pathlib import Path
        from ..core.filehost import UploadError, upload
        from ..core import upload_services
        if target == "filehost":
            endpoint = self._filehost(nid)
            net = self.manager.config.network(nid)
            owner = net.bnc_parent or net.id
            if net.kind == "xbnc":
                user = net.bnc_user
                pw = self.manager.secrets.get(owner, "server_password") or ""
            else:
                user = net.auth_username or net.nick
                pw = self.manager.secrets.get(owner, "auth_password") or ""

            def send():
                return upload(endpoint, Path(path), user, pw)
        else:
            from .dialogs.upload_services import token_owner
            token = self.manager.secrets.get(token_owner(target.name), "upload_token") or ""

            def send():
                return upload_services.upload(target, Path(path), token)
        self.status_text.setText(_("Subiendo {name}…").format(name=Path(path).name))

        def work():
            try:
                return send(), ""
            except (UploadError, OSError) as exc:
                return "", str(exc)

        def done(fut):
            url, err = fut.result()
            QTimer.singleShot(0, lambda: self._upload_done(nid, key, url, err))
        pool = ThreadPoolExecutor(max_workers=1)
        pool.submit(work).add_done_callback(done)
        pool.shutdown(wait=False)

    def _upload_done(self, nid: str, key: str, url: str, err: str) -> None:
        if err:
            QMessageBox.warning(self, APP_NAME, _("No se pudo subir el archivo: {err}").format(err=err))
            return
        self.status_text.setText(_("Archivo subido"))
        if self.current == (nid, key):
            self.input.insert(url + " ")
            self.input.setFocus()

    # ---------------------------------------------------------- xBNC UI
    def _ev_CertificateUntrusted(self, e: ev.CertificateUntrusted) -> None:
        d = e.details or {}
        text = (_('El certificado de <b>{x}:{port}</b> no se ha podido verificar ({x2}).<br/><br/><b>Huella SHA-256</b>:<br/><code>{fingerprint}</code><br/><br/>').format(x=html.escape(e.host), port=e.port, x2=html.escape(e.reason), fingerprint=e.fingerprint)
                + (_('Emitido para: {x}<br/>').format(x=html.escape(d.get('subject', ''))) if d.get("subject") else "")
                + (_('Emitido por: {x}<br/>').format(x=html.escape(d.get('issuer', ''))) if d.get("issuer") else "")
                + (_('Válido hasta: {x}<br/>').format(x=html.escape(d.get('not_after', ''))) if d.get("not_after") else "")
                + _("<br/>Es normal si tu xBNC se instaló con una IP (certificado autofirmado). Compara la huella con la "
                  "que muestra <code>sudo xbncd info</code> o el panel web. Si coincide, puedes confiar en él: xIRC "
                  "solo aceptará exactamente este certificado y te avisará si cambia."))
        box = QMessageBox(QMessageBox.Warning, APP_NAME, text, parent=self)
        trust = box.addButton(_("Confiar en este certificado"), QMessageBox.AcceptRole)
        box.addButton(_("No conectar"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is trust:
            self.manager.trust_certificate(e.network_id, e.host, e.port, e.fingerprint)

    def _xbnc_target(self) -> str | None:
        if not self.current:
            return None
        net = self.manager.config.network(self.current[0])
        if net is None or net.kind != "xbnc":
            QMessageBox.information(self, APP_NAME, _("Selecciona una red conectada a través de xBNC."))
            return None
        return net.id

    def _xbnc_status(self, cmd: str) -> None:
        nid = self._xbnc_target()
        if nid:
            self.manager.execute(nid, SERVER, f"/msg *status {cmd}")
            self.manager.open_query(nid, "*status")

    def _xbnc_add_network(self) -> None:
        nid = self._xbnc_target()
        if not nid:
            return
        name, ok = QInputDialog.getText(self, _("xBNC"), _("Nombre corto de la red (p. ej. examplenet):"))
        if not ok or not name.strip():
            return
        host, ok = QInputDialog.getText(self, _("xBNC"), _("Servidor IRC (p. ej. irc.example.org):"))
        if not ok or not host.strip():
            return
        port, ok = QInputDialog.getInt(self, _("xBNC"), _("Puerto TLS:"), 6697, 1, 65535)
        if not ok:
            return
        name, host = name.strip(), host.strip()
        if any(c in name + host for c in " ;\r\n"):
            QMessageBox.warning(self, APP_NAME, _("Nombre o servidor no válidos"))
            return
        root = self.manager.config.network(nid)
        parent_id = root.bnc_parent or root.id
        s = self.manager.sessions.get(parent_id)
        if s is not None and "soju.im/bouncer-networks" in s.caps_enabled:
            self.manager.session_call(parent_id, "bouncer", "ADDNETWORK", f"name={name};host={host};port={port};tls=1")
        else:
            self.manager.execute(nid, SERVER, f"/msg *status addnetwork {name} {host} +{port}")
            self.manager.open_query(nid, "*status")
            if root.kind == "xbnc" and not root.bnc_all_networks and \
                    not any(n.kind == "xbnc" and n.bnc_network.lower() == name.lower() and n.bnc_user == root.bnc_user
                            for n in self.manager.config.networks):
                # one connection is one network: add the entry for the new network, with the same account
                import copy
                import uuid
                entry = copy.deepcopy(root)
                entry.id = uuid.uuid4().hex[:12]
                entry.name, entry.bnc_network = f"{name} (xBNC)", name
                entry.autojoin, entry.perform, entry.channel_prefs = [], [], {}
                pw = self.manager.secrets.get(root.id, "server_password")
                if pw:
                    self.manager.secrets.set(entry.id, "server_password", pw)
                entry.has_server_password = bool(pw)
                self.manager.config.networks.append(entry)
                self.manager.save_config()
                self.status_text.setText(_("Red añadida en xBNC; xIRC se conectará a «{name}» en unos segundos").format(
                    name=entry.name))
                QTimer.singleShot(4000, lambda i=entry.id: self.connect_network(i))

    def _xbnc_panel(self) -> None:
        nid = self._xbnc_target()
        if nid:
            self.open_xbnc_panel(nid)

    def open_xbnc_panel(self, nid: str) -> None:
        """Open the xBNC panel: the saved address, else the one found on the server (443, 8443, the IRC port)."""
        net = self.manager.config.network(nid)
        root = (self.manager.config.network(net.bnc_parent) if net.bnc_parent else None) or net
        if root.bnc_panel_url:
            QDesktopServices.openUrl(QUrl(root.bnc_panel_url))
            return
        if not root.servers:
            self._ask_panel_url(root, "")
            return
        host, port = root.servers[0].host, root.servers[0].port
        from concurrent.futures import ThreadPoolExecutor
        from ..core import xbnc
        self.status_text.setText(_("Buscando el panel de xBNC en {host}…").format(host=host))
        pool = ThreadPoolExecutor(max_workers=1)
        future = pool.submit(xbnc.find_panel, host, port)
        pool.shutdown(wait=False)
        timer = QTimer(self)

        def check() -> None:
            if not future.done():
                return
            timer.stop()
            timer.deleteLater()
            try:
                url = future.result()
            except Exception:  # find_panel only returns "" on network errors; anything else is a bug
                log.exception("Error buscando el panel de xBNC")
                url = ""
            if url:
                root.bnc_panel_url = url
                self.manager.save_config()
                self.status_text.setText(_("Panel de xBNC encontrado: {url}").format(url=url))
                QDesktopServices.openUrl(QUrl(url))
            else:
                self.status_text.setText("")
                self._ask_panel_url(root, host)

        timer.timeout.connect(check)
        timer.start(100)

    def _ask_panel_url(self, root, host: str) -> None:
        text, ok = QInputDialog.getText(
            self, _("Panel de xBNC"),
            _("No se ha encontrado el panel de xBNC en {host} (puertos 443 y 8443).\n"
              "Escribe su dirección; xIRC la recordará:").format(host=host or "?"),
            text=f"https://{host}/" if host else "https://")
        url = text.strip()
        if not ok or not url:
            return
        if not url.startswith(("https://", "http://")):
            url = "https://" + url
        root.bnc_panel_url = url
        self.manager.save_config()
        QDesktopServices.openUrl(QUrl(url))

    def _xbnc_playbuffer(self) -> None:
        buf = self.buffers.get(self.current) if self.current else None
        nid = self._xbnc_target()
        if not nid or buf is None or buf.kind == BufferKind.SERVER:
            return
        n, ok = QInputDialog.getInt(self, _("xBNC"), _('Mensajes del historial de {name}:').format(name=buf.name), 100, 1, 1000)
        if ok:
            s = self.manager.sessions.get(nid)
            if s is not None and s.has_chathistory:
                self.manager.execute(nid, buf.key, f"/history {n}")
            else:
                self.manager.execute(nid, SERVER, f"/msg *status playbuffer {buf.name} {n}")

    def _ev_ConnectedExtras(self, nid: str) -> None:
        email = self.pending_register.pop(nid, None)
        if email:
            net = self.manager.config.network(nid)
            pw = self.manager.secrets.get(nid, "auth_password")
            if net and pw:
                self.manager.execute(nid, SERVER, f"/msg NickServ REGISTER {pw} {email}")
                self.status_text.setText(_("Registro enviado a NickServ: revisa tu correo para confirmarlo"))
        self.upload_button.setVisible(bool(self.current and self._upload_targets(self.current[0])))

    # --------------------------------------------------------- tools
    def show_history_search(self, text: str = "") -> None:
        from .dialogs.search import SearchDialog
        nid = self.current[0] if self.current else None
        d = SearchDialog(self, text, nid)
        d.show()

    def show_palette(self) -> None:
        from .dialogs.palette import CommandPalette
        p = CommandPalette(self)
        geo = self.geometry()
        p.move(geo.x() + (geo.width() - p.width()) // 2, geo.y() + 80)
        p.show()
        p.edit.setFocus()

    def show_script_editor(self) -> None:
        from .dialogs.script_editor import ScriptEditor
        w = self._tool_windows.get("scripts")
        if w is None:
            w = ScriptEditor(self)
            self._tool_windows["scripts"] = w
        w.show()
        w.raise_()

    def show_themes(self) -> None:
        from .dialogs.themes import ThemeDialog
        ThemeDialog(self).exec()

    def show_channel_ops(self) -> None:
        from .dialogs.channel_ops import ChannelOpsDialog
        buf = self.buffers.get(self.current) if self.current else None
        if buf is None or not buf.is_channel:
            QMessageBox.information(self, APP_NAME, _("Abre un canal para ver sus opciones"))
            return
        d = ChannelOpsDialog(self, buf.network_id, buf.key)
        self._tool_windows[f"ops:{buf.network_id}:{buf.key}"] = d
        d.show()

    def _ev_ListModeEntry(self, e: ev.ListModeEntry) -> None:
        d = self._tool_windows.get(f"ops:{e.network_id}:{self.manager.sessions[e.network_id].buffer_key(e.channel)}") \
            if e.network_id in self.manager.sessions else None
        if d is not None and d.isVisible():
            d.add_entry(e.mode, e.mask, e.setter, e.set_at)

    def _ev_ListModeEnd(self, e: ev.ListModeEnd) -> None:
        pass

    def detach_current(self) -> None:
        if not self.current:
            return
        buf = self.buffers.get(self.current)
        if buf is None:
            return
        from .input_line import InputLine
        from .panels import ChatView
        win = QMainWindow(self)
        win.setWindowTitle(f"{buf.name or self.manager.network_name(buf.network_id)} — {APP_NAME}")
        win.setWindowIcon(self.icon)
        view = ChatView()
        view.setDocument(buf.document)
        view.setFont(self.chat_font())
        view.anchorClicked.connect(self._link_clicked)
        inp = InputLine()
        inp.completion_source = self._completions
        nid, key = buf.network_id, buf.key
        inp.submitted.connect(lambda text: self.manager.execute(nid, key, text))
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.addWidget(view, 1)
        lay.addWidget(inp)
        win.setCentralWidget(central)
        win.resize(700, 480)
        buf.document.contentsChanged.connect(lambda: view.scroll_to_bottom() if view.at_bottom() else None)
        win.show()
        view.scroll_to_bottom()
        self.detached.append(win)

    def _cycle_focus(self) -> None:
        order = [w for w in (self.tree, self.chat, self.input, self.userlist.list) if w.isVisible()]
        cur = QApplication.focusWidget()
        i = order.index(cur) if cur in order else -1
        order[(i + 1) % len(order)].setFocus()

    def announce(self, text: str) -> None:
        """Send a message to screen readers (Qt >= 6.8)."""
        if not self.prefs.screen_reader_announce:
            return
        try:
            from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
            QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(self, text))
        except (ImportError, AttributeError):
            pass

    # ----------------------------------------------------------- lock
    def lock_now(self) -> None:
        from .dialogs.lock import LockDialog, set_lock_password
        if not self.prefs.app_lock_hash:
            if not set_lock_password(self, self.prefs):
                return
            self.manager.save_config()
        self.hide()
        for w in self.detached:
            w.hide()
        dlg = LockDialog(self.prefs, None, QPixmap(str(logo_path(self.colors))).scaledToHeight(48, Qt.SmoothTransformation))
        if dlg.exec():
            self.showNormal()
            for w in self.detached:
                w.show()
        else:
            self.quit_app()

    # --------------------------------------------------------- updates
    def check_updates(self, silent: bool = False) -> None:
        from concurrent.futures import ThreadPoolExecutor
        from ..core.updates import UpdateError, check_for_update
        repo, channel = self.prefs.update_repo, self.prefs.update_channel

        def work():
            try:
                return check_for_update(repo, channel), ""
            except UpdateError as exc:
                return None, str(exc)

        def done(fut):
            info, err = fut.result()
            QTimer.singleShot(0, lambda: self._updates_done(info, err, silent))
        pool = ThreadPoolExecutor(max_workers=1)
        pool.submit(work).add_done_callback(done)
        pool.shutdown(wait=False)

    def _updates_done(self, info, err: str, silent: bool) -> None:
        if err:
            if not silent:
                QMessageBox.warning(self, APP_NAME, _('No se pudo comprobar si hay actualizaciones:\n{err}').format(err=err))
            return
        if info is None:
            if not silent:
                QMessageBox.information(self, APP_NAME, _('Tienes la última versión ({version}).').format(version="v" + __version__))
            return
        from ..core.selfupdate import plan_for
        from ..core.updates import public_keys, UpdateError as _UE
        plan = plan_for(info.version, info.assets)      # the package this installation needs (Windows, macOS…)
        try:
            signed = bool(public_keys(self.prefs.update_public_key))
        except _UE:
            signed = False
        d = NotesDialog(self, _("Hay una nueva versión de xIRC: {new} (tienes {cur})").format(
            new="v" + info.version.removeprefix("v"), cur="v" + __version__), info.notes or _("Esta versión no incluye notas."),
            _("La descarga se comprueba con SHA-256 y con la firma de los responsables de xIRC.") if signed else
            _("La descarga se comprueba con SHA-256. Esta instalación no tiene clave de firma configurada."))
        install = d.add_button(_("Instalar ahora"), default=True) if plan.kind != "manual" else None
        page = d.add_button(_("Ver la versión"))
        d.add_button(_("Más tarde"))
        d.exec()
        if install is not None and d.clicked is install:
            self._install_update(info, plan)
        elif d.clicked is page and info.url:
            QDesktopServices.openUrl(QUrl(info.url))

    def show_whats_new(self) -> None:
        """What changed in this version: its section of the changelog, in your language when there is one."""
        from .theme import RESOURCES
        try:
            from ..i18n import language
            localized = RESOURCES / f"CHANGELOG.{language()}.md"
            text = (localized if localized.exists() else RESOURCES / "CHANGELOG.md").read_text(encoding="utf-8")
            text = changelog_section(text, __version__) or text
        except OSError:
            text = _("No se encontró el registro de cambios.")
        d = NotesDialog(self, _("Novedades de xIRC {v}").format(v="v" + __version__), text, "")
        d.add_button(_("Cerrar"), default=True)
        d.exec()

    def check_plugin_updates(self, silent: bool = True) -> None:
        """Look in the plugin catalog (GitHub) for newer versions of the plugins you have. Those that ask for no
        new permission are installed by themselves (Preferences → Advanced); the others wait for you."""
        from concurrent.futures import ThreadPoolExecutor
        from ..core.plugin_catalog import CatalogError, fetch_index, install, updates_for
        host = self.manager.plugins
        installed = {pid: (p.version, p.path) for pid, p in host.plugins.items()}
        directory, url, auto = host.directory, self.prefs.plugin_catalog_url, self.prefs.plugin_auto_update
        if not installed or directory is None:
            if not silent:
                self.status_text.setText(_("No tienes plugins del catálogo instalados"))
            return

        def work():
            try:
                return check(url, installed)
            except Exception as exc:     # noqa: BLE001 - shown in the status bar, never lost with the thread
                log.exception("plugin updates")
                return [], [], str(exc)

        def check(url, installed):
            try:
                ups = updates_for(fetch_index(url), installed)
            except CatalogError as exc:
                return [], [], str(exc)
            done, waiting = [], []
            for u in ups:
                if auto and u.automatic:
                    try:
                        install(u.entry, directory)
                        done.append(u)
                        continue
                    except CatalogError as exc:
                        log.warning("plugin %s: %s", u.entry.id, exc)
                waiting.append(u)
            return done, waiting, ""

        def finished(fut):
            done, waiting, err = fut.result()
            for u in done:
                self.manager.plugin_call("reload", u.entry.id)
            parts = []
            if done:
                parts.append(_("Plugins actualizados: {list}").format(
                    list=", ".join(f"{u.entry.name} {u.entry.version}" for u in done)))
            if waiting:
                parts.append(_("Hay versiones nuevas de {list}: actualízalos en Herramientas → Plugins → Catálogo")
                             .format(list=", ".join(u.entry.name for u in waiting)))
            if err and not silent:
                parts.append(_("No se pudo abrir el catálogo: {err}").format(err=err))
            if not parts and not silent:
                parts.append(_("Tus plugins están al día"))
            if parts:
                self.status_text.setText(" · ".join(parts))
        fut = ThreadPoolExecutor(max_workers=1).submit(work)
        fut.add_done_callback(lambda f: QTimer.singleShot(0, self, lambda: finished(f)))

    def _install_update(self, info, plan) -> None:
        """Download the package of this installation, check SHA-256 and the signature, and put it in place."""
        from ..core.selfupdate import apply
        from ..core.updates import UpdateError, download_verified
        self.status_text.setText(_("Descargando y verificando la actualización…"))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            folder = self.paths.data / "updates"
            path = download_verified(info, plan.asset, folder, self.prefs.update_public_key)
            message = apply(plan, path, folder / "work")
        except (UpdateError, OSError) as exc:
            QApplication.restoreOverrideCursor()
            self.status_text.setText(_("No se pudo instalar la actualización"))
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, APP_NAME, _("xIRC {v} está listo ({how}). {next}").format(
            v="v" + info.version.removeprefix("v"),
            how=_("firma verificada") if info.signed else _("suma SHA-256 verificada"), next=message))
        if plan.restart:
            self.quit_app()          # the helper is waiting for xIRC to close


class NotesDialog(QDialog):
    """Release notes / changelog rendered from Markdown, with custom buttons."""

    def __init__(self, parent, title: str, markdown: str, footer: str):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.resize(640, 520)
        lay = QVBoxLayout(self)
        head = QLabel(title)
        head.setStyleSheet("font-weight:700; font-size:13pt")
        head.setWordWrap(True)
        lay.addWidget(head)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        view.setMarkdown(markdown)
        lay.addWidget(view, 1)
        if footer:
            f = QLabel(footer)
            f.setObjectName("muted")
            f.setWordWrap(True)
            lay.addWidget(f)
        self.buttons = QHBoxLayout()
        self.buttons.addStretch(1)
        lay.addLayout(self.buttons)
        self.clicked = None

    def add_button(self, text: str, default: bool = False):
        b = QPushButton(text)
        b.setDefault(default)
        b.clicked.connect(lambda _c=False, b=b: (setattr(self, "clicked", b), self.accept()))
        self.buttons.addWidget(b)
        return b
