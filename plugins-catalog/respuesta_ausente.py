"""Ejemplo de plugin para xIRC: respuesta automática a privados mientras estás ausente.

Comandos:
    /ausente <mensaje>   activa la respuesta automática (y te marca /away)
    /ausente off         la desactiva (y /back)

Responde una sola vez a cada nick mientras dure la ausencia.
"""
__plugin_name__ = "Respuesta de ausencia"
__plugin_version__ = "1.0"
__plugin_description__ = "Responde automáticamente a los privados cuando estás ausente (/ausente)"
__plugin_api__ = 1
__plugin_permissions__ = ["read", "send", "commands"]

state = {"message": "", "answered": set()}


def setup(xirc):
    def toggle(ctx, args):
        text = args.strip()
        if not text:
            ctx.reply("Uso: /ausente <mensaje> | /ausente off")
            return
        if text.lower() == "off":
            state["message"] = ""
            state["answered"].clear()
            xirc.command(ctx.network_id, "/back")
            ctx.reply("Respuesta automática desactivada")
        else:
            state["message"] = text
            state["answered"].clear()
            xirc.command(ctx.network_id, f"/away {text}")
            ctx.reply(f"Respuesta automática activada: {text}")

    def on_message(msg):
        if not state["message"] or msg.self_msg or msg.kind != "privmsg":
            return
        if msg.buffer.startswith(("#", "&", "=")) or not msg.buffer:
            return
        key = (msg.network_id, msg.nick.lower())
        if key in state["answered"]:
            return
        state["answered"].add(key)
        xirc.say(msg.network_id, msg.nick, f"[respuesta automática] {state['message']}")

    xirc.hook_command("ausente", toggle, help="/ausente <mensaje> | off")
    xirc.hook_message(on_message)
