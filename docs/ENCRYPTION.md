# Encryption in xIRC

**English** · [Español](es/ENCRYPTION.md)

xIRC encrypts at three different levels. It is worth knowing what each one protects.

| What | Protects from | How |
|---|---|---|
| Connection (TLS) | Anyone spying on the network between your computer and the server | Always verified; see [SECURITY.md](../SECURITY.md) |
| Messages (FiSH) | The IRC servers, the bouncer and anyone reading the traffic | A key shared per channel or private chat |
| History on disk | Anyone with access to the files on your computer | AES-256-GCM with your lock password |

## End-to-end encrypted messages (FiSH)

FiSH is the most widespread message encryption system on IRC. xIRC uses the same message format and key exchange
(DH1080) as the FiSH of other IRC clients, and xBNC's `*crypt` module.

### With a shared key (channels and private chats)

Everyone who is going to read must have the same key:

```
/setkey #channel cbc:a long and hard key
/setkey ana cbc:another key
```

- `cbc:` (recommended) or `ecb:` (old, only if someone uses an old client). Without a prefix CBC is used.
- The key must be 4 to 56 bytes long. It is kept in the system's password store, never in the settings. If
  your system has no store, xIRC warns you that the key only lasts until you close it.
- `/key` shows whether the current window is encrypted and the key's **fingerprint** (to check that everyone
  has the same one without saying it). `/key` in the server window lists the encrypted conversations.
- `/delkey #channel` turns encryption off.

### Key exchange in private (DH1080)

```
/keyx ana
```

xIRC and ana's client agree on a key without sending it. When it finishes, the key's fingerprint appears:
**compare it with ana through another channel** (phone, in person). The DH1080 exchange is not authenticated:
a malicious administrator could sit in the middle, and the fingerprint is the way to detect it.

If someone else starts the exchange with you, xIRC accepts it (you can turn this off in *Preferences →
Advanced*: `fish_auto_keyx`) and shows you the fingerprint too.

### How it looks

- Encrypted messages have a padlock 🔒 in front, and so does the channel name (🔒 #channel).
- A message that could not be decrypted is shown as it is, with the warning "could not decrypt".
- The channel topic is decrypted if it is encrypted (xIRC does not encrypt the topics you set).
- **If a conversation is marked as encrypted but its key is no longer available**, xIRC refuses to send the
  message instead of sending it unencrypted.
- Long messages are split before being encrypted so that they fit in an IRC line.

### What FiSH does not protect

- Who talks to whom, when, the nicks and the channel names.
- There is no forward secrecy: whoever gets the key can read the old messages they have stored.
- Blowfish is an old cipher. It is what every IRC client understands; today there is no better standard that
  works between different clients, and xIRC does not invent its own.
- On your own computer, decrypted messages are stored in the history. To protect them, encrypt the history
  (below).

Compatibility with other clients was checked against the specification (`+OK *` / `+OK` format, FiSH's
alphabet, DH1080 with the standard 1080-bit prime, verified as a safe prime) and with automatic round-trip
tests; it has not yet been tried in a real conversation with another client.

## Encrypted history on disk

*Preferences → Security → Encrypt the history stored on disk*. It needs the lock with a password.

- The text and the nick of every message are encrypted with AES-256-GCM. The key is derived from your lock
  password with scrypt and is never stored. Each message is bound to its conversation.
- Network and channel names and dates are not encrypted (they are used to sort the history).
- Turning it on encrypts everything stored, removes the search index (it held the words in clear) and compacts
  the database so no traces remain. xIRC offers to delete the old text logs, and stops writing them while
  encryption is on.
- Search still works: it decrypts and compares (ignoring case and accents). It is slower than with the index:
  a few hundred thousand messages per search at most.
- When you change the lock password, the history is encrypted again with the new one.
- **If you forget the password, the history cannot be recovered.**
- While xIRC is open, the key is in memory. Locking by hand (Ctrl+Alt+L) hides the window but does not remove
  the key from memory.
