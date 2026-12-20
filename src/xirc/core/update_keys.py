"""Public keys that sign xIRC releases (Ed25519, base64 of the 32 raw bytes).

The project maintainers generate the key pair with ``python scripts/release_sign.py keygen``,
keep the private key secret (for example as the GitHub Actions secret XIRC_UPDATE_SIGNING_KEY)
and put the public key here. While this list is empty, updates are verified with SHA-256 only and
the update window says so. Users can add a key in Preferences → Security ("update_public_key").
"""
TRUSTED_KEYS: list[str] = ["vLM9Ra0ZLeAuVNqm7g/q/Q2xPjRmz87BTEXvdHc5xqk="]
