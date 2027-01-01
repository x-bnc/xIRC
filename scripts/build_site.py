#!/usr/bin/env python3
"""Builds the xIRC website (https://irc.xbnc.org) from this repository.

    python scripts/build_site.py [--out site] [--url https://irc.xbnc.org] [--check]

- ``/`` and ``/es/``: the landing page in English and Spanish (texts in ``website/content.py``).
- ``/wiki/…`` and ``/es/wiki/…``: the documentation of the repository (README, INSTALL, docs/…) converted to
  HTML with the website's design. The documentation stays the only source: nothing is written by hand on the
  website.
- ``sitemap.xml``, ``robots.txt``, ``404.html``, the search index, the icons and the web manifest.

``--check`` fails if any internal link or anchor of the result does not exist, if a page has no title or
description, or if the Content-Security-Policy of ``website/server/`` does not allow the inline script.
It needs ``Markdown`` and ``pillow`` (``requirements-site.txt``).
"""
from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.exit("scripts/build_site.py needs Python 3.11 or later (see requirements-site.txt)")

import argparse
import ast
import base64
import datetime as dt
import hashlib
import html
import json
import posixpath
import re
import shutil
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import markdown
from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "website"
sys.path.insert(0, str(WEB))
from content import DESCRIPTIONS, GA_ID, PAGES, PRIVACY_SLUG, SITE_LANGS, TITLES, WIKI_LANGS, T  # noqa: E402

REPO = "x-bnc/xIRC"
GITHUB = f"https://github.com/{REPO}"
XBNC_URL = "https://xbnc.org"
LANGS = WIKI_LANGS          # the wiki; the landing page is in SITE_LANGS
CURRENT = ' aria-current="page"'
# The layout of the generated website: the same as the other xBNC websites, uploaded as it is to the web root.
LAYOUT = sorted([".htaccess", "404.html", "css/", "favicon.ico", "fonts/", "images/", "index.html", "js/", "privacy/", "robots.txt",
                 "site.webmanifest", "sitemap.xml", "wiki/"] + [f"{lang}/" for lang in SITE_LANGS if lang != "en"])

# Runs before the first paint: chooses the theme (saved choice, else the system's) and marks that JavaScript
# works. It is the only inline script: website/server/ allows exactly this one by its SHA-256 hash.
THEME_JS = ("(function(){var d=document.documentElement,t;d.classList.add('js');"
            "try{t=localStorage.getItem('xirc-theme')}catch(e){}"
            "if(t!=='light'&&t!=='dark'){t=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'}"
            "d.setAttribute('data-theme',t)})();")
THEME_JS_HASH = "sha256-" + base64.b64encode(hashlib.sha256(THEME_JS.encode()).digest()).decode()

ICONS = {  # 24×24 stroke icons (own drawings)
    "bnc": '<path d="M4 7h16M4 12h16M4 17h10"/><circle cx="18" cy="17" r="2"/>',
    "plug": '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0V8zM12 17v4"/>',
    "code": '<path d="m8 8-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4V5z"/><path d="M8 9.5h8M8 12.5h5"/>',
    "lock": '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    "bolt": '<path d="M13 3 5 14h6l-1 7 8-11h-6l1-7z"/>',
    "puzzle": '<path d="M10 4a2 2 0 1 1 4 0v2h4v4h-2a2 2 0 1 0 0 4h2v4h-4v-2a2 2 0 1 0-4 0v2H6v-4h2a2 2 0 1 0 0-4H6V6h4V4z"/>',
    "palette": '<path d="M12 3a9 9 0 1 0 0 18c1.2 0 2-.8 2-1.8 0-1.3-1.2-1.7-1.2-2.9 0-1 .8-1.8 1.9-1.8H17a4 4 0 0 0 4-4C21 6.4 17 3 12 3z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="14.5" cy="7" r="1"/>',
    "server": '<rect x="4" y="4" width="16" height="7" rx="1.5"/><rect x="4" y="13" width="16" height="7" rx="1.5"/><path d="M8 7.5h.01M8 16.5h.01"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
    "shield": '<path d="M12 3 5 6v5c0 4.5 3 8.3 7 10 4-1.7 7-5.5 7-10V6l-7-3z"/><path d="m9 12 2 2 4-4"/>',
    "key": '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M16 7l3 3M14 9l2 2"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "moon": '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z"/>',
    "github": '<path d="M9 19c-4 1.3-4-2-6-2.5M15 21v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12 12 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
    "download": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "book": '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2V5z"/><path d="M4 19a2 2 0 0 1 2-2h13"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "left": '<path d="m15 6-6 6 6 6"/>',
    "right": '<path d="m9 6 6 6-6 6"/>',
    "windows": '<path d="M3 5.5 10.5 4.5v7H3zM12 4.3 21 3v8.5h-9zM3 12.5h7.5v7L3 18.5zM12 12.5h9V21l-9-1.3z"/>',
    "apple": '<path d="M16.5 12.6c0-2.3 1.9-3.4 2-3.5-1.1-1.6-2.8-1.8-3.4-1.8-1.4-.1-2.8.9-3.5.9s-1.8-.9-3-.8a4.5 4.5 0 0 0-3.8 2.3c-1.6 2.8-.4 7 1.2 9.3.8 1.1 1.7 2.4 2.9 2.3 1.2 0 1.6-.7 3-.7s1.8.7 3 .7c1.3 0 2.1-1.1 2.8-2.3a10 10 0 0 0 1.3-2.6 4 4 0 0 1-2.5-3.8zM14.2 5.8c.6-.8 1.1-1.9 1-3-.9 0-2.1.6-2.7 1.4-.6.7-1.1 1.8-1 2.9 1 .1 2.1-.5 2.7-1.3z"/>',
    "linux": '<path d="M12 3c-2 0-3 1.7-3 4 0 1.6-.6 2.5-1.6 4C6.2 12.8 5 15 5 17c0 1.1.6 1.6 1.5 2l2 1c.7.4 1.6.2 2-.4h3c.4.6 1.3.8 2 .4l2-1c.9-.4 1.5-.9 1.5-2 0-2-1.2-4.2-2.4-6C15.6 9.5 15 8.6 15 7c0-2.3-1-4-3-4z"/><path d="M10.5 7.5h.01M13.5 7.5h.01M11 10h2"/>',
    "python": '<path d="M12 3c-4 0-4 1.6-4 3v2h4v1H6c-1.7 0-3 1.5-3 4s1.3 4 3 4h2v-2.5c0-1.5 1.2-2.5 2.5-2.5h3c1.4 0 2.5-1.1 2.5-2.5V6c0-1.5-1.3-3-4-3zM10 5.5h.01"/><path d="M12 21c4 0 4-1.6 4-3v-2h-4v-1h6c1.7 0 3-1.5 3-4s-1.3-4-3-4h-2v2.5c0 1.5-1.2 2.5-2.5 2.5h-3C9.1 12 8 13.1 8 14.5V18c0 1.5 1.3 3 4 3zM14 18.5h.01"/>',
}


def icon(name: str, cls: str = "icon") -> str:
    return (f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" '
            f'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            f'{ICONS[name]}</svg>')


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def rich(s: str) -> str:
    """Escaped text in which `backticks` become inline code (landing texts)."""
    return re.sub(r"`([^`]+)`", r'<code class="cmd">\1</code>', esc(s))


def version() -> str:
    m = re.search(r'^__version__ = "([^"]+)"', (ROOT / "src/xirc/__init__.py").read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit("no __version__ in src/xirc/__init__.py")
    return m.group(1)


def author(field: str = "AUTHOR") -> str:
    """The author (AUTHOR: the full name, in the copyright line; AUTHOR_NICK: the nick), from src/xirc/__init__.py."""
    m = re.search(rf'^{field} = "([^"]+)"', (ROOT / "src/xirc/__init__.py").read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit(f"no {field} in src/xirc/__init__.py")
    return m.group(1)


def release_date(v: str) -> str:
    m = re.search(r"^## \[" + re.escape(v) + r"\] — (\d{4}-\d{2}-\d{2})", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit(f"CHANGELOG.md has no section for {v}")
    return m.group(1)


def gh_slug(value: str, separator: str = "-") -> str:
    """Heading ids the way GitHub makes them, so the links between documents keep working."""
    value = unicodedata.normalize("NFC", value).strip().lower()
    value = re.sub(r"[^\w\- ]", "", value)
    return value.replace(" ", separator)


def plain(s: str) -> str:
    return " ".join(unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode().split())


# ============================================================================================ documents

LOCAL_URL = re.compile(r'((?:href|src|data-index)=")(/(?!/)[^"]*)"')


def relative_links(page_html: str, page: str) -> str:
    """Root links ("/css/site.css") made relative to the page ("../../css/site.css").

    The website then works from any folder: on the server and opened from the disk. The 404 page keeps root
    links, because the server shows it at any address.
    """
    base = posixpath.dirname(page)

    def sub(m: re.Match) -> str:
        target, _, anchor = m.group(2).partition("#")
        rel = posixpath.relpath(target, base) if target != base else "."
        if target.endswith("/") and not rel.endswith("/"):
            rel += "/"
        if rel == "./" and anchor:
            rel = ""
        return f'{m.group(1)}{rel}{"#" + anchor if anchor else ""}"'

    root = posixpath.relpath("/", base) + "/" if base != "/" else ""
    page_html = page_html.replace("<html ", f'<html data-root="{root}" ', 1)
    return LOCAL_URL.sub(sub, page_html)


LIST_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d+\.)\s")


def github_lists(text: str) -> str:
    """Lists written for GitHub, made readable by Python-Markdown.

    GitHub accepts a list right after a line of text and nested items indented by 2 or 3 spaces; Python-Markdown
    needs a blank line before the list and 4 spaces. Code blocks are left as they are.
    """
    out: list[str] = []
    fence = in_list = item_para = False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
            out.append(line)
            continue
        if not fence:
            m = LIST_ITEM.match(line)
            prev = out[-1] if out else ""
            indent = len(line) - len(line.lstrip(" "))
            if m and 1 <= indent <= 3 and prev.strip():
                line = "    " + line.lstrip()  # a nested item
            elif m and not indent and prev.strip() and not LIST_ITEM.match(prev) \
                    and not prev.startswith((" ", "|", "#")):
                out.append("")  # a list right after a paragraph
            elif in_list and not m and 1 <= indent <= 3 and not prev.strip():
                line = "    " + line.lstrip()  # another paragraph of the same list item
                item_para = True
            if m and not indent and item_para and prev.strip():
                out.append("")  # the next item after such a paragraph
            if m:
                item_para = False
            if m and not indent:
                in_list = True
            elif line.strip() and not indent and not m:
                in_list = False
        out.append(line)
    return "\n".join(out)


def count_list_items(text: str) -> int:
    body = re.sub(r"```.*?```", "", text, flags=re.S)
    return len(re.findall(r"^\s*(?:[-*+]|\d+\.) ", body, re.M))

# ------------------------------------------------------------------------------------ 301 redirects
# One set of rules, written into website/server/htaccess, irc.xbnc.org-apache.conf and irc.xbnc.org.conf between
# the markers below (python scripts/build_site.py --server-confs). --check fails if a file has other rules.
REDIRECT_BEGIN = "# >>> 301 redirects: generated by scripts/build_site.py --server-confs (do not edit by hand)"
REDIRECT_END = "# <<< 301 redirects"
DOWNLOAD_WORDS = {"en": "downloads?", "es": "descargas?", "fr": "telechargements?", "de": "downloads?",
                  "pt": "downloads?", "it": "download"}


def redirect_rules() -> list[tuple[str, str, bool]]:
    """(path pattern without the first "/", target, case-insensitive). Order matters: the first match wins."""
    rules: list[tuple[str, str, bool]] = [
        (r"en/?", "/", False),                         # English lives at the root
        (r"en/(.+)", "/$1", False),
    ]
    # document names from the repository (GitHub links, old bookmarks): /docs/NETWORKS.md -> /wiki/networks/
    specific, generic = [], []
    for _sec, slug, en, es in PAGES:
        en_url, es_url = Site.wiki_url("en", slug), Site.wiki_url("es", slug)
        en_dir, en_name = posixpath.split(en)
        es_dir, es_name = posixpath.split(es)
        if en_dir not in ("", "docs"):                  # e.g. plugins-catalog/README.md
            specific.append((rf"(?:wiki/)?{re.escape(en)}", en_url, True))
            specific.append((rf"(?:es/)?(?:wiki/)?{re.escape(es)}", es_url, True))
            continue
        generic.append((rf"(?:wiki/)?(?:docs/)?{re.escape(en_name)}", en_url, True))
        if es_dir.endswith("es"):                       # docs/es/NETWORKS.md
            generic.append((rf"(?:es/)?(?:wiki/)?(?:docs/)?es/{re.escape(es_name)}", es_url, True))
            generic.append((rf"es/(?:wiki/)?(?:docs/)?{re.escape(es_name)}", es_url, True))
        else:                                           # README.es.md
            generic.append((rf"(?:es/)?(?:wiki/)?{re.escape(es_name)}", es_url, True))
    rules += specific + generic
    rules.append((r"wiki/es/?(.*)", "/es/wiki/$1", False))  # the Spanish wiki is /es/wiki/
    # short addresses people type
    for lang in SITE_LANGS:
        home = Site.home_url(lang)
        base = "" if lang == "en" else f"{lang}/"
        rules.append((rf"{base}{DOWNLOAD_WORDS[lang]}/?", home + "#download", True))
        rules.append((rf"{base}(?:docs|documentation|documentacion)/?", Site.wiki_url(lang), True))
        rules.append((rf"{base}cookies/?", Site.privacy_url(lang), True))
        if PRIVACY_SLUG[lang] != "privacy":
            rules.append((rf"{base}privacy/?", Site.privacy_url(lang), True))
    rules += [(r"changelog/?", Site.wiki_url("en", "changelog"), True),
              (r"(?:github|source)/?", GITHUB, True)]
    return rules


def apache_redirects(vhost: bool) -> str:
    """Rules for .htaccess (per directory) or for the <VirtualHost> (paths start with "/")."""
    lead = "^/" if vhost else "^"
    exists = "%{DOCUMENT_ROOT}%{REQUEST_URI}" if vhost else "%{REQUEST_FILENAME}"
    out = [REDIRECT_BEGIN,
           "# /index.html and /folder/index.html -> the folder itself",
           r"RewriteCond %{THE_REQUEST} \s/+((?:[^\s?]*/)?)index\.html[\s?]",
           "RewriteRule ^ /%1 [R=301,L]",
           "# old page names ending in .html -> the folder of the page",
           f"RewriteCond {exists} !-f",
           rf"RewriteRule {lead}(.+)\.html$ /$1/ [R=301,L]"]
    for pattern, target, nocase in redirect_rules():
        out.append(f"RewriteRule {lead}{pattern}$ {target} [R=301,L,NE{',NC' if nocase else ''}]")
    out.append(REDIRECT_END)
    return "\n".join(out)


def nginx_redirects() -> str:
    out = [REDIRECT_BEGIN,
           "# /index.html and /folder/index.html -> the folder itself",
           r'if ($request_uri ~ "^(/(?:[^?]*/)?)index\.html(\?.*)?$") { return 301 $1$2; }']
    for pattern, target, nocase in redirect_rules():
        out.append(f'rewrite "{"(?i)" if nocase else ""}^/{pattern}$" {target} permanent;')
    out += ["# old page names ending in .html -> the folder of the page",
            "location ~ \\.html$ {",
            "    try_files $uri @no_html;",
            '    add_header Cache-Control "no-cache";',
            "    include snippets/irc.xbnc.org-headers.conf;",
            "}",
            "location @no_html { rewrite ^(.+)\\.html$ $1/ permanent; }",
            REDIRECT_END]
    return "\n".join(out)


SERVER_FILES = {"htaccess": lambda: apache_redirects(False), "irc.xbnc.org-apache.conf": lambda: apache_redirects(True),
                "irc.xbnc.org.conf": nginx_redirects}


def sync_server_confs(write: bool) -> list[str]:
    """Write (or check) the generated block of every server file."""
    problems = []
    for name, make in SERVER_FILES.items():
        path = WEB / "server" / name
        text = path.read_text(encoding="utf-8")
        if REDIRECT_BEGIN not in text or REDIRECT_END not in text:
            problems.append(f"website/server/{name}: the 301 redirects block is missing")
            continue
        a = text.index(REDIRECT_BEGIN)
        b = text.index(REDIRECT_END) + len(REDIRECT_END)
        indent = text[text.rindex("\n", 0, a) + 1:a]
        block = "\n".join((indent + line) if i and line else line for i, line in enumerate(make().split("\n")))
        if text[a:b] != block:
            if write:
                path.write_text(text[:a] + block + text[b:], encoding="utf-8")
            else:
                problems.append(f"website/server/{name}: the 301 redirects are out of date "
                                "(run python scripts/build_site.py --server-confs)")
    return problems


class Site:
    def __init__(self, out: Path, url: str):
        self.out = out
        self.url = url.rstrip("/")
        self.version = version()
        self.author = author()
        self.author_nick = author("AUTHOR_NICK")
        self.date = release_date(self.version)
        self.pages: dict[str, list[dict]] = {lang: [] for lang in LANGS}
        self.src_to_url: dict[str, str] = {}
        self.links: list[tuple[str, str, str]] = []  # (page url, target url, anchor)
        self.ids: dict[str, set[str]] = {}
        self.images: dict[str, tuple[str, int, int]] = {}
        self.assets: dict[str, str] = {}
        self.errors: list[str] = []
        self.url_title: dict[str, str] = {}
        self.catalogs: dict[str, dict[str, str]] = {}
        for lang in LANGS:
            for _sec, slug, en, es in PAGES:
                src = en if lang == "en" else es
                self.src_to_url[src] = self.wiki_url(lang, slug)
                m = re.search(r"^# (.+)$", (ROOT / src).read_text(encoding="utf-8"), re.M)
                self.url_title[self.wiki_url(lang, slug)] = TITLES.get(src) or (m.group(1).replace("`", "").strip() if m else slug)

    @staticmethod
    def wiki_lang(lang: str) -> str:
        """The wiki is in English and Spanish: the other languages use the English wiki."""
        return lang if lang in LANGS else "en"

    @classmethod
    def wiki_url(cls, lang: str, slug: str = "") -> str:
        base = "/wiki/" if cls.wiki_lang(lang) == "en" else f"/{cls.wiki_lang(lang)}/wiki/"
        return base + (slug + "/" if slug else "")

    @staticmethod
    def privacy_url(lang: str) -> str:  # also used by the redirect rules, before any Site exists
        return ("/" if lang == "en" else f"/{lang}/") + PRIVACY_SLUG[lang] + "/"

    def consent_banner(self, lang: str) -> str:
        """Asks before Google Analytics is loaded (site.js shows it; without JavaScript nothing is loaded)."""
        if not GA_ID:
            return ""
        t = T[lang]
        return (f'<div class="consent" role="region" aria-label="{esc(t["consent_label"])}" hidden>'
                f'<p>{esc(t["consent_text"])} <a href="{self.privacy_url(lang)}">{esc(t["consent_more"])}</a></p>'
                f'<div class="consent-actions"><button type="button" class="btn btn-ghost" data-consent="denied">'
                f'{esc(t["consent_reject"])}</button><button type="button" class="btn btn-primary" data-consent="granted">'
                f'{esc(t["consent_accept"])}</button></div></div>')

    def write_privacy(self, lang: str) -> None:
        t = T[lang]
        path = self.privacy_url(lang)
        alt = {a: self.privacy_url(a) for a in SITE_LANGS}
        fill = {"ga": GA_ID or "—", "ga_short": (GA_ID or "").removeprefix("G-") or "…", "author": esc(self.author),
                "github": GITHUB}
        sections = "".join(f'<section class="privacy-sec"><h2>{esc(h)}</h2><p>{p.format(**fill)}</p></section>'
                           for h, p in t["privacy_sections"])
        body = f"""{self.head(lang, t["privacy_title"] + " — xIRC", t["privacy_lead"], path, alt)}
<body class="page-privacy">
{self.header(lang, "", alt)}
<main id="main" class="wrap narrow doc privacy">
<h1>{esc(t["privacy_title"])}</h1>
<p class="lead">{esc(t["privacy_lead"])}</p>
{sections}
<p><button type="button" class="btn btn-ghost" data-consent-open hidden>{esc(t["footer_cookies"])}</button></p>
</main>
{self.footer(lang)}
</body>
</html>
"""
        self.write(path + "index.html", body)
        self.ids[path] = {"main"}
        self.collect_links(path, body)

    @staticmethod
    def home_url(lang: str) -> str:
        return "/" if lang == "en" else f"/{lang}/"

    def landing_alternates(self) -> dict[str, str]:
        return {lang: self.home_url(lang) for lang in SITE_LANGS}

    def download(self, name: str) -> str:
        return f"{GITHUB}/releases/download/v{self.version}/{name}"

    # ------------------------------------------------------------------------------------ assets
    def write(self, rel: str, data: str | bytes) -> None:
        if rel.endswith(".html") and rel != "/404.html" and isinstance(data, str):
            data = relative_links(data, rel)  # works on the server and opened from the disk (file://)
        p = self.out / rel.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            p.write_text(data, encoding="utf-8")
        else:
            p.write_bytes(data)

    def hashed(self, src: Path, folder: str) -> str:
        data = src.read_bytes()
        h = hashlib.sha256(data).hexdigest()[:10]
        rel = f"/{folder}/{src.stem}.{h}{src.suffix}"
        self.write(rel, data)
        return rel

    def image(self, repo_path: str) -> tuple[str, int, int]:
        """A repository image as WebP in /images (screenshots are PNG in the repository)."""
        if repo_path not in self.images:
            src = ROOT / repo_path
            im = Image.open(src)
            im.load()
            lang = src.parent.name if src.parent.parent.name == "images" and src.parent.name in SITE_LANGS else ""
            rel = f"/images/{src.stem}{'-' + lang if lang else ''}.webp"   # each language has its own screenshots
            p = self.out / rel.lstrip("/")
            p.parent.mkdir(parents=True, exist_ok=True)
            im.save(p, "WEBP", quality=88, method=6)
            self.images[repo_path] = (rel, im.width, im.height)
        return self.images[repo_path]

    def static(self) -> None:
        # The same layout as the other xBNC websites: css/ js/ images/ fonts/ and the pages at the top
        self.assets["css"] = self.hashed(WEB / "css/site.css", "css")
        self.assets["js"] = self.hashed(WEB / "js/site.js", "js")
        (self.out / "fonts").mkdir(parents=True, exist_ok=True)
        for f in sorted((WEB / "fonts").iterdir()):
            shutil.copy(f, self.out / "fonts" / f.name)
        for name in ("logo-dark", "logo-light"):
            im = Image.open(ROOT / f"docs/branding/{name}.png")
            im.thumbnail((480, 120))
            p = self.out / f"images/{name}.webp"
            p.parent.mkdir(parents=True, exist_ok=True)
            im.save(p, "WEBP", quality=92, method=6)
            self.assets[name] = (f"/images/{name}.webp", im.width, im.height)
        mark = Image.open(ROOT / "docs/branding/mark.png")
        mark.thumbnail((160, 80))
        mark.save(self.out / "images/mark.webp", "WEBP", quality=92, method=6)
        self.assets["mark"] = ("/images/mark.webp", mark.width, mark.height)
        shutil.copy(ROOT / "packaging/icons/xirc.ico", self.out / "favicon.ico")
        shutil.copy(WEB / "server/htaccess", self.out / ".htaccess")
        icon_src = Image.open(ROOT / "docs/branding/xirc-icon-1024.png").convert("RGBA")
        for size, name in ((32, "icon-32.png"), (180, "apple-touch-icon.png"), (192, "icon-192.png"), (512, "icon-512.png")):
            icon_src.resize((size, size), Image.LANCZOS).save(self.out / "images" / name)
        for lang in SITE_LANGS:
            shutil.copy(WEB / f"images/og-{lang}.png", self.out / f"images/og-{lang}.png")
        self.assets["themes_css"] = self.write_theme_css()
        self.write("/site.webmanifest", json.dumps({
            "name": "xIRC", "short_name": "xIRC", "start_url": "./", "display": "browser",
            "background_color": "#0c0d0c", "theme_color": "#0c0d0c",
            "icons": [{"src": "images/icon-192.png", "sizes": "192x192", "type": "image/png"},
                      {"src": "images/icon-512.png", "sizes": "512x512", "type": "image/png"}],
        }, indent=1))

    # ------------------------------------------------------------------------------------ markdown
    def render_doc(self, src: str, page_url: str) -> dict:
        text = (ROOT / src).read_text(encoding="utf-8")
        lines = text.splitlines()
        title = TITLES.get(src, "")
        if lines and lines[0].startswith("<p"):
            # the README opens with the logo and the language line in HTML: the website has its own
            lines = lines[lines.index("---") + 1:]
        out_lines: list[str] = []
        lang_line_done = False
        for ln in lines:
            if not title and ln.startswith("# "):
                title = ln[2:].strip()
                continue
            if not lang_line_done and re.match(r"^(\*\*English\*\*|\[English\]\([^)]*\)) · ", ln):
                lang_line_done = True  # the site has its own language switch
                continue
            out_lines.append(ln)
        if not title:
            self.errors.append(f"{src}: no '# title'")
        md = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", "toc", DocExtension(self, src, page_url)],
                               extension_configs={"toc": {"slugify": gh_slug, "toc_depth": "2-3"}})
        source = github_lists("\n".join(out_lines))
        body = md.convert(source)
        rendered = body.count("<li>") + body.count("<li ")
        if rendered != count_list_items(source):
            self.errors.append(f"{src}: {count_list_items(source)} list items in the document, {rendered} on the website")
        toc = [(t["id"], t["name"], [(c["id"], c["name"]) for c in t["children"]]) for t in md.toc_tokens]
        sections = md.doc_sections  # type: ignore[attr-defined]
        return {"title": html.unescape(title.replace("`", "")), "body": body, "toc": toc, "sections": sections,
                "ids": md.doc_ids}  # type: ignore[attr-defined]

    # ------------------------------------------------------------------------------------ build
    def build(self) -> None:
        if self.out.exists():
            shutil.rmtree(self.out)
        self.out.mkdir(parents=True)
        self.static()
        for lang in LANGS:
            for sec, slug, en, es in PAGES:
                src = en if lang == "en" else es
                url = self.wiki_url(lang, slug)
                doc = self.render_doc(src, url)
                doc.update(section=sec, slug=slug, src=src, url=url, lang=lang,
                           description=DESCRIPTIONS[lang][slug])
                self.pages[lang].append(doc)
                self.ids[url] = set(doc["ids"]) | {"main"}
        for lang in SITE_LANGS:
            self.write_landing(lang)
            self.write_privacy(lang)
        for lang in LANGS:
            self.write_wiki_home(lang)
            pages = self.pages[lang]
            for i, doc in enumerate(pages):
                prev_doc = pages[i - 1] if i > 0 else None
                next_doc = pages[i + 1] if i + 1 < len(pages) else None
                self.write_wiki_page(lang, doc, prev_doc, next_doc)
            self.write_search(lang)
        self.write_404()
        self.write_sitemap()
        self.write("/robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {self.url}/sitemap.xml\n")

    # ------------------------------------------------------------------------------------ layout
    def head(self, lang: str, title: str, description: str, path: str, alternates: dict[str, str] | None,
             og_type: str = "website", jsonld: list | None = None, noindex: bool = False, extra_css: str = "") -> str:
        t = T[lang]
        canonical = self.url + path
        h = [
            "<!DOCTYPE html>",
            f'<html lang="{lang}" data-theme="dark" data-copy="{esc(t["copy"])}" data-copied="{esc(t["copied"])}" data-yours="{esc(t["dl_yours"])}"' + (f' data-ga="{GA_ID}"' if GA_ID else "") + '>',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{esc(title)}</title>",
            f'<meta name="description" content="{esc(description)}">',
            f"<script>{THEME_JS}</script>",
            '<meta name="color-scheme" content="dark light">',
            f'<meta name="author" content="{esc(self.author)}">',
            '<meta name="theme-color" content="#0c0d0c" media="(prefers-color-scheme: dark)">',
            '<meta name="theme-color" content="#f6f8f4" media="(prefers-color-scheme: light)">',
        ]
        if noindex:
            h.append('<meta name="robots" content="noindex">')
        else:
            h.append(f'<link rel="canonical" href="{esc(canonical)}">')
            for alt_lang, alt_path in (alternates or {}).items():
                h.append(f'<link rel="alternate" hreflang="{alt_lang}" href="{esc(self.url + alt_path)}">')
            if alternates:
                h.append(f'<link rel="alternate" hreflang="x-default" href="{esc(self.url + alternates["en"])}">')
        og_img = f"{self.url}/images/og-{lang}.png"
        h += [
            '<link rel="preload" href="/fonts/inter-400.woff2" as="font" type="font/woff2" crossorigin>',
            '<link rel="preload" href="/fonts/inter-800.woff2" as="font" type="font/woff2" crossorigin>',
            f'<link rel="stylesheet" href="{self.assets["css"]}">',
        ] + ([f'<link rel="stylesheet" href="{extra_css}">'] if extra_css else []) + [
            f'<script src="{self.assets["js"]}" defer></script>',
            '<link rel="icon" href="/favicon.ico" sizes="any">',
            '<link rel="icon" type="image/png" sizes="32x32" href="/images/icon-32.png">',
            '<link rel="apple-touch-icon" href="/images/apple-touch-icon.png">',
            '<link rel="manifest" href="/site.webmanifest">',
            f'<meta property="og:type" content="{og_type}">',
            '<meta property="og:site_name" content="xIRC">',
            f'<meta property="og:title" content="{esc(title)}">',
            f'<meta property="og:description" content="{esc(description)}">',
            f'<meta property="og:url" content="{esc(canonical)}">',
            f'<meta property="og:image" content="{og_img}">',
            '<meta property="og:image:width" content="1200">',
            '<meta property="og:image:height" content="630">',
            f'<meta property="og:image:alt" content="{esc(t["site_title"])}">',
            f'<meta property="og:locale" content="{t["locale"]}">',
        ] + [f'<meta property="og:locale:alternate" content="{T[a]["locale"]}">' for a in (alternates or {}) if a != lang] + [
            '<meta name="twitter:card" content="summary_large_image">',
            f'<meta name="twitter:title" content="{esc(title)}">',
            f'<meta name="twitter:description" content="{esc(description)}">',
            f'<meta name="twitter:image" content="{og_img}">',
        ]
        for block in jsonld or []:
            h.append('<script type="application/ld+json">' + json.dumps(block, ensure_ascii=False).replace("</", "<\\/") + "</script>")
        h.append("</head>")
        return "\n".join(h)

    def logo(self, cls: str = "brand-logo") -> str:
        d, dw, dh = self.assets["logo-dark"]
        l_, lw, lh = self.assets["logo-light"]
        return (f'<img class="{cls} only-dark" src="{d}" width="{dw}" height="{dh}" alt="xIRC">'
                f'<img class="{cls} only-light" src="{l_}" width="{lw}" height="{lh}" alt="xIRC">')

    def header(self, lang: str, current: str, alternates: dict[str, str], wiki: bool = False) -> str:
        t = T[lang]
        home = self.home_url(lang)
        nav = [
            (home + "#features", t["nav_features"], "features"),
            (home + "#xbnc", t["nav_xbnc"], "xbnc"),
            (home + "#download", t["nav_download"], "download"),
            (self.wiki_url(lang), t["nav_wiki"], "wiki"),
        ]
        items = "".join(
            f'<li><a href="{u}"{CURRENT if key == current else ""}>{esc(label)}</a></li>'
            for u, label, key in nav)
        langs = "".join(
            f'<li><a href="{u}" hreflang="{a}" lang="{a}"{CURRENT if a == lang else ""}>{esc(T[a]["lang_name"])}</a></li>'
            for a, u in alternates.items())
        lang_menu = (f'<details class="lang-menu"><summary class="tool" title="{esc(t["lang_menu"])}" aria-label="{esc(t["lang_menu"])}">'
                     f'{icon("globe")}<span>{esc(lang.upper())}</span></summary><ul>{langs}</ul></details>') if len(alternates) > 1 else ""
        # a visitor whose browser asks for another language that this page has is told so, in that language
        suggest = "".join(
            f'<div class="lang-suggest" hidden data-lang="{a}" lang="{a}"><p>{esc(T[a]["lang_suggest"])} <a href="{u}" hreflang="{a}">'
            f'{esc(T[a]["lang_suggest_link"])}</a></p><button type="button" class="lang-suggest-close" aria-label="{esc(T[a]["lang_suggest_close"])}">{icon("x")}</button></div>'
            for a, u in alternates.items() if a != lang)
        return f"""<a class="skip" href="#main">{esc(t["skip"])}</a>
<header class="topbar">
<div class="wrap topbar-in">
<a class="brand" href="{home}" aria-label="xIRC">{self.logo()}</a>
<nav class="mainnav" id="mainnav" aria-label="xIRC">
<ul>{items}<li><a href="{GITHUB}" rel="noopener">{icon("github")}<span>{esc(t["nav_github"])}</span></a></li></ul>
</nav>
<div class="tools">
{lang_menu}
<button class="tool theme-toggle" type="button" aria-label="{esc(t["theme_toggle"])}" title="{esc(t["theme_toggle"])}">{icon("sun", "icon only-dark")}{icon("moon", "icon only-light")}</button>
<button class="tool menu-toggle" type="button" aria-expanded="false" aria-controls="mainnav" aria-label="{esc(t["menu"])}">{icon("menu", "icon i-open")}{icon("x", "icon i-close")}</button>
</div>
</div>
</header>
{suggest}"""

    def footer(self, lang: str) -> str:
        t = T[lang]
        w = self.wiki_url(lang)
        home = self.home_url(lang)
        year = self.date[:4]
        return f"""<footer class="footer">
<div class="wrap footer-grid">
<div class="footer-brand"><a href="{home}" aria-label="xIRC">{self.logo("footer-logo")}</a><p>{esc(t["footer_tagline"])}</p></div>
<nav aria-label="{esc(t["footer_product"])}"><h2>{esc(t["footer_product"])}</h2><ul>
<li><a href="{home}#features">{esc(t["nav_features"])}</a></li>
<li><a href="{home}#download">{esc(t["nav_download"])}</a></li>
<li><a href="{w}changelog/">{esc(self.page_title(lang, "changelog"))}</a></li>
</ul></nav>
<nav aria-label="{esc(t["footer_docs"])}"><h2>{esc(t["footer_docs"])}</h2><ul>
<li><a href="{w}">{esc(t["wiki_title"])}</a></li>
<li><a href="{w}install/">{esc(self.page_title(lang, "install"))}</a></li>
<li><a href="{w}xbnc/">{esc(self.page_title(lang, "xbnc"))}</a></li>
<li><a href="{w}faq/">{esc(self.page_title(lang, "faq"))}</a></li>
</ul></nav>
<nav aria-label="{esc(t["footer_project"])}"><h2>{esc(t["footer_project"])}</h2><ul>
<li><a href="{GITHUB}" rel="noopener">GitHub</a></li>
<li><a href="{w}security/">{esc(self.page_title(lang, "security"))}</a></li>
<li><a href="https://www.gnu.org/licenses/gpl-3.0.html" rel="noopener">{esc(t["footer_license"])}: GPL-3.0-or-later</a></li>
<li><a href="{XBNC_URL}" rel="noopener">xBNC</a></li>
<li><a href="{self.privacy_url(lang)}">{esc(t["footer_privacy"])}</a></li>
<li><button type="button" class="linklike" data-consent-open hidden>{esc(t["footer_cookies"])}</button></li>
</ul></nav>
</div>
<div class="wrap footer-bottom"><p>{esc(t["footer_copy"].format(year=year, author=self.author))}</p><p>xIRC v{self.version}</p></div>
</footer>
<button class="to-top" type="button" aria-label="{esc(t["wiki_top"])}" hidden>{icon("arrow", "icon up")}</button>
{self.consent_banner(lang)}"""

    def page_title(self, lang: str, slug: str) -> str:
        for d in self.pages[self.wiki_lang(lang)]:
            if d["slug"] == slug:
                return d["title"]
        raise KeyError(slug)

    # ------------------------------------------------------------------------------------ landing
    def release_groups(self, lang: str) -> list[tuple[str, str, int]]:
        """The groups of the release notes of this version: (title, HTML list, number of items), without "Notes"."""
        src = "CHANGELOG.md" if lang == "en" else "CHANGELOG.es.md"
        text = (ROOT / src).read_text(encoding="utf-8")
        m = re.search(r"^## \[" + re.escape(self.version) + r"\].*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
        if not m:
            raise SystemExit(f"{src} has no section for {self.version}")
        groups = []
        for title, body in re.findall(r"^### (.+?)\n(.*?)(?=^### |\Z)", m.group(1), re.M | re.S):
            if title.strip().lower() in ("notes", "notas"):
                continue
            md = markdown.Markdown(extensions=["sane_lists", DocExtension(self, src, self.home_url(lang))])
            body = github_lists(body.strip())
            html_list = md.convert(body)
            groups.append((title.strip(), html_list, count_list_items(body)))
        if not groups:
            raise SystemExit(f"{src}: no groups in the section of {self.version}")
        return groups

    def theme_data(self) -> list[tuple[str, dict]]:
        """The built-in themes of the app, read from src/xirc/ui/theme.py (no Qt needed): the website shows exactly
        the colors that xIRC uses."""
        tree = ast.parse((ROOT / "src/xirc/ui/theme.py").read_text(encoding="utf-8"))
        consts: dict[str, object] = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                name = node.targets[0].id
                if isinstance(node.value, (ast.Constant, ast.Tuple)):
                    try:
                        consts[name] = ast.literal_eval(node.value)
                    except ValueError:
                        pass
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "BUILTIN":
                builtin = node.value
        themes = []
        for key_node, call in zip(builtin.keys, builtin.values):  # type: ignore[union-attr]
            values = {}
            for kw in call.keywords:
                v = kw.value
                if isinstance(v, ast.Call) and getattr(v.func, "id", "") == "N_":   # N_("Carbón (xIRC)")
                    v = v.args[0]
                values[kw.arg] = consts[v.id] if isinstance(v, ast.Name) else ast.literal_eval(v)
            themes.append((ast.literal_eval(key_node), values))
        return themes

    def theme_name(self, lang: str, source: str) -> str:
        """A theme's name in the app's own catalog for that language (the source texts are Spanish)."""
        if lang == "es":
            return source
        if lang not in self.catalogs:
            self.catalogs[lang] = json.loads((ROOT / f"src/xirc/locales/{lang}.json").read_text(encoding="utf-8"))
        return self.catalogs[lang].get(source) or source

    def write_theme_css(self) -> str:
        rules = []
        for key, c in self.theme_data():
            nicks = c["nick_palette"]
            props = {"w": c["window"], "b": c["base"], "s": c["surface"], "bo": c["border"], "t": c["text"],
                     "m": c["muted"], "a": c["accent"], "at": c["accent_text"], "hl": c["highlight_bg"],
                     "j": c["join"], "ts": c["timestamp"], "n1": nicks[0], "n2": nicks[1 % len(nicks)], "n3": nicks[2 % len(nicks)]}
            rules.append(f".th-{key}{{" + ";".join(f"--th-{k}:{v}" for k, v in props.items()) + "}")
        css = "/* generated by scripts/build_site.py from src/xirc/ui/theme.py */\n" + "\n".join(rules) + "\n"
        tmp = self.out / "css" / "themes.css"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(css, encoding="utf-8")
        rel = self.hashed(tmp, "css")
        tmp.unlink()
        return rel

    def screenshot(self, lang: str, name: str) -> tuple[str, int, int]:
        """The screenshot in the page's language when there is one (docs/images/<lang>/), else the English one."""
        localized = f"docs/images/{lang}/{name}.png"
        return self.image(localized if (ROOT / localized).exists() else f"docs/images/{name}.png")

    def write_landing(self, lang: str) -> None:
        t = T[lang]
        v = self.version
        path = self.home_url(lang)
        alternates = self.landing_alternates()
        w = self.wiki_url(lang)
        dark, dw, dh = self.screenshot(lang, "xirc-dark")
        light, lw, lh = self.screenshot(lang, "xirc-light")
        exe, dmg = self.download(f"xIRC-{v}-setup.exe"), self.download(f"xIRC-{v}.dmg")
        portable = self.download(f"xIRC-{v}-windows-portable.zip")
        deb, tar = self.download(f"xirc_{v}_amd64.deb"), self.download(f"xirc-{v}-linux-x86_64.tar.gz")
        whl, sums = self.download(f"xirc-{v}-py3-none-any.whl"), self.download("SHA256SUMS")
        jsonld = [{
            "@context": "https://schema.org", "@type": "SoftwareApplication", "name": "xIRC",
            "description": t["site_description"], "url": self.url + path, "image": f"{self.url}/images/og-{lang}.png",
            "applicationCategory": "CommunicationApplication", "operatingSystem": "Linux, Windows, macOS",
            "softwareVersion": v, "datePublished": self.date, "inLanguage": list(SITE_LANGS),
            "license": "https://www.gnu.org/licenses/gpl-3.0.html", "downloadUrl": f"{GITHUB}/releases/tag/v{v}",
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
            "author": {"@type": "Person", "name": self.author}, "creator": {"@type": "Person", "name": self.author},
            "copyrightHolder": {"@type": "Person", "name": self.author},
            "publisher": {"@type": "Organization", "name": "xBNC", "url": XBNC_URL},
            "codeRepository": GITHUB,
        }, {"@context": "https://schema.org", "@type": "WebSite", "name": "xIRC", "url": self.url + "/", "inLanguage": lang}]
        chips = "".join(f"<li>{esc(c)}</li>" for c in t["chips"])
        def ticks(bullets: list[str]) -> str:
            return "".join("<li>" + icon("check") + "<span>" + rich(b) + "</span></li>" for b in bullets)
        strengths = "".join(
            f'<article class="strength reveal">{icon(ic, "icon feature-icon")}<div><h3>{esc(h)}</h3><p>{rich(p)}</p>'
            f'<ul class="ticks">{ticks(bullets)}</ul></div></article>'
            for ic, h, p, bullets in t["strengths"])
        steps = "".join(f'<li class="reveal"><h3>{esc(h)}</h3><p>{rich(p)}</p></li>' for h, p in t["xbnc_steps"])
        fields = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(val)}</dd></div>" for k, val in t["xbnc_fields"])
        slides, dots = [], []
        for i, (name, caption) in enumerate(t["shots"]):
            src, iw, ih = self.screenshot(lang, name)
            loading = "eager" if i == 0 else "lazy"
            slides.append(f'<figure class="slide" id="shot-{i + 1}"><a href="{src}" class="zoom" aria-label="{esc(t["gallery_open"])}: {esc(caption)}">'
                          f'<img src="{src}" width="{iw}" height="{ih}" alt="{esc(caption)}" loading="{loading}" decoding="async"></a>'
                          f"<figcaption>{esc(caption)}</figcaption></figure>")
            dots.append(f'<a href="#shot-{i + 1}" class="dot" aria-label="{esc(caption)}"></a>')
        themes = self.theme_data()
        sample = "".join(
            (f'<p class="th-line th-event">→ {esc(text)}</p>' if who == "*" else
             f'<p class="th-line"><span class="th-time">12:0{i}</span> <b class="th-n{i % 3 + 1}">{esc(who)}</b> {esc(text)}</p>')
            for i, (who, text) in enumerate(t["themes_sample"]))
        theme_cards = "".join(
            f'<figure class="theme-card th-{key} reveal"><div class="th-win" aria-hidden="true">'
            f'<div class="th-side"><i class="th-net"></i><i class="th-chan on"></i><i class="th-chan"></i><i class="th-chan"></i></div>'
            f'<div class="th-chat">{sample}<p class="th-input"></p></div></div>'
            f'<figcaption><strong>{esc(self.theme_name(lang, c["name"]))}</strong><span>{esc(t["themes_dark"] if c["dark"] else t["themes_light"])}</span></figcaption></figure>'
            for key, c in themes)
        trust = "".join(f'<article class="card trust-card reveal">{icon(ic, "icon feature-icon")}<h3>{esc(h)}</h3><p>{rich(p)}</p></article>'
                        for ic, h, p in t["trust"])
        everything = ""
        if lang in LANGS:  # the release notes exist in English and Spanish
            groups = self.release_groups(lang)
            all_groups = "".join(
                f'<details class="group reveal"{" open" if i == 0 else ""}><summary><span>{esc(title)}</span>'
                f'{icon("right", "icon chev")}</summary>'
                f'<div class="group-body">{body}</div></details>'
                for i, (title, body, _n) in enumerate(groups))
            everything = f"""
<section class="section" id="everything" aria-labelledby="all-title">
<div class="wrap">
<header class="section-head reveal"><p class="kicker">{esc(t["all_kicker"])}</p><h2 id="all-title">{esc(t["all_title"].format(version=v))}</h2><p class="lead">{esc(t["all_lead"])}</p></header>
<div class="groups">{all_groups}</div>
<p class="center reveal"><a class="btn btn-ghost" href="{w}changelog/">{icon("book")}<span>{esc(t["all_changelog"])}</span></a></p>
</div>
</section>
"""
        else:
            everything = f"""
<section class="section section-tight" id="everything" aria-labelledby="all-title">
<div class="wrap center">
<p class="kicker reveal">{esc(t["all_kicker"])}</p><h2 id="all-title" class="reveal">{esc(t["all_title"].format(version=v))}</h2>
<p class="reveal"><a class="btn btn-ghost" href="{w}changelog/" hreflang="en">{icon("book")}<span>{esc(t["all_changelog"])}</span></a></p>
</div>
</section>
"""
        body = f"""{self.head(lang, t["site_title"], t["site_description"], path, alternates, jsonld=jsonld, extra_css=self.assets["themes_css"])}
<body class="page-home">
{self.header(lang, "home", alternates)}
<main id="main">
<section class="hero">
<div class="hero-glow" aria-hidden="true"></div>
<div class="wrap hero-in">
<div class="hero-text">
<p class="badge reveal">{esc(t["hero_badge"].format(version=v))}</p>
<h1 class="reveal">{esc(t["hero_title_1"])} <span class="grad">{esc(t["hero_title_2"])}</span></h1>
<p class="lead reveal">{esc(t["hero_lead"])}</p>
<div class="actions reveal">
<a class="btn btn-primary os-download" href="#download" data-windows="{exe}" data-mac="{dmg}" data-linux="#download"
 data-label-windows="{esc(t["hero_download_windows"])}" data-label-mac="{esc(t["hero_download_mac"])}" data-label-linux="{esc(t["hero_download_linux"])}">{icon("download")}<span>{esc(t["hero_download"])}</span></a>
<a class="btn btn-ghost" href="{w}">{icon("book")}<span>{esc(t["hero_wiki"])}</span></a>
</div>
<p class="hero-meta reveal">{esc(t["hero_meta"])}</p>
</div>
<div class="hero-shot reveal">
<div class="window">
<div class="window-bar" aria-hidden="true"><i></i><i></i><i></i></div>
<img class="only-dark" src="{dark}" width="{dw}" height="{dh}" alt="{esc(t["shot_dark_alt"])}" fetchpriority="high">
<img class="only-light" src="{light}" width="{lw}" height="{lh}" alt="{esc(t["shot_light_alt"])}" loading="lazy">
</div>
</div>
</div>
<div class="wrap"><ul class="chips reveal" aria-label="{esc(t["nav_features"])}">{chips}</ul></div>
</section>

<section class="section" id="features" aria-labelledby="features-title">
<div class="wrap">
<header class="section-head reveal"><p class="kicker">{esc(t["strengths_kicker"])}</p><h2 id="features-title">{esc(t["strengths_title"])}</h2><p class="lead">{esc(t["strengths_lead"])}</p></header>
<div class="strengths">{strengths}</div>
</div>
</section>

<section class="section section-alt" id="xbnc" aria-labelledby="xbnc-title">
<div class="wrap split">
<div>
<header class="section-head left reveal"><p class="kicker">{esc(t["xbnc_kicker"])}</p><h2 id="xbnc-title">{esc(t["xbnc_title"])}</h2><p class="lead">{esc(t["xbnc_lead"])}</p></header>
<ol class="steps">{steps}</ol>
<div class="actions reveal"><a class="btn btn-ghost" href="{w}xbnc/">{icon("book")}<span>{esc(t["xbnc_more"])}</span></a><a class="btn btn-link" href="{XBNC_URL}" rel="noopener"><span>{esc(t["xbnc_site"])}</span>{icon("arrow")}</a></div>
</div>
<div class="bnc-demo reveal" aria-hidden="true">
<p class="demo-label">{esc(t["xbnc_card_line"])}</p>
<pre class="demo-line"><code>/server bnc.example.com +6697 alice/ExampleNet@xirc:<span class="secret">••••••••</span></code></pre>
<div class="demo-arrow">{icon("arrow")}</div>
<p class="demo-label">{esc(t["xbnc_card_fills"])}</p>
<dl class="demo-fields">{fields}</dl>
</div>
</div>
</section>

<section class="section" id="screenshots" aria-labelledby="shots-title">
<div class="wrap">
<header class="section-head reveal"><p class="kicker">{esc(t["gallery_kicker"])}</p><h2 id="shots-title">{esc(t["gallery_title"])}</h2></header>
<div class="gallery reveal">
<button class="gal-btn gal-prev" type="button" aria-label="{esc(t["gallery_prev"])}" hidden>{icon("left")}</button>
<div class="slides" tabindex="0">{"".join(slides)}</div>
<button class="gal-btn gal-next" type="button" aria-label="{esc(t["gallery_next"])}" hidden>{icon("right")}</button>
</div>
<nav class="dots" aria-label="{esc(t["gallery_title"])}">{"".join(dots)}</nav>
</div>
<dialog class="lightbox"><button class="lightbox-close" type="button" aria-label="{esc(t["close"])}">{icon("x")}</button></dialog>
</section>

<section class="section section-alt" id="themes" aria-labelledby="themes-title">
<div class="wrap">
<header class="section-head reveal"><p class="kicker">{esc(t["themes_kicker"])}</p><h2 id="themes-title">{esc(t["themes_title"].format(n=len(themes)))}</h2><p class="lead">{esc(t["themes_lead"])}</p></header>
<div class="theme-grid">{theme_cards}</div>
</div>
</section>

<section class="section" id="download" aria-labelledby="download-title">
<div class="wrap">
<header class="section-head reveal"><p class="kicker">{esc(t["download_kicker"])}</p><h2 id="download-title">{esc(t["download_title"].format(version=v))}</h2><p class="lead">{esc(t["download_lead"])}</p></header>
<div class="grid grid-4 downloads">
<article class="card dl reveal" data-os="windows">{icon("windows", "icon os-icon")}<h3>{esc(t["dl_windows"])}</h3><p class="muted">{esc(t["dl_windows_note"])}</p><a class="btn btn-primary" href="{exe}">{icon("download")}<span>{esc(t["dl_windows_btn"])}</span></a><a class="btn btn-ghost" href="{portable}">{icon("download")}<span>{esc(t["dl_windows_portable"])}</span></a></article>
<article class="card dl reveal" data-os="mac">{icon("apple", "icon os-icon")}<h3>{esc(t["dl_mac"])}</h3><p class="muted">{esc(t["dl_mac_note"])}</p><a class="btn btn-primary" href="{dmg}">{icon("download")}<span>{esc(t["dl_mac_btn"])}</span></a></article>
<article class="card dl reveal" data-os="linux">{icon("linux", "icon os-icon")}<h3>{esc(t["dl_linux"])}</h3><p class="muted">{esc(t["dl_linux_note"])}</p><a class="btn btn-primary" href="{deb}">{icon("download")}<span>{esc(t["dl_linux_deb"])}</span></a><a class="btn btn-ghost" href="{tar}">{icon("download")}<span>{esc(t["dl_linux_tar"])}</span></a></article>
<article class="card dl reveal" data-os="python">{icon("python", "icon os-icon")}<h3>{esc(t["dl_python"])}</h3><p class="muted">{esc(t["dl_python_note"])}</p><a class="btn btn-ghost" href="{whl}">{icon("download")}<span>{esc(t["dl_python_btn"])}</span></a></article>
</div>
<p class="note reveal">{esc(t["dl_portable_note"])}</p>
<p class="note reveal">{esc(t["dl_unsigned"])}</p>
<ul class="dl-links reveal">
<li><a href="{w}install/">{icon("book")}{esc(t["dl_guide"])}</a></li>
<li><a href="{GITHUB}/releases" rel="noopener">{icon("download")}{esc(t["dl_all"])}</a></li>
<li><a href="{sums}" rel="noopener">{icon("check")}{esc(t["dl_sums"])}</a></li>
<li><a href="{GITHUB}" rel="noopener">{icon("github")}{esc(t["dl_source"])}</a></li>
</ul>
</div>
</section>

<section class="section section-alt" id="trust" aria-labelledby="trust-title">
<div class="wrap">
<header class="section-head reveal"><p class="kicker">{esc(t["trust_kicker"])}</p><h2 id="trust-title">{esc(t["trust_title"])}</h2><p class="lead">{esc(t["trust_lead"])}</p></header>
<div class="grid grid-4">{trust}</div>
<div class="verify reveal">
<p class="demo-label">{esc(t["trust_verify"])}</p>
<pre><code>sha256sum -c SHA256SUMS --ignore-missing
gh attestation verify xIRC-{v}-setup.exe --repo {REPO}</code></pre>
</div>
</div>
</section>
{everything}
<section class="cta">
<div class="wrap cta-in reveal">
<img src="{self.assets["mark"][0]}" width="{self.assets["mark"][1]}" height="{self.assets["mark"][2]}" alt="" loading="lazy">
<h2>{esc(t["cta_title"])}</h2>
<p class="lead">{esc(t["cta_lead"])}</p>
<div class="actions"><a class="btn btn-primary" href="#download">{icon("download")}<span>{esc(t["nav_download"])}</span></a><a class="btn btn-ghost" href="{w}">{icon("book")}<span>{esc(t["hero_wiki"])}</span></a></div>
</div>
</section>
</main>
{self.footer(lang)}
</body>
</html>
"""
        self.write(path + "index.html", body)
        self.ids[path] = {"main", "features", "xbnc", "screenshots", "themes", "everything", "trust", "download"} | {f"shot-{i + 1}" for i in range(len(t["shots"]))}
        self.collect_links(path, body)

    # ------------------------------------------------------------------------------------ wiki
    def sidebar(self, lang: str, current: str) -> str:
        t = T[lang]
        out = []
        for sec, label in t["wiki_sections"].items():
            items = "".join(
                f'<li><a href="{d["url"]}"{CURRENT if d["url"] == current else ""}>{esc(d["title"])}</a></li>'
                for d in self.pages[lang] if d["section"] == sec)
            out.append(f"<h2>{esc(label)}</h2><ul>{items}</ul>")
        return "".join(out)

    def search_box(self, lang: str) -> str:
        t = T[lang]
        return (f'<div class="search" role="search"><label class="sr-only" for="q-{lang}">{esc(t["wiki_search"])}</label>'
                f'{icon("search")}<input id="q-{lang}" class="search-input" type="search" autocomplete="off" spellcheck="false" '
                f'placeholder="{esc(t["wiki_search"])}" data-index="/js/search-{lang}.js" data-lang="{lang}" data-empty="{esc(t["wiki_no_results"])}">'
                f'<kbd title="{esc(t["wiki_search_hint"])}">/</kbd><ul class="search-results" hidden></ul></div>')

    def write_wiki_home(self, lang: str) -> None:
        t = T[lang]
        path = self.wiki_url(lang)
        alt = {a: self.wiki_url(a) for a in LANGS}
        cards = []
        for sec, label in t["wiki_sections"].items():
            links = "".join(f'<li><a href="{d["url"]}"><strong>{esc(d["title"])}</strong><span>{esc(d["description"])}</span></a></li>'
                            for d in self.pages[lang] if d["section"] == sec)
            cards.append(f'<section class="card wiki-sec reveal"><h2>{esc(label)}</h2><ul>{links}</ul></section>')
        jsonld = [self.breadcrumbs(lang, [])]
        body = f"""{self.head(lang, t["wiki_title"], t["wiki_lead"], path, alt, jsonld=jsonld)}
<body class="page-wiki-home">
{self.header(lang, "wiki", alt, wiki=True)}
<main id="main">
<section class="wiki-hero">
<div class="hero-glow" aria-hidden="true"></div>
<div class="wrap narrow">
<h1 class="reveal">{esc(t["wiki_title"])}</h1>
<p class="lead reveal">{esc(t["wiki_lead"])}</p>
<div class="reveal">{self.search_box(lang)}</div>
</div>
</section>
<div class="wrap"><div class="grid grid-2 wiki-cards">{"".join(cards)}</div></div>
</main>
{self.footer(lang)}
</body>
</html>
"""
        self.write(path + "index.html", body)
        self.ids[path] = {"main"}
        self.collect_links(path, body)

    def breadcrumbs(self, lang: str, trail: list[tuple[str, str]]) -> dict:
        t = T[lang]
        items = [("xIRC", self.home_url(lang)), (t["wiki_title"], self.wiki_url(lang))] + trail
        return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": self.url + url} for i, (name, url) in enumerate(items)]}

    def write_wiki_page(self, lang: str, doc: dict, prev_doc: dict | None, next_doc: dict | None) -> None:
        t = T[lang]
        alt = {a: self.wiki_url(a, doc["slug"]) for a in LANGS}
        toc = ""
        if doc["toc"]:
            li = "".join(f'<li><a href="#{i}">{n}</a>' + ("<ul>" + "".join(f'<li><a href="#{ci}">{cn}</a></li>' for ci, cn in ch) + "</ul>" if ch else "") + "</li>"
                         for i, n, ch in doc["toc"])
            toc = f'<nav class="toc" aria-label="{esc(t["wiki_on_page"])}"><h2>{esc(t["wiki_on_page"])}</h2><ul>{li}</ul></nav>'
        pn = ""
        if prev_doc or next_doc:
            pn = '<nav class="pager">'
            if prev_doc:
                pn += f'<a class="prev" href="{prev_doc["url"]}"><span>{esc(t["wiki_prev"])}</span><strong>{esc(prev_doc["title"])}</strong></a>'
            if next_doc:
                pn += f'<a class="next" href="{next_doc["url"]}"><span>{esc(t["wiki_next"])}</span><strong>{esc(next_doc["title"])}</strong></a>'
            pn += "</nav>"
        section = t["wiki_sections"][doc["section"]]
        jsonld = [self.breadcrumbs(lang, [(doc["title"], doc["url"])]),
                  {"@context": "https://schema.org", "@type": "TechArticle", "headline": doc["title"],
                   "description": doc["description"], "inLanguage": lang, "url": self.url + doc["url"],
                   "dateModified": self.date, "about": {"@type": "SoftwareApplication", "name": "xIRC"},
                   "author": {"@type": "Person", "name": self.author},
                   "publisher": {"@type": "Organization", "name": "xBNC", "url": XBNC_URL}}]
        title = f'{doc["title"]} — {t["wiki_title"]}'
        body = f"""{self.head(lang, title, doc["description"], doc["url"], alt, og_type="article", jsonld=jsonld)}
<body class="page-wiki">
{self.header(lang, "wiki", alt, wiki=True)}
<div class="wrap wiki-layout">
<aside class="wiki-side" id="wiki-side" aria-label="{esc(t["wiki_nav"])}">
{self.search_box(lang)}
<nav class="side-nav">{self.sidebar(lang, doc["url"])}</nav>
</aside>
<main id="main" class="wiki-main">
<button class="side-toggle" type="button" aria-expanded="false" aria-controls="wiki-side">{icon("menu")}<span>{esc(t["wiki_menu"])}</span></button>
<nav class="crumbs" aria-label="breadcrumb"><a href="{self.wiki_url(lang)}">{esc(t["wiki_title"])}</a><span aria-hidden="true">/</span><span>{esc(section)}</span></nav>
<article class="doc">
<h1>{esc(doc["title"])}</h1>
{doc["body"]}
</article>
<p class="edit"><a href="{GITHUB}/edit/main/{doc["src"]}" rel="noopener">{icon("github")}{esc(t["wiki_edit"])}</a></p>
{pn}
</main>
{toc}
</div>
{self.footer(lang)}
</body>
</html>
"""
        self.write(doc["url"] + "index.html", body)
        self.collect_links(doc["url"], body)

    def write_search(self, lang: str) -> None:
        entries = []
        for d in self.pages[lang]:
            for anchor, heading, text in d["sections"]:
                entries.append({"t": d["title"], "h": heading, "u": d["url"].lstrip("/") + (f"#{anchor}" if anchor else ""),
                                "x": text[:2000]})
        data = json.dumps(entries, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        self.write(f"/js/search-{lang}.js", f"window.XIRC_SEARCH=window.XIRC_SEARCH||{{}};window.XIRC_SEARCH.{lang}={data};\n")

    def write_404(self) -> None:
        blocks = []
        for lang in LANGS:
            t = T[lang]
            blocks.append(f'<section lang="{lang}"><h1>{esc(t["not_found_title"])}</h1><p class="lead">{esc(t["not_found_lead"])}</p>'
                          f'<div class="actions"><a class="btn btn-primary" href="{self.home_url(lang)}">{esc(t["not_found_home"])}</a>'
                          f'<a class="btn btn-ghost" href="{self.wiki_url(lang)}">{esc(t["wiki_title"])}</a></div></section>')
        t = T["en"]
        body = f"""{self.head("en", t["not_found_title"] + " — xIRC", t["not_found_lead"], "/404.html", None, noindex=True)}
<body class="page-404">
{self.header("en", "", {})}
<main id="main" class="wrap narrow notfound">
<div class="hero-glow" aria-hidden="true"></div>
{"".join(blocks)}
</main>
{self.footer("en")}
</body>
</html>
"""
        self.write("/404.html", body)

    def write_sitemap(self) -> None:
        groups = [self.landing_alternates(), {a: self.privacy_url(a) for a in SITE_LANGS},
                  {a: self.wiki_url(a) for a in LANGS}]
        groups += [{a: self.wiki_url(a, s) for a in LANGS} for _sec, s, _e, _es in PAGES]
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
        for alternates in groups:
            links = "".join(f'<xhtml:link rel="alternate" hreflang="{a}" href="{self.url}{u}"/>' for a, u in alternates.items())
            links += f'<xhtml:link rel="alternate" hreflang="x-default" href="{self.url}{alternates["en"]}"/>'
            for loc in alternates.values():
                out.append(f"<url><loc>{self.url}{loc}</loc><lastmod>{self.date}</lastmod>{links}</url>")
        out.append("</urlset>")
        self.write("/sitemap.xml", "\n".join(out) + "\n")

    # ------------------------------------------------------------------------------------ checks
    def collect_links(self, page: str, body: str) -> None:
        for m in re.finditer(r'(?:href|src)="([^"]+)"', body):
            u = html.unescape(m.group(1))
            if u.startswith(("http://", "https://", "mailto:", "data:")):
                continue
            if u.startswith("#"):
                self.links.append((page, page, u[1:]))
                continue
            path, _, anchor = u.partition("#")
            self.links.append((page, path, anchor))

    def check(self) -> list[str]:
        problems = list(self.errors)
        for page, target, anchor in self.links:
            f = self.out / target.lstrip("/")
            if target.endswith("/"):
                f = f / "index.html"
            if not f.exists():
                problems.append(f"{page}: link to a missing page or file {target}")
                continue
            if anchor and target.endswith("/") and anchor not in self.ids.get(target, set()):
                problems.append(f"{page}: link to a missing anchor {target}#{anchor}")
        for lang in LANGS:
            for d in self.pages[lang]:
                if not d["title"] or not d["description"]:
                    problems.append(f"{d['url']}: no title or description")
                if not 50 <= len(d["description"]) <= 170:
                    problems.append(f"{d['url']}: the description should have 50–170 characters (search engines show about 155)")
        for page in sorted(self.out.rglob("*.html")):
            if page.name == "404.html" and page.parent == self.out:
                continue
            text = page.read_text(encoding="utf-8")
            if re.search(r'(?:href|src|data-index)="/(?!/)', text):
                problems.append(f"{page.relative_to(self.out)}: a root link (/...) would not work opened from the disk")
            for u in re.findall(r'(?:href|src|data-index)="([^"#:]+)(?:#[^"]*)?"', text):
                f = (page.parent / u).resolve()
                if u.endswith("/") or f.is_dir():
                    f = f / "index.html"
                if not f.exists():
                    problems.append(f"{page.relative_to(self.out)}: {u} does not exist")
        top = sorted(p.name + ("/" if p.is_dir() else "") for p in self.out.iterdir())
        if top != LAYOUT:
            problems.append(f"the website's top folder must be exactly {' '.join(LAYOUT)}; it is {' '.join(top)}")
        confs = sorted((WEB / "server").glob("*.conf")) + [WEB / "server/htaccess"]
        for conf in confs:
            text = conf.read_text(encoding="utf-8")
            if "Content-Security-Policy" in text and THEME_JS_HASH not in text:
                problems.append(f"{conf.relative_to(ROOT)}: the Content-Security-Policy must allow '{THEME_JS_HASH}'")
        if not any(THEME_JS_HASH in c.read_text(encoding="utf-8") for c in confs):
            problems.append("website/server/ has no Content-Security-Policy that allows the inline script")
        if GA_ID:
            for conf in confs:
                text = conf.read_text(encoding="utf-8")
                for need in ("script-src 'self' 'sha256-", "https://www.googletagmanager.com",
                             "https://*.google-analytics.com", "https://*.analytics.google.com"):
                    if "Content-Security-Policy" in text and need not in text:
                        problems.append(f"{conf.relative_to(ROOT)}: the Content-Security-Policy must allow {need} "
                                        "(Google Analytics)")
        problems += sync_server_confs(write=False)
        for p in self.out.rglob("*.html"):
            text = p.read_text(encoding="utf-8")
            for host in set(re.findall(r"\b([a-z0-9-]+)\.xbnc\.org\b", text)) - {"irc", "www"}:
                problems.append(f"{p}: names the host {host}.xbnc.org: examples must use bnc.example.com")
            if re.search(r"\sstyle=\"", text):
                problems.append(f"{p}: inline style attributes are blocked by the Content-Security-Policy")
        return problems


# ============================================================================================ markdown extension

class DocTree(Treeprocessor):
    """Rewrites links and images of a document for the website and collects its sections for the search."""

    def __init__(self, md, site: Site, src: str, page_url: str):
        super().__init__(md)
        self.site, self.src, self.page_url = site, src, page_url

    def resolve(self, href: str) -> str | None:
        path, _, anchor = href.partition("#")
        if not path:
            return href
        target = posixpath.normpath(posixpath.join(posixpath.dirname(self.src), path))
        if target in self.site.src_to_url:
            return self.site.src_to_url[target] + (f"#{anchor}" if anchor else "")
        p = ROOT / target
        if p.exists() and not target.startswith(".."):
            kind = "tree" if p.is_dir() else "blob"
            return f"{GITHUB}/{kind}/main/{target}" + (f"#{anchor}" if anchor else "")
        self.site.errors.append(f"{self.src}: link to a missing file {href}")
        return None

    def run(self, root):
        for a in root.iter("a"):
            href = a.get("href", "")
            if href.startswith(("http://", "https://", "mailto:")):
                a.set("rel", "noopener")
                continue
            new = self.resolve(href)
            if new is not None:
                a.set("href", new)
                # "see docs/XBNC.md" reads better on the website as "see xIRC with xBNC"
                title = self.site.url_title.get(new.partition("#")[0])
                if title and len(a) == 0 and re.fullmatch(r"[\w./-]+\.md(#[\w-]+)?", (a.text or "").strip()):
                    a.text = title
                if new.startswith("https://"):
                    a.set("rel", "noopener")
        for img in root.iter("img"):
            src = img.get("src", "")
            if src.startswith(("http://", "https://")):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(self.src), src))
            rel, w, h = self.site.image(target)
            img.set("src", rel)
            img.set("width", str(w))
            img.set("height", str(h))
            img.set("loading", "lazy")
            img.set("decoding", "async")
        for parent in list(root.iter()):
            for i, child in enumerate(list(parent)):
                if child.tag == "table":
                    wrap = ET.Element("div", {"class": "table-wrap", "tabindex": "0"})
                    wrap.tail, child.tail = child.tail, None
                    parent.remove(child)
                    wrap.append(child)
                    parent.insert(i, wrap)
        ids, sections = [], []
        current = ("", "", [])
        for el in list(root):
            text = " ".join("".join(el.itertext()).split())
            if el.tag in ("h2", "h3", "h4") and el.get("id"):
                ids.append(el.get("id"))
                if el.tag == "h2":
                    sections.append((current[0], current[1], " ".join(current[2])))
                    current = (el.get("id"), text, [])
                    current[2].append(text)
                else:
                    current[2].append(text)
                link = ET.SubElement(el, "a", {"class": "anchor", "href": "#" + el.get("id"), "aria-hidden": "true", "tabindex": "-1"})
                link.text = "#"
            else:
                current[2].append(text)
        sections.append((current[0], current[1], " ".join(current[2])))
        for el in root.iter():
            if el.get("id") and el.get("id") not in ids:
                ids.append(el.get("id"))
        self.md.doc_ids = ids
        self.md.doc_sections = [s for s in sections if s[2].strip()]


class DocExtension(Extension):
    def __init__(self, site: Site, src: str, page_url: str):
        super().__init__()
        self.site, self.src, self.page_url = site, src, page_url

    def extendMarkdown(self, md):
        md.treeprocessors.register(DocTree(md, self.site, self.src, self.page_url), "xirc-doc", 1)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="site", help="output folder (default: site)")
    ap.add_argument("--url", default="https://irc.xbnc.org", help="public address of the website")
    ap.add_argument("--check", action="store_true", help="fail on broken links, anchors or missing texts")
    ap.add_argument("--server-confs", action="store_true",
                    help="write the 301 redirects into website/server/ (htaccess, Apache and nginx) and stop")
    args = ap.parse_args(argv)
    if args.server_confs:
        problems = sync_server_confs(write=True)
        for p in problems:
            print("error:", p, file=sys.stderr)
        if not problems:
            print("301 redirects written to website/server/ (htaccess, irc.xbnc.org-apache.conf, irc.xbnc.org.conf)")
        return 1 if problems else 0
    site = Site(Path(args.out).resolve(), args.url)
    site.build()
    problems = site.check() if args.check else site.errors
    for p in problems:
        print("error:", p, file=sys.stderr)
    if problems:
        return 1
    n = sum(1 for _ in site.out.rglob("*.html"))
    print(f"xIRC {site.version} website: {n} pages in {site.out}" + (" (checked)" if args.check else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
