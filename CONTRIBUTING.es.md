# Cómo contribuir

[English](CONTRIBUTING.md) · **Español**

¡Gracias por ayudar a mejorar xIRC!

**Autor:** y2k · © 2026 Luis P. (y2k) · GPL-3.0-or-later. Cada contribución la revisa el autor antes de
entrar; se publica con la licencia del proyecto y conservas el mérito de ella en el historial del repositorio.

## Preparar el entorno

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e .
QT_QPA_PLATFORM=offscreen python -m pytest
```

## Normas

1. **Nada simulado**: no se aceptan botones, opciones o comandos sin funcionalidad real.
2. **Pruebas obligatorias**: toda corrección o función nueva incluye pruebas. El protocolo se prueba contra
   `tests/fake_server.py`; amplíalo si necesitas una respuesta nueva del servidor. Cubre también los casos
   de error, no solo el escenario ideal.
3. **Separación de capas**: `protocol/` no hace E/S; `core/` no importa Qt; `ui/` solo usa eventos y el
   `Manager`. Consulta [ARCHITECTURE.md](ARCHITECTURE.es.md).
4. **Seguridad**: nunca registres contraseñas; valida todo dato que vaya al servidor; escapa todo lo que se
   muestre. No añadas opciones que desactiven la verificación TLS.
5. **Errores visibles**: no captures excepciones sin informar al usuario o al registro.
6. **Documentación al día**: el inglés es el idioma principal y el español el segundo; cambia las dos
   versiones (`X.md` y `X.es.md`, `docs/X.md` y `docs/es/X.md`). Si cambias comandos, ejecuta
   `python scripts/gen_command_docs.py`; si cambias opciones, actualiza `docs/CONFIGURATION.md`; anota los
   cambios en `CHANGELOG.md` y `CHANGELOG.es.md`. `python scripts/check_links.py` comprueba los enlaces.
7. **Traducciones**: los textos de la interfaz se escriben en español dentro de `_()`; ejecuta
   `python scripts/i18n_extract.py` y completa `src/xirc/locales/en.json` (ver
   [docs/es/TRANSLATING.md](docs/es/TRANSLATING.md)).
8. **Estilo**: PEP 8, líneas de hasta 120 caracteres, anotaciones de tipos, nombres en inglés en el código.

## Flujo

1. Crea una rama desde `main`.
2. Haz commits pequeños con mensajes descriptivos.
3. Asegúrate de que `python -m pytest` pasa en Linux (y, si puedes, en Windows/macOS).
4. Abre una *pull request* explicando el qué y el porqué.

## Versionado

Versionado semántico: `MAYOR.MENOR.PARCHE`. La versión está en `src/xirc/__init__.py`, `pyproject.toml` y los
archivos de `packaging/`; cámbiala en todos a la vez.
