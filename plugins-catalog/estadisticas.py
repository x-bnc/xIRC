"""Ejemplo de plugin para xIRC: cuenta mensajes por nick en cada canal.

Comandos:
    /top [n]      muestra los n nicks más activos del canal actual (por defecto 5)
    /top reset    pone a cero las cuentas del canal actual
"""
__plugin_name__ = "Estadísticas"
__plugin_version__ = "1.0"
__plugin_description__ = "Cuenta los mensajes de cada nick por canal (/top)"
__plugin_api__ = 1
__plugin_permissions__ = ["read", "commands"]

counts = {}  # (network_id, canal) -> {nick: mensajes}


def setup(xirc):
    def on_message(msg):
        if msg.kind in ("privmsg", "action") and msg.buffer.startswith(("#", "&")) and msg.nick:
            per = counts.setdefault((msg.network_id, msg.buffer.lower()), {})
            per[msg.nick] = per.get(msg.nick, 0) + 1

    def top(ctx, args):
        if not ctx.buffer.startswith(("#", "&")):
            ctx.reply("Usa /top dentro de un canal")
            return
        key = (ctx.network_id, ctx.buffer.lower())
        if args.strip() == "reset":
            counts.pop(key, None)
            ctx.reply("Estadísticas reiniciadas")
            return
        n = int(args) if args.strip().isdigit() else 5
        ranking = sorted(counts.get(key, {}).items(), key=lambda kv: -kv[1])[:n]
        if not ranking:
            ctx.reply("Todavía no hay mensajes contados en este canal")
        for i, (nick, c) in enumerate(ranking, 1):
            ctx.reply(f"{i}. {nick}: {c} mensajes")

    xirc.hook_message(on_message)
    xirc.hook_command("top", top, help="/top [n|reset]")
