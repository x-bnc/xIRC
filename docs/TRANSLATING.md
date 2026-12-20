# Traducir xIRC

La interfaz está escrita en español y traducida al inglés. Cualquier idioma más es bienvenido.

## Cómo funciona

- Los textos visibles del código están dentro de `_("...")` (`xirc.i18n`).
- Cada idioma es un archivo JSON en `src/xirc/locales/<código>.json` con pares `"texto en español": "traducción"`.
- Un texto sin traducir (valor vacío o que falta) se muestra en español.
- El idioma se elige en *Preferencias → Apariencia → Idioma* (vacío = el del sistema) y se aplica al reiniciar.

## Añadir un idioma

```sh
python scripts/i18n_extract.py                 # actualiza locales/template.json con todos los textos
cp src/xirc/locales/template.json src/xirc/locales/fr.json
# traduce los valores de fr.json
python -m pytest tests/test_misc.py -k i18n       # comprueba que el JSON es válido
```

Conserva los marcadores `{nombre}`, `%s`, `&` (tecla rápida del menú) y los nombres de comandos (`/join`).

## Para programadores

- Escribe los textos nuevos en español dentro de `_()`; `scripts/i18n_wrap.py` ayuda a envolver textos antiguos.
- Ejecuta `scripts/i18n_extract.py` y completa `en.json` en el mismo cambio. La prueba de cobertura avisa de
  textos sin traducir al inglés.

## Weblate

El formato JSON clave-valor es compatible con Weblate («JSON file», plantilla `template.json`). El proyecto aún
no tiene una instancia de Weblate configurada.
