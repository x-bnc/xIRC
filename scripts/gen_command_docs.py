"""Generate docs/COMMANDS.md from the command registry (keeps docs in sync with code)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xirc.config.settings import Config  # noqa: E402
from xirc.core.commands import ALIASES_BUILTIN, COMMANDS  # noqa: E402

lines = ["# Referencia de comandos de xIRC", "",
         "Generado automáticamente con `python scripts/gen_command_docs.py` a partir del código.", "",
         "Escribe los comandos en el campo de escritura. Un texto que no empieza por `/` se envía como mensaje "
         "a la ventana actual. Para enviar un mensaje que empiece por `/`, escribe `//texto`.", "",
         "Los comandos que xIRC no conoce se envían tal cual al servidor (por ejemplo `/stats u`).", "",
         "| Comando | Uso | Descripción | Requiere conexión |", "|---|---|---|---|"]
for name in sorted(COMMANDS):
    c = COMMANDS[name]
    usage = c.usage.replace("|", "\\|")
    lines.append(f"| `/{name}` | `{usage}` | {c.help} | {'sí' if c.needs_connection else 'no'} |")
lines += ["", "## Nombres alternativos integrados", "", "| Alternativo | Equivale a |", "|---|---|"]
for k, v in sorted(ALIASES_BUILTIN.items()):
    lines.append(f"| `/{k}` | `/{v}` |")
lines += ["", "## Alias de usuario predefinidos", "",
          "Se pueden cambiar en *Preferencias → Alias* o con `/alias` y `/unalias`.", "",
          "| Alias | Expansión |", "|---|---|"]
for k, v in sorted(Config().aliases.items()):
    lines.append(f"| `/{k}` | `{v}` |")
lines += ["", "### Variables en alias", "",
          "| Variable | Significado |", "|---|---|",
          "| `$1` … `$9` | Argumento n-ésimo |", "| `$2-` | Del argumento 2 al final |",
          "| `$*` | Todos los argumentos |", "| `$nick` | Tu nick actual |", "| `$chan` | Canal/privado actual |", "",
          "Un alias puede ejecutar varios comandos separándolos con un salto de línea "
          "(en Preferencias se escribe como `\\n`). La anidación de alias está limitada a 5 niveles.", "",
          "## Tipos de ignorado (`/ignore máscara tipos`)", "",
          "`all`, `msg`, `notice`, `ctcp`, `invite`, `joinpart`. La máscara admite `*` y `?` "
          "(`nick!usuario@host`). Si indicas solo un nick conocido, xIRC ignora su host (`*!*@host`).", "",
          "## Atajos de teclado en el campo de escritura", "",
          "| Tecla | Acción |", "|---|---|", "| Tab | Completar nick, canal o comando (repite para alternar) |",
          "| ↑ / ↓ | Historial de lo escrito |", "| Ctrl+B / Ctrl+I / Ctrl+U | Negrita / cursiva / subrayado |",
          "| Ctrl+K | Código de color IRC (añade el número, p. ej. `04`) |", "| Ctrl+O | Quitar formato |",
          "| Alt+1 … Alt+9 | Ir a la ventana n |"]
(ROOT / "docs" / "COMMANDS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("docs/COMMANDS.md actualizado:", len(COMMANDS), "comandos")
