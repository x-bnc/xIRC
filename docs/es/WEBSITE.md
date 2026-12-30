# La web de xIRC

[English](../WEBSITE.md) · **Español**

La web <https://irc.xbnc.org> tiene dos partes:

| Dirección | Contenido | Origen |
|---|---|---|
| `/`, `/es/`, `/fr/`, `/de/`, `/pt/`, `/it/` | Página principal (puntos fuertes, xBNC, capturas, temas, descargas) | `website/content.py` |
| `/wiki/` y `/es/wiki/` | Wiki: instalación, xBNC, redes, comandos, configuración… | La documentación de este repositorio |

La wiki no se escribe en la web: `scripts/build_site.py` convierte la documentación del repositorio (`README`,
`INSTALL`, `FAQ`, `SECURITY`, `CHANGELOG`, `docs/…`, en inglés y en español) en páginas con el diseño de la web.
Un cambio en la documentación es un cambio en la wiki, revisado y publicado junto con el código.

El resultado es una web estática (HTML, CSS, algo de JavaScript e imágenes): sin base de datos, sin PHP, sin
CMS, sin fuentes de otros sitios, rastreadores ni peticiones externas. Funciona sin JavaScript; con él añade el cambio de tema,
el buscador, la galería y las animaciones.

La web generada tiene la misma estructura que las demás webs de xBNC; su carpeta se sube tal cual a la raíz web
del servidor (con Apache, su `.htaccess` hace el resto):

```
.htaccess  404.html  css/  de/  es/  favicon.ico  fonts/  fr/  images/  index.html  it/  js/  pt/  robots.txt  sitemap.xml  site.webmanifest  wiki/
```

Todos los enlaces son relativos, así que la web también funciona abierta desde el disco (`index.html` en un
navegador) para revisarla. Abierta así, el navegador no carga la fuente Inter (usa una del sistema) y la dirección
muestra `index.html`; en el servidor las dos cosas son como deben.

| Ruta | Contenido |
|---|---|
| `index.html`, `wiki/` | Inglés: la página principal y la wiki |
| `es/` | Español: `es/index.html` y `es/wiki/` |
| `fr/`, `de/`, `pt/`, `it/` | La página principal en francés, alemán, portugués de Brasil e italiano (enlazan la wiki en inglés y lo indican) |
| `css/`, `js/` | El estilo, los colores de los temas y el script (con un hash en el nombre), y los índices del buscador |
| `images/` | Logotipos, capturas en cada idioma, iconos e imágenes para compartir |
| `fonts/` | La fuente Inter (WOFF2) y su licencia, `OFL.txt` |
| `404.html`, `favicon.ico`, `robots.txt`, `sitemap.xml`, `site.webmanifest` | Página de error, icono, buscadores y manifiesto web |
| `.htaccess` | Apache: HTTPS, cabeceras de seguridad, caché, compresión y la página 404 (sale de `website/server/htaccess`) |

## Qué tiene

- Tema oscuro (carbón) y claro: el que elija el visitante o, si no, el del sistema. Las animaciones se desactivan
  cuando el sistema pide reducir el movimiento.
- La página principal en seis idiomas y la wiki en inglés y español, con enlaces `hreflang` entre las versiones de
  cada página, un menú de idioma y una sugerencia discreta, escrita en el idioma del visitante, cuando el navegador
  prefiere otro idioma que la página tiene (nunca una redirección automática).
- Capturas de la aplicación en el idioma de cada página (`docs/images/<idioma>/`, hechas con
  `scripts/screenshots.py`), y una vista previa de cada tema incluido dibujada con los colores de
  `src/xirc/ui/theme.py` y los nombres de las propias traducciones de la aplicación: la web no puede mostrar un
  tema ni un nombre que la aplicación no tenga.
- Una wiki con buscador (pulsa `/`), lista de páginas, índice «En esta página», enlaces anterior/siguiente y un
  enlace para editar cada página en GitHub.
- Adaptada a móviles, tabletas, portátiles y pantallas grandes.
- SEO: título, descripción y dirección canónica en cada página, tarjetas Open Graph y Twitter con imagen, datos
  estructurados (`SoftwareApplication`, `TechArticle`, `BreadcrumbList`), `sitemap.xml` con los dos idiomas,
  `robots.txt`, página `404.html` y una imagen para compartir por idioma.
- Velocidad: imágenes WebP con su tamaño, CSS y JavaScript con un hash en el nombre (en caché un año), gzip.
- Tipografía: Inter, servida desde la propia web (solo caracteres latinos, unos 140 KB para cuatro grosores).

## Generarla en tu equipo

El generador necesita Python 3.11 o posterior (Markdown y Pillow; xIRC sigue funcionando con 3.10).

```sh
pip install -r requirements-site.txt
python scripts/build_site.py --out site --check
python -m http.server -d site 8000        # abre http://localhost:8000
```

`--check` falla si un enlace o un ancla apunta a una página que no existe, si una página no tiene título o
descripción, o si la Content-Security-Policy de `website/server/` no permite el único script en línea de la web
(el que aplica el tema antes de dibujar la página).

Para cambiar los textos de la página principal, edita `website/content.py`; el diseño está en
`website/css/site.css` y `website/js/site.js`, y la fuente en `website/fonts/`. Las imágenes para compartir
(`website/images/og-<idioma>.png`) se dibujan con `python scripts/site_og_image.py`, y las capturas con
`QT_QPA_PLATFORM=offscreen python scripts/screenshots.py docs/images/<idioma> <idioma>` (inglés:
`docs/images en`).

## Cómo se publica

`.github/workflows/website.yml` genera la web con `--check` y la sube al servidor con `rsync` por SSH. Se ejecuta:

- sola, al publicar una versión (`xirc-admin publish`), así que la web siempre corresponde a la última versión;
- a mano: *Actions → Website → Run workflow*, o `xirc-admin site`.

Mientras el repositorio sea privado se niega a publicar, porque los botones de descarga llevarían a archivos que
nadie puede descargar. Para publicar una vista previa de todas formas, ejecútalo a mano con *Publish while the
repository is private* (`xirc-admin site --private`).

La conexión se verifica: el flujo solo acepta la clave del servidor guardada en `XIRC_SITE_KNOWN_HOSTS`, y la
clave SSH que usa solo puede escribir en la carpeta de la web.

## Preparar el servidor (una vez)

Estos pasos son para un VPS con Ubuntu o Debian y nginx. Con Apache, usa
`website/server/irc.xbnc.org-apache.conf` en lugar de los archivos de nginx; si no puedes cambiar la
configuración de Apache, el `.htaccess` de la propia web aplica las mismas reglas (necesita `AllowOverride All`).

**1. DNS.** En el DNS de tu dominio, añade un registro `A` (y `AAAA` si el VPS tiene IPv6) para `irc` que apunte
al VPS. Compruébalo con `dig +short irc.xbnc.org`.

**2. Carpeta de la web y usuario de publicación.**

```sh
sudo adduser --system --group --shell /bin/sh --home /home/xirc-site xirc-site
sudo install -d -o xirc-site -g www-data -m 755 /var/www/irc.xbnc.org
sudo apt install rsync nginx certbot python3-certbot-nginx
```

**3. La clave SSH de GitHub Actions** (se crea en tu equipo y solo sirve para la web):

```sh
ssh-keygen -t ed25519 -N "" -C "xirc-website" -f xirc-site-key
```

En el VPS, permite a esa clave solo escribir con `rsync` en la carpeta de la web (`rrsync`; en sistemas antiguos
está en `/usr/share/doc/rsync/scripts/rrsync`):

```sh
sudo install -d -o xirc-site -m 700 /home/xirc-site/.ssh
echo 'command="/usr/bin/rrsync /var/www/irc.xbnc.org",restrict ssh-ed25519 AAAA… xirc-website' | sudo tee /home/xirc-site/.ssh/authorized_keys
sudo chown xirc-site /home/xirc-site/.ssh/authorized_keys && sudo chmod 600 /home/xirc-site/.ssh/authorized_keys
```

Sustituye `ssh-ed25519 AAAA… xirc-website` por el contenido de `xirc-site-key.pub`.

**4. nginx y el certificado.**

```sh
sudo cp website/server/irc.xbnc.org-headers.conf /etc/nginx/snippets/
sudo cp website/server/irc.xbnc.org.conf /etc/nginx/sites-available/
sudo ln -s /etc/nginx/sites-available/irc.xbnc.org.conf /etc/nginx/sites-enabled/
sudo certbot certonly --webroot -w /var/www/irc.xbnc.org -d irc.xbnc.org
sudo nginx -t && sudo systemctl reload nginx
```

La primera vez, antes de que exista el certificado, nginx no arranca con el bloque HTTPS: comenta el segundo
bloque `server { … }`, recarga nginx, ejecuta `certbot`, descoméntalo y vuelve a recargar. certbot renueva el
certificado solo.

**5. GitHub.** En el repositorio, *Settings → Environments → New environment* `website` (puedes exigir tu
aprobación antes de cada publicación), y en él:

| Tipo | Nombre | Valor |
|---|---|---|
| Secret | `XIRC_SITE_SSH_KEY` | El contenido de `xirc-site-key` (la clave privada) |
| Secret | `XIRC_SITE_KNOWN_HOSTS` | La salida de `ssh-keyscan -t ed25519 irc.xbnc.org`, comprobada con `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` en el VPS |
| Variable | `XIRC_SITE_HOST` | `irc.xbnc.org` (o la dirección del VPS) |
| Variable | `XIRC_SITE_USER` | `xirc-site` |
| Variable | `XIRC_SITE_PORT` | El puerto SSH, si no es el 22 (opcional) |

Después borra `xirc-site-key` de tu equipo o guárdala sin conexión.

**6. Primera publicación:** `xirc-admin site` (o *Run workflow*). Al terminar, el flujo abre la web y comprueba
que muestra la versión actual.

## Dependencias y seguridad

Markdown y Pillow solo se usan para generar la web; no forman parte de xIRC. Las revisiones de seguridad
(`security.yml`) las auditan con `pip-audit` como al resto de dependencias. Un aviso de Pillow,
CVE-2026-137940 (un cierre inesperado en la división entera de `ImageMath`), todavía no tiene versión corregida y
se ignora de forma explícita en `security.yml`: el generador nunca usa `ImageMath` y solo lee imágenes de este
repositorio. Quita la excepción cuando Pillow publique la corrección.

## Después del lanzamiento

- Añade la web a Google Search Console y a Bing Webmaster Tools y envíales `https://irc.xbnc.org/sitemap.xml`.
- Comprueba las cabeceras con `curl -sI https://irc.xbnc.org/` y la velocidad con PageSpeed Insights.
