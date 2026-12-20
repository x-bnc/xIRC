"""Turns chat lines into safe HTML for the chat view.

Everything coming from the network is HTML-escaped; only the markup generated
here (spans, links with whitelisted schemes) reaches the text widget.
"""
from __future__ import annotations

import html
import re
from datetime import datetime
from urllib.parse import quote

from ..config.settings import Preferences
from ..protocol import formatting
from .theme import Colors, nick_color
from ..i18n import _

URL_RE = re.compile(r"""(?i)\b((?:https?|ftp|ircs?)://[^\s<>"'\x00-\x1f]+|www\.[^\s<>"'\x00-\x1f]+)""")
CHAN_RE = re.compile(r"(?<![\w&#])(#[^\s,\x07\x00-\x1f<>\"']{1,64})")
TRAILING = ".,;:!?)]}'\""

SAFE_SCHEMES = ("http://", "https://", "ftp://", "irc://", "ircs://")

BIDI_FSI = "\u2068"     # first strong isolate
BIDI_PDI = "\u2069"     # pop directional isolate
AVATAR_D = 28      # avatar circle diameter (px)
AVATAR_W = 40      # avatar column width: the message text starts here, under the nick
SMALL_EVENTS = {"join", "part", "quit", "kick", "mode", "nick", "topic", "invite", "ctcp", "reaction"}


def _trim_url(url: str) -> tuple[str, str]:
    tail = ""
    while url and url[-1] in TRAILING:
        if url[-1] == ")" and url.count("(") >= url.count(")"):
            break
        tail = url[-1] + tail
        url = url[:-1]
    return url, tail


def linkify(text: str, link_color: str) -> str:
    """Escape *text* and turn URLs and channel names into anchors."""
    out = []
    pos = 0
    for m in URL_RE.finditer(text):
        out.append(_linkify_channels(text[pos:m.start()], link_color))
        url, tail = _trim_url(m.group(1))
        href = url if url.lower().startswith(SAFE_SCHEMES) else "http://" + url
        out.append(f'<a href="{html.escape(href, quote=True)}" style="color:{link_color}">{html.escape(url)}</a>')
        out.append(html.escape(tail))
        pos = m.start() + len(m.group(1))
    out.append(_linkify_channels(text[pos:], link_color))
    return "".join(out)


def _linkify_channels(text: str, link_color: str) -> str:
    out = []
    pos = 0
    for m in CHAN_RE.finditer(text):
        chan, tail = _trim_url(m.group(1))
        if len(chan) < 2:
            continue
        out.append(html.escape(text[pos:m.start()]))
        out.append(f'<a href="xchan:{quote(chan, safe="")}" style="color:{link_color};text-decoration:none">'
                   f'{html.escape(chan)}</a>{html.escape(tail)}')
        pos = m.start() + len(m.group(1))
    out.append(html.escape(text[pos:]))
    return "".join(out)


def format_text(text: str, colors: Colors, render_colors: bool = True) -> str:
    parts = []
    for span in formatting.parse(text):
        body = linkify(span.text, colors.link)
        st = span.style
        if st.plain or not render_colors and not (st.bold or st.italic or st.underline or st.strike):
            parts.append(body)
            continue
        css = []
        if st.bold:
            css.append("font-weight:700")
        if st.italic:
            css.append("font-style:italic")
        deco = [d for d, on in (("underline", st.underline), ("line-through", st.strike)) if on]
        if deco:
            css.append("text-decoration:" + " ".join(deco))
        if st.monospace:
            css.append("font-family:monospace")
        if render_colors:
            fg, bg = (st.bg, st.fg) if st.reverse else (st.fg, st.bg)
            if st.reverse and not fg and not bg:
                fg, bg = colors.base, colors.text
            if fg:
                css.append(f"color:{fg}")
            if bg:
                css.append(f"background-color:{bg}")
        parts.append(f'<span style="{";".join(css)}">{body}</span>')
    return "".join(parts)


def render_line(*, kind: str, text: str, nick: str, prefix: str, time: datetime, self_msg: bool,
                highlight: bool, history: bool, prefs: Preferences, colors: Colors, msgid: str = "",
                reply: tuple[str, str] | None = None, grouped: bool = False, preview_link: str = "",
                encrypted: bool = False) -> str:
    """HTML for one chat line. *reply* = (nick, text) of the message being answered."""
    try:
        stamp = time.astimezone().strftime(prefs.timestamp_format)
    except (ValueError, OSError):
        stamp = time.strftime("%H:%M")
    stamp_html = html.escape(stamp)
    if msgid:
        stamp_html = (f'<a href="xmsg:{quote(msgid, safe="")}" style="color:{colors.timestamp};'
                      f'text-decoration:none">{stamp_html}</a>')
    else:
        stamp_html = f'<span style="color:{colors.timestamp}">{stamp_html}</span>'
    body = format_text(text, colors, prefs.render_irc_colors)
    if encrypted:
        body = (f'<span style="color:{colors.accent};font-size:small" title="{_("Cifrado con FiSH")}">🔒</span>'
                f'&nbsp;{body}')
    if body and not body.isascii():
        # Unicode bidi isolate: a right-to-left message (Arabic, Hebrew...) keeps its own direction,
        # punctuation and numbers, while the line around it (time, nick) stays in place.
        body = f"{BIDI_FSI}{body}{BIDI_PDI}"
    if preview_link:
        body += (f'&nbsp; <a href="xpreview:{quote(preview_link, safe="")}" style="color:{colors.accent};'
                 f'text-decoration:none;font-size:small">↗&nbsp;{_("vista previa")}</a>')
    pre = ""
    nick_anchor = ""
    ncol = colors.text
    if nick:
        ncol = colors.self_nick if self_msg else (nick_color(nick, colors) if prefs.colored_nicks else colors.text)
        shown_prefix = prefix if prefs.show_mode_prefix else ""
        pcol = prefs.prefix_colors.get(shown_prefix, ncol) if shown_prefix else ncol
        pre = f'<span style="color:{pcol}">{html.escape(shown_prefix)}</span>' if shown_prefix else ""
        nick_anchor = (f'<a href="xnick:{quote(nick, safe="")}" style="color:{ncol};text-decoration:none;'
                       f'font-weight:600">{html.escape(nick)}</a>')
    quote_html = ""
    if reply:
        rn, rt = reply
        short = formatting.strip(rt)
        short = short if len(short) <= 80 else short[:77] + "…"
        quote_html = (f'<span style="color:{colors.muted}">↪ {html.escape(rn)}: «{html.escape(short)}»</span><br/>')
    modern = prefs.message_style == "modern"
    indent = AVATAR_W if prefs.show_avatars else 0
    if modern and kind in ("privmsg", "action") and nick:
        inner = body if kind == "privmsg" else f'<i style="color:{colors.action}">{body}</i>'
        style = f"margin-left:{indent}px;margin-bottom:0;"
        if highlight:
            style += f"background-color:{colors.highlight_bg};"
        if history:
            style += f"color:{colors.muted};"
        if grouped:
            return f'<p style="{style}margin-top:1px">{quote_html}{inner}</p>'
        avatar = (f'<img src="avatar:{quote(nick.lower(), safe="")}" width="{AVATAR_W}" height="{AVATAR_D}" '
                  f'style="vertical-align:middle"/>' if prefs.show_avatars else "")
        head = (f'{avatar}{pre}{nick_anchor}&nbsp;&nbsp;<span style="font-size:small">{stamp_html}</span>')
        # hanging indent: the avatar sits in the margin, nick and text share the same left edge
        return (f'<p style="{style}margin-top:10px;text-indent:-{indent}px">{head}<br/>'
                f'{quote_html}{inner}</p>')
    if modern:
        # events in the modern style: small, muted, aligned with the messages, no timestamp column
        content = _event_content(kind, body, nick, nick_anchor, colors)
        extra = f"background-color:{colors.highlight_bg};" if highlight else ""
        size = "font-size:small;" if kind in SMALL_EVENTS else ""
        return (f'<p style="margin-left:{indent}px;margin-top:3px;margin-bottom:0;{size}{extra}">'
                f'{quote_html}{content}</p>')
    ts = f"{stamp_html}&nbsp; " if prefs.show_timestamps else ""
    if kind == "privmsg":
        fmt = prefs.nick_format if "{nick}" in prefs.nick_format else "<{nick}>"
        before, _u, after = fmt.partition("{nick}")
        content = (f'<span style="color:{colors.muted}">{html.escape(before)}</span>{pre}{nick_anchor}'
                   f'<span style="color:{colors.muted}">{html.escape(after)}</span> {body}')
    elif kind == "action":
        content = f'<span style="color:{colors.action}">*&nbsp;{pre}{nick_anchor} <i>{body}</i></span>'
    elif kind == "notice":
        content = (f'<span style="color:{colors.notice}">-{nick_anchor}-</span> {body}' if nick
                   else f'<span style="color:{colors.notice}">{body}</span>')
    elif kind == "join":
        content = f'<span style="color:{colors.join}">→ {body}</span>'
    elif kind in ("part", "quit", "kick"):
        content = f'<span style="color:{colors.part}">← {body}</span>'
    elif kind == "error":
        content = f'<span style="color:{colors.error}">⚠ {body}</span>'
    elif kind in ("mode", "nick", "topic", "invite", "ctcp", "whois", "reaction"):
        content = f'<span style="color:{colors.muted}">• {body}</span>'
    elif kind == "motd":
        content = f'<span style="color:{colors.text}">{body}</span>'
    else:
        content = f'<span style="color:{colors.muted}">{body}</span>'
    style_extra = ""
    if highlight:
        style_extra = f"background-color:{colors.highlight_bg};"
    if history:
        style_extra += "color:" + colors.muted + ";"
    if quote_html:
        content = quote_html + (("&nbsp;" * 8) if prefs.show_timestamps else "") + content
    return f'<div style="{style_extra}">{ts}{content}</div>'


def _event_content(kind: str, body: str, nick: str, nick_anchor: str, colors: Colors) -> str:
    if kind == "notice":
        return (f'<span style="color:{colors.notice}">-{nick_anchor}-</span> {body}' if nick
                else f'<span style="color:{colors.notice}">{body}</span>')
    if kind == "join":
        return f'<span style="color:{colors.join}">→ {body}</span>'
    if kind in ("part", "quit", "kick"):
        return f'<span style="color:{colors.part}">← {body}</span>'
    if kind == "error":
        return f'<span style="color:{colors.error}">⚠ {body}</span>'
    if kind == "motd":
        return f'<span style="color:{colors.text}">{body}</span>'
    return f'<span style="color:{colors.muted}">{body}</span>'


def render_joinpart_summary(events: list, colors: Colors, prefs: Preferences) -> str:
    """One line summarising consecutive joins/parts/quits."""
    joins = [e.nick for e in events if e.kind == "join"]
    leaves = [e.nick for e in events if e.kind in ("part", "quit")]

    def names(lst: list[str]) -> str:
        uniq = list(dict.fromkeys(lst))
        shown = ", ".join(uniq[:5]) + (f" y {len(uniq) - 5} más" if len(uniq) > 5 else "")
        return html.escape(shown)
    parts = []
    if joins:
        parts.append(f'<span style="color:{colors.join}">→ {len(joins)} {"entrada" if len(joins) == 1 else "entradas"}'
                     f' ({names(joins)})</span>')
    if leaves:
        parts.append(f'<span style="color:{colors.part}">← {len(leaves)} {"salida" if len(leaves) == 1 else "salidas"}'
                     f' ({names(leaves)})</span>')
    if prefs.message_style == "modern":
        indent = AVATAR_W if prefs.show_avatars else 0
        return (f'<p style="margin-left:{indent}px;margin-top:3px;margin-bottom:0;font-size:small">'
                f'{" · ".join(parts)}</p>')
    ts = ""
    if prefs.show_timestamps:
        try:
            stamp = events[-1].time.astimezone().strftime(prefs.timestamp_format)
        except (ValueError, OSError):
            stamp = ""
        ts = f'<span style="color:{colors.timestamp}">{html.escape(stamp)}</span>&nbsp; '
    return f'<div>{ts}{" · ".join(parts)}</div>'
