# Traducir xIRC

[English](../TRANSLATING.md) · **Español**

La interfaz está escrita en español y traducida al inglés, francés, alemán, portugués de Brasil e italiano.
Cualquier idioma más es bienvenido. La documentación
está en inglés (idioma principal) y en español.

## Cómo funciona

- Los textos visibles del código están dentro de `_("...")` (`xirc.i18n`). Los textos con valores usan
  marcadores con nombre: `_("{nick} ha entrado en {channel}").format(nick=…, channel=…)`.
- Los textos que se definen al importar (ayuda de los comandos, nombres de las acciones, tablas de etiquetas) se
  marcan con `N_("...")` y se traducen con `_()` donde se muestran.
- Cada idioma es un archivo JSON en `src/xirc/locales/<código>.json` con pares `"texto en español": "traducción"`.
- Un texto sin traducir (valor vacío o que falta) se muestra en inglés (en español solo en el propio catálogo
  inglés), así que una traducción parcial nunca mezcla español.
- Los textos propios de Qt (los botones Sí, No y Cancelar de los diálogos del sistema) siguen el idioma de la
  interfaz con las traducciones de Qt (`qtbase_<código>`; el portugués usa `pt_BR`).
- En el primer arranque xIRC usa el idioma del sistema si tiene catálogo para él, y el inglés si no. Se cambia en
  *Preferencias → Apariencia → Idioma de la interfaz* y se aplica al reiniciar.
- Los textos que ven otras personas (el mensaje de ausencia y los motivos de expulsión) empiezan en el idioma de
  la interfaz en el primer arranque; después son tu propia configuración.

## Añadir un idioma

```sh
python scripts/i18n_extract.py                 # actualiza locales/template.json con todos los textos
cp src/xirc/locales/template.json src/xirc/locales/fr.json
# traduce los valores de fr.json
python -m pytest tests/test_misc.py -k i18n       # comprueba que el JSON es válido
```

Conserva exactamente los marcadores `{nombre}`, `%s`, los saltos de línea, `&` (tecla rápida del menú) y los
nombres de comandos (`/join`); la prueba comprueba los marcadores, los saltos de línea y las teclas rápidas de
todos los catálogos. Añade el nombre del idioma a `LANGUAGES` en `src/xirc/i18n.py`, a la lista de
`tests/test_misc.py::test_i18n` y sus mensajes a las secciones `[Languages]` y `[CustomMessages]` de
`packaging/windows/xirc.iss`.

## Para programadores

- Escribe los textos nuevos en español dentro de `_()`, con `.format()` para los valores (nunca una f-string
  dentro de `_()`).
- A nivel de módulo o de clase usa `N_()` y traduce donde se muestre el texto.
- `scripts/i18n_fstrings.py ARCHIVO…` convierte literales y f-strings antiguos en textos traducibles; revisa el
  resultado, porque no distingue un texto de la interfaz de datos como palabras del protocolo.
- Ejecuta `scripts/i18n_extract.py` y completa todos los catálogos (`en`, `fr`, `de`, `pt`, `it`) en el mismo
  cambio. La prueba falla si un texto no está traducido, si un catálogo no está al día o si una traducción cambia
  los marcadores, los saltos de línea o las teclas rápidas.

## Documentación

Cada documento tiene un archivo en inglés y otro en español (`README.md` / `README.es.md`, `docs/X.md` /
`docs/es/X.md`). Para otro idioma, crea `docs/<código>/` y archivos `*.<código>.md`, y añade un enlace en el
selector de idioma del principio de cada documento.

## Weblate

El formato JSON clave-valor es compatible con Weblate («JSON file», plantilla `template.json`). El proyecto aún
no tiene una instancia de Weblate configurada.
