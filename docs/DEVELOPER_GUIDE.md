# Guía para desarrolladores

## Estructura del repositorio

```
src/xirc/
  __init__.py          versión
  app.py               punto de entrada, argumentos, logging
  protocol/            análisis IRC puro (message, isupport, ctcp, formatting)
  core/                sesión, transporte, proxy, estado, comandos, gestor, eventos, filtros, STS,
                       URLs irc://, dcc, plugins, mscript (scripts), certs, protection, updates, filehost
  spell.py             corrector ortográfico
  i18n.py, locales/    traducciones
  crash.py             informe de errores
  tui.py               interfaz de terminal
  config/              settings (JSON), paths, secrets (keyring)
  storage/             history.py (SQLite + FTS5), logs.py (texto)
  ui/                  main_window, features, panels, input_line, buffers, render, theme, emoji, previews,
                       actions, dialogs/
  resources/           logotipos (logo-dark/light.png, mark.png) e iconos
tests/                 fake_server.py, fake_proxy.py, conftest.py y pruebas
examples/plugins/      plugins de ejemplo (probados en tests/test_extras.py)
packaging/             linux, debian, fedora, arch, pyinstaller, windows, macos, icons
scripts/               build, iconos, capturas, documentación de comandos
docs/                  documentación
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
- `conftest.make_session()` crea una `Session` real con un `Recorder` de eventos (`rec.wait(predicado)`).
- Las pruebas TLS usan `trustme` para generar una CA temporal.
- `tests/test_ui.py` levanta la ventana completa en modo `offscreen` con el servidor simulado en otro hilo.
- `tests/test_fuzz.py`: fuzzing con Hypothesis de todos los analizadores (`XIRC_FUZZ_EXAMPLES=20000` para más
  casos). Encontró, por ejemplo, que un CR suelto podía quedar dentro de un mensaje.
- `tests/test_fish.py`, `tests/test_script_plugins.py`: cifrado FiSH y plugins Lua/JavaScript.
- `scripts/loadtest.py --check`: prueba de carga con límites (ver [PERFORMANCE.md](PERFORMANCE.md)).

## Añadir un comando

En `core/commands.py`:

```python
@command("slap", "/slap nick", "Golpea a alguien con una trucha")
def c_slap(self, s: Session, key: str, args: str, raw: str) -> None:
    if not args:
        raise CommandError("Uso: /slap nick")
    s.say(self._target_name(s, key), f"golpea a {_clean(args)} con una trucha", action=True, origin=key)
```

- Lanza `CommandError` para errores de uso (se muestran en la ventana).
- Usa `_clean()` en todo texto del usuario (rechaza CR/LF/NUL).
- Pasa `origin=key` en `send()`/`say()` para que *labeled-response* lleve las respuestas a esa ventana.
- Añade una prueba en `tests/test_units.py` y regenera `docs/COMMANDS.md` con `python scripts/gen_command_docs.py`.

## Atender un comando o numérico del servidor

Añade `_on_<comando>` (en minúsculas) en `Session`, o una rama en `_on_numeric`. Actualiza `NetworkState`,
emite eventos y llama a `_mark_dirty(canal)` si cambia la lista de usuarios. Añade el caso al servidor simulado
si hace falta y una prueba de integración.

## Añadir un evento

1. Define un `@dataclass(frozen=True)` en `core/events.py` heredando de `Event`.
2. Emítelo desde la sesión con `self.emit(...)`.
3. En `MainWindow`, crea `_ev_<NombreDeClase>(self, e)`: se llama automáticamente.

## Añadir una preferencia

1. Campo con valor por defecto en `Preferences` (`config/settings.py`); la carga es tolerante a tipos.
2. Control en `ui/dialogs/preferences.py` (creación y `_save`).
3. Aplicación real en `MainWindow.apply_preferences` o donde se use. **No añadas opciones sin efecto.**
4. Documenta en `docs/CONFIGURATION.md` y prueba que persiste.

## Hilos

- Hilo Qt: toda la interfaz.
- Hilo `xirc-core`: bucle asyncio con todas las sesiones.
- De la UI al núcleo: `Manager.call(fn)` / `Manager.execute(...)` (usan `call_soon_threadsafe`).
- Del núcleo a la UI: eventos por `Bridge.event` (conexión en cola).
- Nunca llames a métodos de `Session` directamente desde la UI.

## Publicar una versión

Los responsables publican con `xirc-admin` (herramienta aparte, no va en el .zip): comprueba la versión,
hace el commit y la etiqueta, construye y firma la versión y la verifica como lo hará la app. Pasos a mano:

1. Actualiza la versión en `src/xirc/__init__.py`, `pyproject.toml`, `packaging/*` y `CHANGELOG.md`.
2. `sh scripts/build.sh` (las pruebas deben pasar).
3. Construye los paquetes en cada plataforma (ver [INSTALL.md](../INSTALL.md)).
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
