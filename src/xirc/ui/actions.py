"""Registry of user actions with configurable keyboard shortcuts."""
from __future__ import annotations

from dataclasses import dataclass
from ..i18n import N_, _


@dataclass(frozen=True)
class ActionDef:
    id: str
    text: str           # Spanish source text, marked with N_(); translated when shown
    default: str

    @property
    def label(self) -> str:
        return _(self.text)


ACTIONS: list[ActionDef] = [
    ActionDef("home", N_("Inicio"), "Alt+Home"),
    ActionDef("network_list", N_("Lista de redes"), "Ctrl+S"),
    ActionDef("join_channel", N_("Entrar en un canal"), "Ctrl+J"),
    ActionDef("channel_list", N_("Lista de canales"), "Ctrl+Shift+L"),
    ActionDef("preferences", N_("Preferencias"), "Ctrl+,"),
    ActionDef("next_buffer", N_("Ventana siguiente"), "Ctrl+PgDown"),
    ActionDef("prev_buffer", N_("Ventana anterior"), "Ctrl+PgUp"),
    ActionDef("next_unread", N_("Siguiente ventana con actividad"), "Alt+A"),
    ActionDef("close_buffer", N_("Cerrar ventana"), "Ctrl+W"),
    ActionDef("search", N_("Buscar en la conversación"), "Ctrl+F"),
    ActionDef("clear", N_("Limpiar ventana"), "Ctrl+L"),
    ActionDef("toggle_userlist", N_("Mostrar/ocultar usuarios"), "F7"),
    ActionDef("toggle_networks", N_("Mostrar/ocultar redes"), "F9"),
    ActionDef("toggle_topic", N_("Mostrar/ocultar tema"), "Ctrl+Shift+T"),
    ActionDef("toggle_menubar", N_("Mostrar/ocultar menú"), "Ctrl+Shift+M"),
    ActionDef("fold_networks", N_("Plegar todas las redes"), ""),
    ActionDef("unfold_networks", N_("Desplegar todas las redes"), ""),
    ActionDef("focus_input", N_("Ir al campo de escritura"), "Ctrl+Shift+I"),
    ActionDef("dcc_window", N_("Transferencias DCC"), "Ctrl+Shift+D"),
    ActionDef("url_grabber", N_("Capturador de URL"), "Ctrl+Shift+U"),
    ActionDef("notify_list", N_("Usuarios vigilados"), "Ctrl+Shift+N"),
    ActionDef("plugins", N_("Plugins"), "Ctrl+Shift+X"),
    ActionDef("palette", N_("Paleta de comandos"), "Ctrl+P"),
    ActionDef("history_search", N_("Buscar en el historial"), "Ctrl+Shift+F"),
    ActionDef("mentions", N_("Menciones"), "Ctrl+Shift+H"),
    ActionDef("script_editor", N_("Editor de scripts"), "Alt+R"),
    ActionDef("channel_ops", N_("Opciones del canal"), "Ctrl+Shift+O"),
    ActionDef("detach", N_("Separar ventana"), "Ctrl+Shift+W"),
    ActionDef("themes", N_("Temas"), "Ctrl+Shift+Y"),
    ActionDef("lock", N_("Bloquear xIRC"), "Ctrl+Alt+L"),
    ActionDef("xbnc_accounts", N_("Mis xBNC"), "Ctrl+Shift+B"),
    ActionDef("quit", N_("Salir"), "Ctrl+Q"),
]

ACTIONS_BY_ID = {a.id: a for a in ACTIONS}


def shortcut_for(action_id: str, overrides: dict[str, str]) -> str:
    return overrides.get(action_id, ACTIONS_BY_ID[action_id].default)
