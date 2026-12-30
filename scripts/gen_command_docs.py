"""Generate docs/COMMANDS.md (English) and docs/es/COMMANDS.md (Spanish) from the command registry.

Run it after adding or changing a command, so that the reference never drifts from the code:

    python scripts/gen_command_docs.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xirc import i18n  # noqa: E402
from xirc.config.settings import Config  # noqa: E402
from xirc.core.commands import ALIASES_BUILTIN, COMMANDS  # noqa: E402

TEXT = {
    "en": {
        "title": "# xIRC command reference",
        "switch": "**English** · [Español](es/COMMANDS.md)",
        "generated": "Generated with `python scripts/gen_command_docs.py` from the code.",
        "intro": "Type commands in the input box. Text that does not start with `/` is sent as a message to the "
                 "current window. To send a message that starts with `/`, type `//text`.",
        "unknown": "Commands that xIRC does not know are sent to the server as they are (for example `/stats u`).",
        "header": "| Command | Usage | Description | Needs a connection |",
        "yes": "yes", "no": "no",
        "alt_title": "## Built-in alternative names", "alt_header": "| Alternative | Same as |",
        "user_title": "## Predefined user aliases",
        "user_intro": "Change them in *Preferences → Aliases* or with `/alias` and `/unalias`.",
        "user_header": "| Alias | Expansion |",
        "vars": ["### Variables in aliases", "", "| Variable | Meaning |", "|---|---|",
                 "| `$1` … `$9` | The n-th argument |", "| `$2-` | From argument 2 to the end |",
                 "| `$*` | All the arguments |", "| `$nick` | Your current nick |",
                 "| `$chan` | Current channel or private chat |", "",
                 "An alias can run several commands separated by a line break (in Preferences it is written as "
                 "`\\n`). Aliases can be nested up to 5 levels.", ""],
        "server": ["## Connecting with `/server`, as in mIRC", "",
                   "| Line | What it does |", "|---|---|",
                   "| `/server` | Reconnects the current network |",
                   "| `/server irc.example.org +6697` | Connects with TLS (the `+` before the port) to a saved network "
                   "with that server, or creates one with your nick |",
                   "| `/server irc.example.org 6667` | Connects without encryption (no `+`) |",
                   "| `/server bnc.example.com +6697 alice/ExampleNet@xirc:PASSWORD` | Enters the *ExampleNet* network of the "
                   "xBNC account *alice* as the device *xirc* — the line the xBNC panel gives you |",
                   "| `/server host +6697 password` | Any other server password (PASS) |", "",
                   "The password is kept in the system's secure store, never in the configuration file.", ""],
        "ignore": ["## Ignore types (`/ignore mask types`)", "",
                   "`all`, `msg`, `notice`, `ctcp`, `invite`, `joinpart`. The mask accepts `*` and `?` "
                   "(`nick!user@host`). If you give only the nick of someone xIRC has seen, it ignores their host "
                   "(`*!*@host`).", ""],
        "keys": ["## Keyboard shortcuts in the input box", "", "| Key | Action |", "|---|---|",
                 "| Tab | Complete a nick, channel or command (repeat to cycle) |",
                 "| ↑ / ↓ | History of what you typed |", "| Ctrl+B / Ctrl+I / Ctrl+U | Bold / italic / underline |",
                 "| Ctrl+K | IRC color code (add the number, e.g. `04`) |", "| Ctrl+O | Remove formatting |",
                 "| Alt+1 … Alt+9 | Go to window n |"],
    },
    "es": {
        "title": "# Referencia de comandos de xIRC",
        "switch": "[English](../COMMANDS.md) · **Español**",
        "generated": "Generado automáticamente con `python scripts/gen_command_docs.py` a partir del código.",
        "intro": "Escribe los comandos en el campo de escritura. Un texto que no empieza por `/` se envía como "
                 "mensaje a la ventana actual. Para enviar un mensaje que empiece por `/`, escribe `//texto`.",
        "unknown": "Los comandos que xIRC no conoce se envían tal cual al servidor (por ejemplo `/stats u`).",
        "header": "| Comando | Uso | Descripción | Requiere conexión |",
        "yes": "sí", "no": "no",
        "alt_title": "## Nombres alternativos integrados", "alt_header": "| Alternativo | Equivale a |",
        "user_title": "## Alias de usuario predefinidos",
        "user_intro": "Se pueden cambiar en *Preferencias → Alias* o con `/alias` y `/unalias`.",
        "user_header": "| Alias | Expansión |",
        "vars": ["### Variables en alias", "", "| Variable | Significado |", "|---|---|",
                 "| `$1` … `$9` | Argumento n-ésimo |", "| `$2-` | Del argumento 2 al final |",
                 "| `$*` | Todos los argumentos |", "| `$nick` | Tu nick actual |",
                 "| `$chan` | Canal/privado actual |", "",
                 "Un alias puede ejecutar varios comandos separándolos con un salto de línea (en Preferencias se "
                 "escribe como `\\n`). La anidación de alias está limitada a 5 niveles.", ""],
        "server": ["## Conectar con `/server`, como en mIRC", "",
                   "| Línea | Qué hace |", "|---|---|",
                   "| `/server` | Reconecta la red actual |",
                   "| `/server irc.example.org +6697` | Conecta con TLS (el `+` delante del puerto) a una red guardada "
                   "con ese servidor, o crea una con tu nick |",
                   "| `/server irc.example.org 6667` | Conecta sin cifrar (sin `+`) |",
                   "| `/server bnc.example.com +6697 alice/ExampleNet@xirc:CONTRASEÑA` | Entra en la red *ExampleNet* de la "
                   "cuenta de xBNC *alice* como el dispositivo *xirc* — la línea que te da el panel de xBNC |",
                   "| `/server servidor +6697 contraseña` | Cualquier otra contraseña de servidor (PASS) |", "",
                   "La contraseña se guarda en el almacén seguro del sistema, nunca en el archivo de configuración.",
                   ""],
        "ignore": ["## Tipos de ignorado (`/ignore máscara tipos`)", "",
                   "`all`, `msg`, `notice`, `ctcp`, `invite`, `joinpart`. La máscara admite `*` y `?` "
                   "(`nick!usuario@host`). Si indicas solo un nick conocido, xIRC ignora su host (`*!*@host`).", ""],
        "keys": ["## Atajos de teclado en el campo de escritura", "", "| Tecla | Acción |", "|---|---|",
                 "| Tab | Completar nick, canal o comando (repite para alternar) |",
                 "| ↑ / ↓ | Historial de lo escrito |", "| Ctrl+B / Ctrl+I / Ctrl+U | Negrita / cursiva / subrayado |",
                 "| Ctrl+K | Código de color IRC (añade el número, p. ej. `04`) |", "| Ctrl+O | Quitar formato |",
                 "| Alt+1 … Alt+9 | Ir a la ventana n |"],
    },
}


def build(lang: str) -> str:
    t = TEXT[lang]
    i18n.set_language(lang)
    _ = i18n._
    lines = [t["title"], "", t["switch"], "", t["generated"], "", t["intro"], "", t["unknown"], "", t["header"],
             "|---|---|---|---|"]
    for name in sorted(COMMANDS):
        c = COMMANDS[name]
        usage = _(c.usage).replace("|", "\\|")
        lines.append(f"| `/{name}` | `{usage}` | {_(c.help)} | {t['yes'] if c.needs_connection else t['no']} |")
    lines += ["", t["alt_title"], "", t["alt_header"], "|---|---|"]
    for k, v in sorted(ALIASES_BUILTIN.items()):
        lines.append(f"| `/{k}` | `/{v}` |")
    lines += ["", t["user_title"], "", t["user_intro"], "", t["user_header"], "|---|---|"]
    for k, v in sorted(Config().aliases.items()):
        lines.append(f"| `/{k}` | `{v}` |")
    lines += [""] + t["vars"] + t["server"] + t["ignore"] + t["keys"]
    i18n.set_language("es")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (ROOT / "docs" / "COMMANDS.md").write_text(build("en"), encoding="utf-8")
    (ROOT / "docs" / "es").mkdir(exist_ok=True)
    (ROOT / "docs" / "es" / "COMMANDS.md").write_text(build("es"), encoding="utf-8")
    print(f"docs/COMMANDS.md and docs/es/COMMANDS.md updated: {len(COMMANDS)} commands")
