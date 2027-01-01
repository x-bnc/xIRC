# Guía para desarrolladores

[English](../DEVELOPER_GUIDE.md) · **Español**

## Estructura del repositorio

```
src/xirc/
  __init__.py          versión
  app.py               punto de entrada, argumentos, logging, idioma del primer arranque
  protocol/            análisis IRC puro (message, isupport, ctcp, formatting)
  core/                sesión, transporte, proxy, estado, comandos, gestor, eventos, filtros, STS,
                       URLs irc://, dcc, plugins, mscript (scripts), certs, protection, updates, filehost,
                       xbnc (formato de inicio de sesión de xBNC y líneas del panel)
  spell.py             corrector ortográfico
  i18n.py, locales/    traducciones
  crash.py             informe de errores
  tui.py               interfaz de terminal
  config/              settings (JSON, redes conocidas), paths, secrets (keyring)
  storage/             history.py (SQLite + FTS5), logs.py (texto)
  ui/                  main_window, features, panels, input_line, buffers, render, theme, emoji, previews,
                       actions, dialogs/ (network_edit, xbnc_setup, wizard, preferences…)
  resources/           logotipos (logo-dark/light.png, mark.png), iconos y copias del CHANGELOG para «Novedades»
tests/                 fake_server.py, fake_proxy.py, conftest.py y pruebas
examples/plugins/      plugins de ejemplo (probados en tests/test_extras.py)
packaging/             linux, debian, fedora, arch, pyinstaller, windows, macos, icons
scripts/               build, iconos, capturas, revisión visual, documentación de comandos, i18n, enlaces, web
docs/                  documentación en inglés; docs/es/ en español
website/               la web irc.xbnc.org: textos, css/, js/, images/, fonts/, nginx/Apache (docs/es/WEBSITE.md)
```

## Ejecutar y depurar

```sh
pip install -r requirements-dev.txt && pip install -e .
xirc --portable /tmp/xirc-dev --debug      # configuración aislada y registro detallado
```

El registro de diagnóstico (`xirc.log`) muestra el tráfico (`<<`/`>>`) con las credenciales ocultas.

## Pruebas

```sh
QT_QPA_PLATFORM=offscreen python -m pytest            # todo
python -m pytest tests/test_session.py -k sasl         # un subconjunto
```

- `tests/fake_server.py`: servidor IRC asíncrono configurable (`caps=None` simula un servidor sin IRCv3;
  `fragment=True` envía byte a byte; `ssl_context` para TLS; `nicks_in_use`, `sasl_user/password`, …).
  `srv.send(línea)` inyecta tráfico y `srv.wait_for(prefijo)` espera lo que envía el cliente.
  Con `xbnc_accounts={"usuario": ("contraseña", ["Red1", "Red2"])}` inicia sesión a los clientes exactamente
  como xBNC (las mismas reglas que `crates/xbncd/src/downstream.rs`): `usuario/red@dispositivo:contraseña` en
  cualquier orden, los mismos mensajes de error y conexión de control solo con `soju.im/bouncer-networks` y sin red.
- `conftest.make_session()` crea una `Session` real con un `Recorder` de eventos (`rec.wait(predicado)`).
- Las pruebas TLS usan `trustme` para generar una CA temporal.
- `tests/test_ui.py` levanta la ventana completa en modo `offscreen` con el servidor simulado en otro hilo.
- `tests/test_connect.py`: bots de servicios, Login on Connect, modos de usuario, espera al inicio de sesión
  antes de entrar en canales, contraseñas erróneas, dirección local, redes conocidas, líneas del panel de xBNC y
  `/server servidor +puerto`.
- `tests/test_xbnc.py`: formato de inicio de sesión de xBNC, inicios rechazados, modo de todas las redes,
  historial, marcas de leído.
- `tests/test_fuzz.py`: fuzzing con Hypothesis de todos los analizadores (`XIRC_FUZZ_EXAMPLES=20000` para más
  casos). Encontró, por ejemplo, que un CR suelto podía quedar dentro de un mensaje.
- `tests/test_fish.py`, `tests/test_script_plugins.py`: cifrado FiSH y plugins Lua/JavaScript.
- `scripts/loadtest.py --check`: prueba de carga con límites (ver [PERFORMANCE.md](PERFORMANCE.md)).

## Revisión visual

```sh
QT_QPA_PLATFORM=offscreen python scripts/ui_review.py /tmp/revision es   # o en
```

Dibuja en PNG todos los menús (y submenús), las pestañas del editor de redes, el formulario de xBNC, el asistente
y todas las pestañas de las preferencias, con los temas oscuro y claro. Revísalos después de cambiar la interfaz
o el tema. `scripts/screenshots.py docs/images` genera las capturas del README.

`tests/test_ui.py::test_no_window_squashes_its_fields` abre todos los diálogos con todas las *Más opciones*
abiertas y en todas sus páginas, y falla si un campo, botón o casilla es más bajo de lo que necesita su texto o si
una etiqueta de varias líneas queda cortada. Lo mantienen dos piezas: `theme.keep_height()` da a cada uno de esos
controles la altura mínima de su texto, y un diálogo que puede crecer pone su contenido en `fit.FitScrollArea` y
llama a `fit.fit_window()` cuando algo se abre.

## Añadir un comando

En `core/commands.py`:

```python
@command("slap", N_("/slap nick"), N_("Golpea a alguien con una trucha"))
def c_slap(self, s: Session, key: str, args: str, raw: str) -> None:
    if not args:
        raise CommandError(_("Uso: /slap nick"))
    s.say(self._target_name(s, key), _("golpea a {nick} con una trucha").format(nick=_clean(args)),
          action=True, origin=key)
```

- El uso y la ayuda de `@command` usan `N_()` (se evalúan al importar) y se traducen al mostrarse.
- Lanza `CommandError` para errores de uso (se muestran en la ventana).
- Usa `_clean()` en todo texto del usuario (rechaza CR/LF/NUL).
- Pasa `origin=key` en `send()`/`say()` para que *labeled-response* lleve las respuestas a esa ventana.
- Añade una prueba en `tests/test_units.py`, regenera la referencia con `python scripts/gen_command_docs.py`
  (escribe `docs/COMMANDS.md` y `docs/es/COMMANDS.md`) y traduce los textos nuevos.

## Atender un comando o numérico del servidor

Añade `_on_<comando>` (en minúsculas) en `Session`, o una rama en `_on_numeric`. Actualiza `NetworkState`,
emite eventos y llama a `_mark_dirty(canal)` si cambia la lista de usuarios. Añade el caso al servidor simulado
si hace falta y una prueba de integración.

## Añadir un evento

1. Define un `@dataclass(frozen=True)` en `core/events.py` heredando de `Event`.
2. Emítelo desde la sesión con `self.emit(...)`.
3. En `MainWindow`, crea `_ev_<NombreDeClase>(self, e)`: se llama automáticamente.

## Añadir una preferencia o una opción de red

1. Campo con valor por defecto en `Preferences` o `NetworkConfig` (`config/settings.py`); la carga es tolerante
   a tipos. Valídalo en `NetworkConfig.validate()` si puede ser incorrecto.
2. Control en `ui/dialogs/preferences.py` o `ui/dialogs/network_edit.py` (creación y `_save`).
3. Efecto real en `MainWindow.apply_preferences`, en la sesión o donde se use. **No añadas opciones sin efecto.**
4. Documenta en `docs/CONFIGURATION.md` y `docs/es/CONFIGURATION.md`, y prueba que persiste.

## Añadir una red conocida

Añade un `NetworkPreset` a `NETWORK_PRESETS` en `config/settings.py` solo con datos comprobados en las páginas de
la propia red: servidor, puerto, TLS **solo si su certificado es válido**, método de inicio de sesión y bot de
servicios. Añádela a la tabla de `docs/NETWORKS.md` y `docs/es/NETWORKS.md` con la fuente.
`tests/test_connect.py` comprueba que todas las redes conocidas son válidas.

## Hilos

- Hilo Qt: toda la interfaz.
- Hilo `xirc-core`: bucle asyncio con todas las sesiones.
- De la UI al núcleo: `Manager.call(fn)` / `Manager.execute(...)` (usan `call_soon_threadsafe`).
- Del núcleo a la UI: eventos por `Bridge.event` (conexión en cola).
- Nunca llames a métodos de `Session` directamente desde la UI.

## Documentación

El inglés es el idioma principal de la documentación y el español el segundo. Cada documento existe en los dos:
`README.md` / `README.es.md` y los demás archivos de la raíz con `.es.md`, y `docs/X.md` / `docs/es/X.md`.
Cambia los dos en el mismo commit. `python scripts/check_links.py` comprueba que todos los enlaces relativos
apuntan a archivos que existen. El registro de cambios de *Ayuda → Novedades* es una copia en
`src/xirc/resources/` (`CHANGELOG.md` y `CHANGELOG.es.md`) que hace `scripts/build.sh`.

## Publicar una versión

Los responsables publican con `xirc-admin` (herramienta aparte, no va en el .zip). Las versiones las
**construye GitHub**, nunca un equipo personal, y no se publica nada si no pasan todas las comprobaciones:

1. `xirc-admin publish` comprueba la carpeta y sube `main` y la etiqueta `vX.Y.Z`.
2. `.github/workflows/release.yml` se ejecuta en este orden y se detiene en el primer fallo:
   - `version`: la etiqueta `vX.Y.Z` es válida y el CHANGELOG tiene su apartado. Después, cada trabajo de
     construcción ejecuta `scripts/set_version.py` con la etiqueta, que escribe la versión en `src/xirc/__init__.py`
     (el único sitio del que la lee el código; `pyproject.toml` la toma de ahí) y en los archivos de empaquetado.
   - `tests` (el reutilizable `tests.yml`): pruebas unitarias y de interfaz en Linux, Windows y macOS con Python
     3.10 y 3.13, pruebas contra servidores IRC reales, fuzzing y la prueba de carga.
   - `security` (el reutilizable `security.yml`): `pip-audit --strict` de las dependencias,
     `bandit -r src -ll`, `gitleaks` sobre toda la historia de git, `scripts/check_links.py`, la web con
     `scripts/build_site.py --check` y el catálogo de traducciones al día.
   - `build`, en `ubuntu-22.04`, `windows-latest` y `macos-latest`: construye cada paquete, **lo instala y
     ejecuta `xirc --self-test`** desde la copia instalada (la rueda en un entorno virtual limpio, el `.deb` con
     apt, el ejecutable de Linux, el instalador de Windows en modo silencioso, la app dentro del `.dmg` montado).
   - `draft`: comprueba que están todos los archivos, escribe `SHA256SUMS`, hace que GitHub firme la
     **procedencia** de cada archivo (`actions/attest-build-provenance`, repositorios públicos o GitHub
     Enterprise Cloud) y crea la versión como **borrador**.
3. `xirc-admin` descarga el borrador y lo verifica (archivos, `SHA256SUMS`, versión dentro de la rueda,
   `gh attestation verify` de cada archivo), firma `SHA256SUMS` con la clave Ed25519 de las versiones
   (`SHA256SUMS.sig`), comprueba la firma contra `core/update_keys.py` y solo entonces publica el borrador. Si
   falla cualquier paso, borra el borrador y la etiqueta.
4. Al publicar la versión se pone en marcha `.github/workflows/website.yml`, que actualiza
   <https://irc.xbnc.org> con la documentación de esa versión ([La web de xIRC](WEBSITE.md)).

Cualquiera puede comprobar que un archivo descargado lo construyó GitHub a partir de este repositorio:

```sh
gh attestation verify xIRC-<versión>-setup.exe --repo x-bnc/xIRC
```

`xirc --self-test` arranca xIRC sin ventana (offscreen, perfil temporal) y comprueba sus recursos, las
traducciones, la ventana principal con los temas oscuro y claro, la validación TLS, la base de datos del
historial con la búsqueda y el motor de scripts. Escribe `xIRC X.Y.Z self-test OK` y sale con 0, o enumera lo que
ha fallado y sale con 1.

A mano, sin GitHub (para probar el empaquetado):

1. Actualiza la versión en `src/xirc/__init__.py`, `pyproject.toml`, `packaging/*`, `CHANGELOG.md` y
   `CHANGELOG.es.md`.
2. `sh scripts/build.sh` (las pruebas deben pasar).
3. Construye los paquetes en cada plataforma (ver [INSTALL.md](../../INSTALL.es.md)).
4. Regenera capturas si cambió la interfaz: `python scripts/screenshots.py docs/images`.
5. Firma: `packaging/signing/sign-release.sh dist` firma los binarios (si hay certificados), genera
   `SHA256SUMS` y, con `XIRC_UPDATE_SIGNING_KEY`, `SHA256SUMS.sig` para el actualizador. La primera vez genera
   las claves con `python scripts/release_sign.py keygen`, guarda la privada como secreto de GitHub y pon la
   pública en `src/xirc/core/update_keys.py`.
6. Catálogo de plugins: `python scripts/build_catalog.py plugins-catalog <url base> > plugins-catalog/index.json`.

## Traducciones

Ver [TRANSLATING.md](TRANSLATING.md). Los textos se escriben en español dentro de `_()`.

## Pruebas contra servidores reales

`tests/integration/` arranca Ergo e InspIRCd con `docker compose` y ejecuta la sesión real contra ellos:

```sh
docker compose -f tests/integration/docker-compose.yml up -d
XIRC_IT_SERVERS=ergo=127.0.0.1:6667,inspircd=127.0.0.1:6668 python -m pytest tests/integration
```

Sin `XIRC_IT_SERVERS` estas pruebas se omiten. En GitHub Actions las ejecuta el trabajo `real-servers`.

## Rendimiento

`python scripts/benchmark.py` (ver [PERFORMANCE.md](PERFORMANCE.md)).
