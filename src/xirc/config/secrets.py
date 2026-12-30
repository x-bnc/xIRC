"""Secure storage of passwords using the operating system keyring.

Backends: Secret Service / KWallet (Linux), Windows Credential Manager,
macOS Keychain. If no secure backend is available, secrets are kept in memory
for the current session only and are *never* written to disk in clear text.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)

SERVICE = "xirc"
KINDS = ("server_password", "auth_password", "proxy_password", "upload_token", "fish_key", "panel_token")


class SecretStore:
    def __init__(self, use_keyring: bool = True):
        self._memory: dict[str, str] = {}
        self._keyring = None
        if use_keyring:
            try:
                import keyring
                from keyring.backends import fail
                backend = keyring.get_keyring()
                if isinstance(backend, fail.Keyring) or "fail" in type(backend).__module__:
                    log.warning("No hay almacén de contraseñas del sistema disponible; "
                                "las contraseñas solo se recordarán durante esta sesión")
                else:
                    self._keyring = keyring
            except Exception as exc:  # pragma: no cover - depends on platform
                log.warning("Keyring no disponible: %s", exc)

    @property
    def persistent(self) -> bool:
        return self._keyring is not None

    @staticmethod
    def _key(network_id: str, kind: str) -> str:
        if kind not in KINDS:
            raise ValueError(kind)
        return f"{network_id}:{kind}"

    def get(self, network_id: str, kind: str) -> str | None:
        key = self._key(network_id, kind)
        if key in self._memory:
            return self._memory[key]
        if self._keyring:
            try:
                return self._keyring.get_password(SERVICE, key)
            except Exception as exc:
                log.error("No se pudo leer del almacén de contraseñas: %s", type(exc).__name__)
        return None

    def set(self, network_id: str, kind: str, value: str) -> bool:
        """Store a secret. Returns True if it was persisted securely."""
        key = self._key(network_id, kind)
        self._memory[key] = value
        if self._keyring:
            try:
                self._keyring.set_password(SERVICE, key, value)
                return True
            except Exception as exc:
                log.error("No se pudo guardar en el almacén de contraseñas: %s", type(exc).__name__)
        return False

    def delete(self, network_id: str, kind: str) -> None:
        key = self._key(network_id, kind)
        self._memory.pop(key, None)
        if self._keyring:
            try:
                self._keyring.delete_password(SERVICE, key)
            except Exception:
                pass

    def delete_network(self, network_id: str) -> None:
        for kind in KINDS:
            self.delete(network_id, kind)
