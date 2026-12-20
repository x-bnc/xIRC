"""Registry of user actions with configurable keyboard shortcuts."""
from __future__ import annotations

from dataclasses import dataclass
from ..i18n import _


@dataclass(frozen=True)
class ActionDef:
    id: str
    label: str
    default: str


ACTIONS: list[ActionDef] = [
    ActionDef("network_list", _("Lista de redes"), "Ctrl+S"),
    ActionDef("channel_list", _("Lista de canales"), "Ctrl+Shift+L"),
    ActionDef("preferences", _("Preferencias"), "Ctrl+,"),
    ActionDef("next_buffer", _("Ventana siguiente"), "Ctrl+PgDown"),
    ActionDef("prev_buffer", _("Ventana anterior"), "Ctrl+PgUp"),
    ActionDef("next_unread", _("Siguiente ventana con actividad"), "Alt+A"),
    ActionDef("close_buffer", _("Cerrar ventana"), "Ctrl+W"),
    ActionDef("search", _("Buscar en la conversación"), "Ctrl+F"),
    ActionDef("clear", _("Limpiar ventana"), "Ctrl+L"),
    ActionDef("toggle_userlist", _("Mostrar/ocultar usuarios"), "F7"),
    ActionDef("toggle_networks", _("Mostrar/ocultar redes"), "F9"),
    ActionDef("toggle_topic", _("Mostrar/ocultar tema"), "Ctrl+Shift+T"),
    ActionDef("toggle_menubar", _("Mostrar/ocultar menú"), "Ctrl+Shift+M"),
    ActionDef("focus_input", _("Ir al campo de escritura"), "Ctrl+Shift+I"),
    ActionDef("dcc_window", _("Transferencias DCC"), "Ctrl+Shift+D"),
    ActionDef("url_grabber", _("Capturador de URL"), "Ctrl+Shift+U"),
    ActionDef("notify_list", _("Usuarios vigilados"), "Ctrl+Shift+N"),
    ActionDef("plugins", _("Plugins"), "Ctrl+Shift+X"),
    ActionDef("palette", _("Paleta de comandos"), "Ctrl+P"),
    ActionDef("history_search", _("Buscar en el historial"), "Ctrl+Shift+F"),
    ActionDef("script_editor", _("Editor de scripts"), "Alt+R"),
    ActionDef("channel_ops", _("Opciones del canal"), "Ctrl+Shift+O"),
    ActionDef("detach", _("Separar ventana"), "Ctrl+Shift+W"),
    ActionDef("themes", _("Temas"), "Ctrl+Shift+Y"),
    ActionDef("lock", _("Bloquear xIRC"), "Ctrl+Alt+L"),
    ActionDef("quit", _("Salir"), "Ctrl+Q"),
]

ACTIONS_BY_ID = {a.id: a for a in ACTIONS}


def shortcut_for(action_id: str, overrides: dict[str, str]) -> str:
    return overrides.get(action_id, ACTIONS_BY_ID[action_id].default)
