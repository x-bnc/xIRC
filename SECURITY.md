# Security policy

**English** · [Español](SECURITY.es.md)

## Supported versions

| Version | Supported |
|---|---|
| 1.0.x | ✔ |

## Reporting a vulnerability

Do not open a public issue. Send a private report to the project maintainers (through the private security
advisory system of the platform that hosts the repository) with:

- xIRC version and operating system;
- description and impact;
- steps or IRC lines that reproduce the problem.

Receipt will be confirmed within 7 days, and a fix and an advisory will be published when available.

## Security measures in xIRC

**Network**
- TLS 1.2 or later, with mandatory verification of the certificate chain and the server name. There is no
  option to turn it off. Servers with their own certificates are accepted by adding their CA in the network
  settings or by **pinning their fingerprint** (TOFU): if the certificate is not trusted, xIRC shows its SHA-256
  fingerprint, and only if the user explicitly trusts it is exactly that certificate accepted for that server
  and port. If it changes, the connection is refused. Fingerprints can be reviewed and forgotten.
- STS (IRCv3 Strict Transport Security): policies are stored and force TLS on the next connections to that
  server. STARTTLS is not implemented (deprecated and open to downgrade attacks).
- A visible warning when a connection is not encrypted.
- Known networks are offered with TLS only where their certificates validate; where a network has no TLS, the
  entry says so instead of weakening verification.

**Credentials**
- Passwords (SASL, NickServ, services bots, Login on Connect, PASS, xBNC) are kept in the system's secure store
  through `keyring`. They are never written to `config.json` or to exported files.
- If there is no secure store, passwords are kept in memory only, for the session.
- `PASS`, `AUTHENTICATE`, `OPER` and `NickServ IDENTIFY/REGISTER/…` lines are hidden before they reach any log,
  and there is an extra filter in the logging system. The text pasted from the xBNC panel is cleared from the
  form after use, and the xBNC preview always shows `YOUR_PASSWORD` instead of the password.
- What you send to NickServ, Q, AuthServ, X and other services with a password (`IDENTIFY`, `AUTH`, `LOGIN`,
  `SET PASSWORD`…) is shown, stored in the history and written to the text logs as `IDENTIFY ••••••`.
- An `irc://` link to a server you have not saved asks before connecting: that server would see your IP address
  and nick.
- After a refused login (464, 465, bans, or any `ERROR` from xBNC before registration) xIRC stops reconnecting,
  so a wrong password is not retried until the account or the address gets blocked.
- Services bots are addressed by their full address (`Q@CServe.quakenet.org`, `x@channels.undernet.org`…) so
  that the password cannot go to someone using the bot's nick.

**Received data**
- Every line is validated; malformed ones are discarded. A maximum length per line (512 + 8191 bytes of tags)
  and a limit for a buffer without an end of line.
- All text is escaped before it is shown; links are only created for `http`, `https`, `ftp`, `irc` and `ircs`.
  The text widget runs no code and loads no remote resources.
- CTCP replies are limited (at most 4 every 10 s) so that xIRC cannot be used for flooding.

**Sent data**
- No parameter can contain CR, LF or NUL: IRC command injection is prevented.
- Only the last parameter can contain spaces; the others are validated.
- Configurable send control (token bucket).

**DCC**
- No offer is accepted without confirmation, unless the user turns on automatic acceptance.
- Received file names are sanitized (no paths, `..`, control characters or reserved Windows names) and never
  overwrite existing files; a partial file is only resumed if the user accepts.
- At most 20 pending offers, and time limits on every connection.
- An offer cannot point at this computer (unless the IRC server runs on it) or at link-local or reserved
  addresses, and a download never grows past the size it announced.

**Plugins**
- They are only loaded from the user's plugin folder or from a path the user gives.
- They run with the user's permissions: the interface warns about this before installing one.
- Their errors are caught; they cannot replace built-in commands.

**Proxies**
- SOCKS5 resolves names in the proxy (no DNS leaks). The proxy password goes to the secure store.
- TLS verification with the IRC server is kept through the tunnel.

**Files**
- `config.json`, the STS cache and the logs are created with `0600` permissions and their folders with `0700`
  (on POSIX systems). The configuration is written atomically; a corrupt file is moved aside, not lost.
- Log file names are sanitized (no `..`, separators or reserved Windows names).

**Application**
- Optional lock with a password (scrypt, n=2^14, random salt). It protects the interface from other people
  using your session. Optionally it also encrypts the history on disk (AES-256-GCM, key derived with scrypt
  n=2^15); details and limits in [docs/ENCRYPTION.md](docs/ENCRYPTION.md).
- End-to-end encrypted messages with FiSH (Blowfish CBC/ECB, DH1080), compatible with other clients; keys in
  the system's store; a conversation marked as encrypted whose key is missing is never sent in clear. Protocol
  limits in [docs/ENCRYPTION.md](docs/ENCRYPTION.md).
- Commands with keys or passwords (`/setkey`, `/pass`, `/oper`, `/msg NickServ IDENTIFY`…) are not stored in
  the history of what you typed.
- Updates: only from the releases published on GitHub over HTTPS; the downloaded package is checked against
  `SHA256SUMS` and, if a signing key is configured (`core/update_keys.py` or Preferences), the Ed25519 signature
  of `SHA256SUMS` must be valid. Nothing is installed without confirmation. Archives are unpacked only if no
  file leaves its folder; the portable edition's `xirc-data` folder is never replaced; the `.deb` is installed
  through the system's own password prompt (`pkexec`).
- Plugin updates: the same checks as an installation (HTTPS, sha256, declared permissions); only versions that
  ask for no new permission are installed by themselves.
- Releases: every package is built by GitHub Actions from the tagged commit, after the tests and the security
  checks (`pip-audit`, `bandit`, `gitleaks`) have passed, and each one is installed and started
  (`xirc --self-test`) before the release is published. While the repository is public, GitHub signs the build
  provenance of every file: check it with `gh attestation verify FILE --repo x-bnc/xIRC`. The Windows installer
  and the macOS app are not signed with Authenticode or Apple notarization yet.
- Error report: it contains the version, the system and the trace; it includes no messages, settings or
  passwords. It is shown before being copied or sent, and it is never sent by itself.
- Link previews: by default they load only on click (loading a URL reveals your IP to the site). Configurable
  maximum download size, only `http`/`https`, and images are decoded with limits. Only public addresses are
  opened, also after a redirect: never this computer, the local network or other private addresses.
- Plugins: they declare the API version and their permissions (`read`, `send`, `commands`, `server`,
  `timers`); a call without permission fails. Python plugins are not sandboxed (they have your user's
  permissions). Lua plugins have no access to files, processes or Python's internals and are stopped after 3 s
  of CPU; JavaScript plugins have no access to files or the network, but an infinite loop in them blocks xIRC.
- Plugin catalog: HTTPS, limited size, mandatory sha256, and declared permissions identical to the catalog's;
  installation always asks for confirmation, showing the permissions.
- Scripts: step and nesting limits, `$calc` without code evaluation, no file access.
