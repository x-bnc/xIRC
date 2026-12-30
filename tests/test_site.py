"""The website irc.xbnc.org (scripts/build_site.py): it builds, every link works and it says only true things."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "website"))
from content import PAGES  # noqa: E402  (website/content.py)

needs_generator = pytest.mark.skipif(sys.version_info < (3, 11),
                                     reason="the website generator needs Python 3.11+ (requirements-site.txt)")
build_site = None


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    global build_site
    import build_site as bs
    build_site = bs
    s = build_site.Site(tmp_path_factory.mktemp("site"), "https://irc.xbnc.org")
    s.build()
    return s


@needs_generator
def test_builds_without_broken_links_anchors_or_texts(site):
    assert site.check() == []
    assert len(site.links) > 1000  # the check really looked at the links


@needs_generator
def test_layout_is_the_one_of_the_xbnc_websites(site):
    top = sorted(p.name + ("/" if p.is_dir() else "") for p in site.out.iterdir())
    assert top == [".htaccess", "404.html", "css/", "de/", "es/", "favicon.ico", "fonts/", "fr/", "images/", "index.html", "it/",
                   "js/", "pt/", "robots.txt", "site.webmanifest", "sitemap.xml", "wiki/"]
    assert sorted(p.name for p in (site.out / "fonts").iterdir()) == [
        "OFL.txt", "inter-400.woff2", "inter-600.woff2", "inter-700.woff2", "inter-800.woff2"]
    assert (site.out / "es/index.html").exists() and (site.out / "es/wiki/index.html").exists()
    for lang in ("fr", "de", "pt", "it"):     # the landing page only: they use the English wiki
        assert sorted(p.name for p in (site.out / lang).iterdir()) == ["index.html"], lang
    assert sorted(p.name for p in (site.out / "js").iterdir() if p.name.startswith("search")) == ["search-en.js", "search-es.js"]


@needs_generator
def test_works_opened_from_the_disk(site):
    """Relative links only (file://), every one of them points to a file; the 404 page keeps root links."""
    for page in site.out.rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        if page == site.out / "404.html":
            assert 'href="/css/' in html
            continue
        assert not re.search(r'(?:href|src|data-index)="/(?!/)', html), page
        for u in re.findall(r'(?:href|src|data-index)="([^"#:]+)(?:#[^"]*)?"', html):
            target = (page.parent / u).resolve()
            if u.endswith("/") or target.is_dir():
                target = target / "index.html"
            assert target.exists(), (page, u)
    assert 'url("../fonts/inter-400.woff2")' in next((site.out / "css").glob("site.*.css")).read_text(encoding="utf-8")


@needs_generator
def test_htaccess_matches_the_server_configuration(site):
    ht = (site.out / ".htaccess").read_text(encoding="utf-8")
    assert build_site.THEME_JS_HASH in ht and "ErrorDocument 404 /404.html" in ht and "Strict-Transport-Security" in ht


@needs_generator
def test_every_page_in_both_languages_and_in_the_sitemap(site):
    sitemap = (site.out / "sitemap.xml").read_text(encoding="utf-8")
    for _sec, slug, en, es in PAGES:
        assert (ROOT / en).exists() and (ROOT / es).exists()
        for url in (f"/wiki/{slug}/", f"/es/wiki/{slug}/"):
            assert (site.out / url.lstrip("/") / "index.html").exists()
            assert f"<loc>https://irc.xbnc.org{url}</loc>" in sitemap
    for url in ("/", "/es/", "/wiki/", "/es/wiki/"):
        assert f"<loc>https://irc.xbnc.org{url}</loc>" in sitemap
    assert "Sitemap: https://irc.xbnc.org/sitemap.xml" in (site.out / "robots.txt").read_text(encoding="utf-8")


@needs_generator
def test_seo_basics_on_every_page(site):
    for page in site.out.rglob("index.html"):
        html = page.read_text(encoding="utf-8")
        rel = "/" + page.parent.relative_to(site.out).as_posix().replace(".", "").strip("/") + "/"
        rel = rel.replace("//", "/")
        assert len(re.findall(r"<h1[ >]", html)) == 1, rel
        assert re.search(r'<meta name="description" content="[^"]{40,}">', html), rel
        assert f'<link rel="canonical" href="https://irc.xbnc.org{rel}">' in html, rel
        assert 'hreflang="en"' in html and 'hreflang="es"' in html and 'hreflang="x-default"' in html, rel
        assert '<meta property="og:image"' in html, rel
        first = rel.strip("/").split("/")[0]
        lang = first if first in ("es", "fr", "de", "pt", "it") else "en"
        assert re.search(rf'<html [^>]*\blang="{lang}"', html), rel
    assert 'name="robots" content="noindex"' in (site.out / "404.html").read_text(encoding="utf-8")


@needs_generator
def test_download_buttons_point_to_the_files_release_yml_publishes(site):
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    html = (site.out / "index.html").read_text(encoding="utf-8")
    v = site.version
    links = set(re.findall(r'href="https://github.com/x-bnc/xIRC/releases/download/v' + re.escape(v) + r'/([^"]+)"', html))
    assert links == {f"xIRC-{v}-setup.exe", f"xIRC-{v}-windows-portable.zip", f"xIRC-{v}.dmg", f"xirc_{v}_amd64.deb",
                     f"xirc-{v}-linux-x86_64.tar.gz", f"xirc-{v}-py3-none-any.whl", "SHA256SUMS"}
    for name in ("xirc-$VERSION-py3-none-any.whl", "xirc-$VERSION-linux-x86_64.tar.gz", "xIRC-$VERSION-setup.exe",
                 "xIRC-$VERSION-windows-portable.zip", "xIRC-$VERSION.dmg", "xirc_\"$VERSION\"_*.deb"):
        assert name in workflow, name
    assert "amd64" in (ROOT / "packaging/debian/build-deb.sh").read_text(encoding="utf-8") or "dpkg --print-architecture" in (
        ROOT / "packaging/debian/build-deb.sh").read_text(encoding="utf-8")


@needs_generator
def test_content_security_policy_allows_only_the_theme_script(site):
    for page in site.out.rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        inline = re.findall(r"<script>(.*?)</script>", html, re.S)
        assert inline == [build_site.THEME_JS], page
        assert not re.search(r"\son[a-z]+=", html), page  # no inline event handlers
        assert ' style="' not in html, page
    for conf in (ROOT / "website/server").glob("*.conf"):
        text = conf.read_text(encoding="utf-8")
        if "Content-Security-Policy" in text:
            assert build_site.THEME_JS_HASH in text and "default-src 'none'" in text, conf


@needs_generator
def test_no_real_server_names_or_external_requests(site):
    for page in site.out.rglob("*"):
        if page.suffix in (".html", ".css", ".js", ".json", ".xml"):
            text = page.read_text(encoding="utf-8")
            # examples use bnc.example.com: no real server of the xBNC domain appears on the website
            assert set(re.findall(r"\b([a-z0-9-]+)\.xbnc\.org\b", text)) <= {"irc"}, page
            # every resource is loaded from the site itself (links to other sites are fine)
            assert not re.search(r'<(?:script|link|img)[^>]+(?:src|href)="https?://(?!irc\.xbnc\.org)', text.replace(
                'rel="canonical"', "").replace('rel="alternate"', "")), page


def test_the_app_opens_existing_pages():
    from xirc import i18n
    from xirc.ui.main_window import website_url
    try:
        for lang, home, wiki in (("es", "https://irc.xbnc.org/es/", "https://irc.xbnc.org/es/wiki/"),
                                 ("en", "https://irc.xbnc.org/", "https://irc.xbnc.org/wiki/")):
            i18n.set_language(lang)
            assert website_url() == home and website_url("wiki/") == wiki
    finally:
        i18n.set_language("es")


@needs_generator
def test_author_and_fictional_examples(site):
    """The site names the author on every page (footer, metadata), and its examples use fictional networks:
    real ones appear only where the wiki documents what xIRC does with them (its list of networks, logins)."""
    from xirc import AUTHOR
    pages = sorted(site.out.rglob("*.html"))
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert f'<meta name="author" content="{AUTHOR}">' in html.replace("&#x27;", "'"), page
        assert AUTHOR in html.split('class="wrap footer-bottom"', 1)[1], page
        assert "@mirc" not in html and "/mirc" not in html, page
    for landing in (site.out / "index.html", site.out / "es" / "index.html"):
        text = re.sub(r"<[^>]+>", " ", landing.read_text(encoding="utf-8"))
        assert not re.search(r"undernet|libera|quakenet|efnet|ircnet|dalnet|oftc|rizon|gamesurge", text, re.I), landing
        assert "ExampleNet" in text and "xirc" in text
    home = (site.out / "index.html").read_text(encoding="utf-8")
    ld = [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', home, re.S)]
    app = next(b for b in ld if b.get("@type") == "SoftwareApplication")
    assert app["author"] == {"@type": "Person", "name": AUTHOR} == app["copyrightHolder"]


@needs_generator
def test_landing_in_six_languages_with_its_own_screenshots_and_the_apps_themes(site):
    import json as _json
    for lang in ("en", "es", "fr", "de", "pt", "it"):
        page = site.out / ("index.html" if lang == "en" else f"{lang}/index.html")
        html = page.read_text(encoding="utf-8")
        assert f' lang="{lang}" data-theme' in html
        for other in ("en", "es", "fr", "de", "pt", "it"):
            assert f'hreflang="{other}"' in html, (lang, other)
        if lang != "en":
            assert f"xirc-dark-{lang}.webp" in html, lang        # the screenshots of that language
        # every built-in theme of the app, with the name of the app's catalog
        for key in ("dark", "light", "midnight", "paper", "amber"):
            assert f"th-{key}" in html
        if lang not in ("en", "es"):
            cat = _json.loads((ROOT / f"src/xirc/locales/{lang}.json").read_text(encoding="utf-8"))
            assert cat["Medianoche"] in html
        assert "windows-portable.zip" in html
        steps = re.search(r'<ol class="steps">(.*?)</ol>', html, re.S).group(1)   # how to add your xBNC
        assert "Pegar conexiones de xBNC" not in steps and "Paste xBNC connections" not in steps
        assert "YOUR_PASSWORD" in steps
    css = next(p for p in (site.out / "css").glob("themes.*.css")).read_text(encoding="utf-8")
    assert ".th-amber{" in css and "--th-a:#ffb000" in css
