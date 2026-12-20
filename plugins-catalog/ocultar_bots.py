"""Ejemplo de plugin para xIRC: oculta los mensajes de los bots que elijas.

Comandos:
    /bots add <nick>    oculta los mensajes de ese nick
    /bots del <nick>    vuelve a mostrarlos
    /bots               lista los nicks ocultos

La lista se guarda entre sesiones (configuración del plugin).
"""
__plugin_name__ = "Ocultar bots"
__plugin_version__ = "1.0"
__plugin_description__ = "Oculta los mensajes de los nicks indicados (/bots)"
__plugin_api__ = 1
__plugin_permissions__ = ["read", "commands"]


def setup(xirc):
    bots = set(xirc.config.get("bots", []))

    def save():
        xirc.config["bots"] = sorted(bots)
        xirc.save_config()

    def command(ctx, args):
        parts = args.split()
        if not parts:
            ctx.reply("Nicks ocultos: " + (", ".join(sorted(bots)) or "ninguno"))
        elif parts[0] == "add" and len(parts) > 1:
            bots.add(parts[1].lower())
            save()
            ctx.reply(f"Ocultando a {parts[1]}")
        elif parts[0] == "del" and len(parts) > 1:
            bots.discard(parts[1].lower())
            save()
            ctx.reply(f"Mostrando de nuevo a {parts[1]}")
        else:
            ctx.reply("Uso: /bots [add|del nick]")

    def on_message(msg):
        if msg.nick and msg.nick.lower() in bots and msg.kind in ("privmsg", "action", "notice"):
            return xirc.EAT

    xirc.hook_command("bots", command, help="/bots [add|del nick]")
    xirc.hook_message(on_message)
