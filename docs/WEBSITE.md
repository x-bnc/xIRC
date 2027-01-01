# The xIRC website

**English** · [Español](es/WEBSITE.md)

The website <https://irc.xbnc.org> has two parts:

| Address | Content | Source |
|---|---|---|
| `/`, `/es/`, `/fr/`, `/de/`, `/pt/`, `/it/` | Landing page (strengths, xBNC, screenshots, themes, downloads) | `website/content.py` |
| `/wiki/` and `/es/wiki/` | Wiki: installation, xBNC, networks, commands, configuration… | The documentation of this repository |

The wiki is not written on the website: `scripts/build_site.py` converts the documentation of the repository
(`README`, `INSTALL`, `FAQ`, `SECURITY`, `CHANGELOG`, `docs/…`, in English and Spanish) into pages with the
website's design. A change to the documentation is a change to the wiki, reviewed and published with the code.

The result is a static site (HTML, CSS, a little JavaScript and images): no database, no PHP, no CMS and no
fonts from other sites. The only outside request is Google Analytics, and only after the visitor accepts it
(see [Analytics and privacy](#analytics-and-privacy)). It works without JavaScript; with it, it adds the theme switch, the search,
the gallery and the animations.

The generated website has the same layout as the other xBNC websites; its folder is uploaded as it is to the
server's web root (with Apache, its `.htaccess` does the rest):

```
.htaccess  404.html  css/  de/  es/  favicon.ico  fonts/  fr/  images/  index.html  it/  js/  privacy/  pt/  robots.txt  sitemap.xml  site.webmanifest  wiki/
```

Every link is relative, so the website also works opened from the disk (`index.html` in a browser) to review it.
Opened that way the browser does not load the Inter font (it uses a system font) and the address shows
`index.html`; on the server both are as intended.

| Path | Content |
|---|---|
| `index.html`, `wiki/`, `privacy/` | English: the landing page, the wiki and the privacy page |
| `es/` | Spanish: `es/index.html`, `es/wiki/` and `es/privacidad/` |
| `fr/`, `de/`, `pt/`, `it/` | The landing page and the privacy page in French, German, Brazilian Portuguese and Italian (they link to the English wiki and say so) |
| `css/`, `js/` | The style, the theme colors and the script (with a hash in their names), and the search indexes |
| `images/` | Logos, screenshots in each language, icons and share images |
| `fonts/` | The Inter font (WOFF2) and its license, `OFL.txt` |
| `404.html`, `favicon.ico`, `robots.txt`, `sitemap.xml`, `site.webmanifest` | Error page, icon, search engines and web manifest |
| `.htaccess` | Apache: HTTPS, 301 redirects, security headers, cache, compression and the 404 page (from `website/server/htaccess`) |

## What it has

- Dark (charcoal) and light themes: the visitor's choice, else the system's. The animations are turned off when
  the system asks for reduced motion.
- The landing page in six languages and the wiki in English and Spanish, with `hreflang` links between the
  versions of each page, a language menu and a discreet suggestion, written in the visitor's language, when the
  browser prefers another language that the page has (never an automatic redirect).
- Screenshots of the app in the language of each page (`docs/images/<language>/`, made with
  `scripts/screenshots.py`), and a preview of every built-in theme drawn from the colors in
  `src/xirc/ui/theme.py`, with the names from the app's own translations: the website cannot show a theme or a
  name that the app does not have.
- A wiki with a search box (press `/`), a page list, an "On this page" index, previous/next links and a link to
  edit each page on GitHub.
- Adapted to mobiles, tablets, laptops and large screens.
- SEO: a title, description and canonical address on every page, Open Graph and Twitter cards with an image,
  structured data (`SoftwareApplication`, `TechArticle`, `BreadcrumbList`), `sitemap.xml` with both languages,
  `robots.txt` and a `404.html` page, and a share image for each language.
- Friendly addresses: every page is a folder (`/wiki/networks/`, `/es/wiki/networks/`, `/es/privacidad/`), and
  `sitemap.xml` lists every one of them with its versions in the other languages. Old or guessed addresses get a
  permanent redirect (301), see [Redirects](#redirects).
- Speed: WebP images with their sizes, CSS and JavaScript with a hash in their names (cached for a year), gzip.
- Typography: Inter, served from the website itself (Latin characters only, about 140 KB for four weights).

## Analytics and privacy

The website counts visits with Google Analytics 4 (ID `G-WDKLSYZQ2M`, `GA_ID` in `website/content.py`), but
only with the visitor's permission:

- Every page has a banner with **Accept** and **Reject** and a link to the privacy page. Until the visitor
  presses **Accept**, nothing is loaded from Google and no cookie is stored. Without JavaScript, the banner is not
  shown and nothing is loaded.
- The choice is kept in the browser's local storage (`xirc-consent`). **Cookies** at the bottom of every page
  opens the banner again; rejecting after accepting deletes the `_ga` cookies.
- `js/site.js` loads `gtag.js` with Google Consent Mode v2: everything denied by default and only
  `analytics_storage` granted after **Accept**. Google signals and ad personalization are turned off.
- The privacy page (`/privacy/`, `/es/privacidad/`, `/fr/confidentialite/`, `/de/datenschutz/`,
  `/pt/privacidade/`, `/it/privacy/`) says what is measured, the cookies and how long they last, how to change
  the choice and who is responsible. Its texts are in `PRIVACY` in `website/content.py`.
- The Content-Security-Policy in `website/server/` allows `https://www.googletagmanager.com` for the script and
  `https://*.google-analytics.com`, `https://*.analytics.google.com` and `https://*.googletagmanager.com` for the
  measurements, and nothing else from outside. `--check` fails if a server file does not allow them.

To stop using Analytics, set `GA_ID = ""`: the banner and the script are no longer added to the pages.

## Redirects

The redirects are written in one place, `redirect_rules()` in `scripts/build_site.py`, and copied into the three
server files between the `>>> 301 redirects` and `<<< 301 redirects` lines:
`website/server/htaccess`, `irc.xbnc.org-apache.conf` and `irc.xbnc.org.conf` (nginx). After changing a rule
or adding a wiki page, run:

```sh
python scripts/build_site.py --server-confs
```

`--check` fails if a server file has other rules than the generator. Every redirect is permanent (301):

| From | To |
|---|---|
| `/index.html`, `/wiki/index.html`… | The folder itself: `/`, `/wiki/`… |
| `/wiki/networks.html` (any old `.html` name that does not exist) | `/wiki/networks/` |
| `/en/`, `/en/…` | `/`, `/…` (English is at the root) |
| `/wiki/es/…` | `/es/wiki/…` |
| The names of the documents in the repository: `/docs/NETWORKS.md`, `/NETWORKS.md`, `/docs/es/NETWORKS.md`, `/README.es.md`… | Their wiki page: `/wiki/networks/`, `/es/wiki/networks/`, `/es/wiki/overview/`… |
| `/download`, `/es/descargas`, `/fr/telechargement`… | The download section of the landing page in that language |
| `/docs`, `/es/docs` | The wiki |
| `/cookies`, `/es/cookies`, `/es/privacy`… | The privacy page in that language |
| `/changelog` | `/wiki/changelog/` |
| `/github`, `/source` | The repository on GitHub |

With Apache and `.htaccess`, rewriting needs `AllowOverride All` and `Options +SymLinksIfOwnerMatch` (or
`FollowSymLinks`) in the website's folder. The Apache virtual host in `irc.xbnc.org-apache.conf` has the rules
itself, so it keeps `AllowOverride None`.

## Building it on your computer

The generator needs Python 3.11 or later (Markdown and Pillow; xIRC itself still runs on 3.10).

```sh
pip install -r requirements-site.txt
python scripts/build_site.py --out site --check
python -m http.server -d site 8000        # open http://localhost:8000
```

`--check` fails if a link or an anchor points to a page that does not exist, if a page has no title or
description, or if the Content-Security-Policy in `website/server/` does not allow the website's only inline
script (the one that applies the theme before the page is drawn).

To change the texts of the landing page, edit `website/content.py`; the design is in `website/css/site.css`
and `website/js/site.js`, and the font in `website/fonts/`. The share images (`website/images/og-<language>.png`)
are drawn with `python scripts/site_og_image.py`, and the screenshots with
`QT_QPA_PLATFORM=offscreen python scripts/screenshots.py docs/images/<language> <language>` (English:
`docs/images en`).

## How it is published

`.github/workflows/website.yml` builds the website with `--check` and uploads it to the server with `rsync` over
SSH. It runs:

- by itself, when a release is published (`xirc-admin publish`), so the website always matches the latest release;
- by hand: *Actions → Website → Run workflow*, or `xirc-admin site`.

While the repository is private it refuses to publish, because the download buttons would lead to files nobody
can download. To publish a preview anyway, run it by hand with *Publish while the repository is private*
(`xirc-admin site --private`).

The connection is verified: the workflow only accepts the server key saved in `XIRC_SITE_KNOWN_HOSTS`, and the
SSH key it uses can only write in the website folder.

## Setting up the server (once)

These steps are for a VPS with Ubuntu or Debian and nginx. With Apache, use
`website/server/irc.xbnc.org-apache.conf` instead of the nginx files; if you cannot change Apache's
configuration, the website's own `.htaccess` applies the same rules (it needs `AllowOverride All`).

**1. DNS.** In your domain's DNS, add an `A` record (and `AAAA` if the VPS has IPv6) for `irc` pointing to the
VPS. Check it with `dig +short irc.xbnc.org`.

**2. Website folder and deployment user.**

```sh
sudo adduser --system --group --shell /bin/sh --home /home/xirc-site xirc-site
sudo install -d -o xirc-site -g www-data -m 755 /var/www/irc.xbnc.org
sudo apt install rsync nginx certbot python3-certbot-nginx
```

**3. The SSH key of GitHub Actions** (made on your computer, it is only for the website):

```sh
ssh-keygen -t ed25519 -N "" -C "xirc-website" -f xirc-site-key
```

On the VPS, allow that key only to write with `rsync` into the website folder (`rrsync`; on older systems it is
in `/usr/share/doc/rsync/scripts/rrsync`):

```sh
sudo install -d -o xirc-site -m 700 /home/xirc-site/.ssh
echo 'command="/usr/bin/rrsync /var/www/irc.xbnc.org",restrict ssh-ed25519 AAAA… xirc-website' | sudo tee /home/xirc-site/.ssh/authorized_keys
sudo chown xirc-site /home/xirc-site/.ssh/authorized_keys && sudo chmod 600 /home/xirc-site/.ssh/authorized_keys
```

Replace `ssh-ed25519 AAAA… xirc-website` with the content of `xirc-site-key.pub`.

**4. nginx and the certificate.**

```sh
sudo cp website/server/irc.xbnc.org-headers.conf /etc/nginx/snippets/
sudo cp website/server/irc.xbnc.org.conf /etc/nginx/sites-available/
sudo ln -s /etc/nginx/sites-available/irc.xbnc.org.conf /etc/nginx/sites-enabled/
sudo certbot certonly --webroot -w /var/www/irc.xbnc.org -d irc.xbnc.org
sudo nginx -t && sudo systemctl reload nginx
```

The first time, before the certificate exists, nginx does not start with the HTTPS block: comment out the second
`server { … }` block, reload nginx, run `certbot`, uncomment it and reload again. certbot renews the
certificate by itself.

**5. GitHub.** In the repository, *Settings → Environments → New environment* `website` (you can require your
approval before each publication), and in it:

| Type | Name | Value |
|---|---|---|
| Secret | `XIRC_SITE_SSH_KEY` | The content of `xirc-site-key` (the private key) |
| Secret | `XIRC_SITE_KNOWN_HOSTS` | The output of `ssh-keyscan -t ed25519 irc.xbnc.org`, checked against `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` on the VPS |
| Variable | `XIRC_SITE_HOST` | `irc.xbnc.org` (or the VPS address) |
| Variable | `XIRC_SITE_USER` | `xirc-site` |
| Variable | `XIRC_SITE_PORT` | The SSH port, if it is not 22 (optional) |

Then delete `xirc-site-key` from your computer or keep it offline.

**6. First publication:** `xirc-admin site` (or *Run workflow*). At the end the workflow opens the website and
checks that it shows the current version.

## Dependencies and security

Markdown and Pillow are only used to build the website; they are not part of xIRC. The security checks
(`security.yml`) audit them with `pip-audit` like every other dependency. One Pillow advisory,
CVE-2026-137940 (a crash in `ImageMath` integer division), has no fixed release yet and is ignored explicitly in
`security.yml`: the generator never uses `ImageMath` and only reads images from this repository. Remove the
exception when Pillow publishes a fix.

## After the launch

- Add the website to Google Search Console and Bing Webmaster Tools and send them `https://irc.xbnc.org/sitemap.xml`.
- In Google Analytics (property of `G-WDKLSYZQ2M`), keep **Google signals** and the advertising links turned off and
  set the data retention you want (*Admin → Data collection and modification → Data retention*).
- Check the headers with `curl -sI https://irc.xbnc.org/` and the speed with PageSpeed Insights.
