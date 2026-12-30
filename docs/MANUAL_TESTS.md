# Manual tests before a release

**English** · [Español](es/MANUAL_TESTS.md)

GitHub Actions tests every change on Linux, Windows and macOS, builds each package on its own system, installs it
and starts it with `xirc --self-test` (see [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md)). A few things can only be
checked by a person on a real computer: the system's own windows (SmartScreen, Gatekeeper, the keychain), a
desktop under Wayland, a screen reader, your own bouncer and the server of the website. These are the checklists
for them.

Mark each item as it passes. If one fails, open an issue with *Help → Report a problem…* in xIRC and say which
item it was.

## Windows 10 and 11

Installer (`xIRC-1.0.0-setup.exe`):

- [ ] Until the release is signed, SmartScreen shows "Windows protected your PC"; *More info → Run anyway*
      opens the installer. Once the certificate is in the GitHub secrets ([INSTALL.md](../INSTALL.md#signing-for-windows-and-macos)),
      the publisher shows instead and there is no warning.
- [ ] The installer speaks your Windows language (English, Spanish, French, German, Portuguese or Italian).
- [ ] The *desktop shortcut* and *Open irc:// links with xIRC* options work: the icon is on the desktop, and an
      `irc://irc.example.org/#xirc` link in the browser opens xIRC on that channel.
- [ ] xIRC starts in the language of Windows, Qt's own buttons (Yes, No, Cancel) included.
- [ ] The tray icon fills its space next to the clock; *Preferences → Notifications → Tray icon* changes it to
      white or black and the change is immediate.
- [ ] A mention with the window in the background shows a Windows notification.
- [ ] A saved password appears in *Credential Manager → Windows Credentials* and never in the files of
      `%APPDATA%\xirc`.
- [ ] At 150 % and 200 % display scaling the text is sharp and nothing is cut off; *Preferences → Appearance →
      Interface scale* changes the size after restarting.
- [ ] *Settings → Apps → xIRC → Uninstall* asks whether to delete your settings, history, logs and passwords,
      and does what you answer.

Portable edition (`xIRC-1.0.0-windows-portable.zip`):

- [ ] Unzip it on a USB stick and open `xIRC\xirc.exe`: it starts without installing anything.
- [ ] After adding a network, an `xirc-data` folder appears next to `xirc.exe`, and `%APPDATA%\xirc` does not
      exist.
- [ ] Deleting `portable.txt` makes the next start use the user profile instead.

## macOS (Apple Silicon)

- [ ] The `.dmg` opens and xIRC can be dragged to *Applications*.
- [ ] Until the release is notarized, the first start needs *System Settings → Privacy & Security → Open
      Anyway*; once notarized, it opens with a double click and no warning.
- [ ] Saving a password asks for the keychain once; it appears in *Keychain Access* under "xirc".
- [ ] The menu bar icon follows the light or dark menu bar when the tray icon is set to black or white.
- [ ] Changing *System Settings → Appearance* between light and dark does not leave unreadable text.
- [ ] The shortcuts use `⌘`: `⌘,` opens Preferences and `⌘Q` quits.
- [ ] Notifications appear in the notification center after allowing them the first time.

## Linux under Wayland (GNOME and KDE Plasma)

Start xIRC from a Wayland session (`echo $XDG_SESSION_TYPE` says `wayland`).

- [ ] The window opens, resizes and remembers its size; detached windows can be moved.
- [ ] On KDE the tray icon appears; on GNOME it appears with the *AppIndicator* extension, and without it xIRC
      still works (closing the window then quits instead of hiding it).
- [ ] Copying a line from the xBNC panel in the browser and pasting it in *My xBNC → Paste lines…* works.
- [ ] With fractional scaling (125 %, 150 %) text and icons are sharp.
- [ ] Notifications appear (they use the tray, so on GNOME they also need the *AppIndicator* extension).
- [ ] The menu entry and the desktop icon made by `install.sh` show the xIRC icon.

## Screen readers

NVDA on Windows, VoiceOver on macOS and Orca on Linux.

- [ ] Every button of the toolbar and of the input box is read with its name, not as "button".
- [ ] F6 moves between the network list, the conversation, the input box and the user list, and each one is
      announced.
- [ ] With *Announce mentions and private messages to screen readers* (Preferences → Security, on by default), a
      mention in another window is read aloud.
- [ ] The command palette (Ctrl+P) reads each result while moving with ↑/↓.
- [ ] In Preferences the search box filters the options and the reader says what is left; Tab reaches every
      option of the page in order.
- [ ] In the High contrast theme the focus is always visible.

## Your xBNC

With your own xBNC, several servers or users and several networks. Use your real accounts, but do not paste
their addresses or passwords into an issue.

- [ ] *My xBNC → Paste lines…* with the lines of every network of every account adds one entry per network, each
      with the right server, user, network and device.
- [ ] The password is asked once per account and every network of that account connects.
- [ ] *My xBNC → Status…*, with a read-only token from the panel, shows the version, the uptime and each network
      with its state, nick and channels.
- [ ] After a night disconnected, the history that xBNC kept appears once, with the real time of each message
      and no duplicates; the window stays responsive while it arrives.
- [ ] Reading a channel on one device marks it as read on another device connected to the same account.
- [ ] With xBNC's CTCP module turned off (when it is on, xBNC answers VERSION itself), `/ctcp <your nick> VERSION`
      from another client answers `xIRC 1.0.0 · <your system> via xBNC <version> - https://xbnc.org`.
- [ ] Restarting xBNC: xIRC reconnects by itself and joins the same channels.
- [ ] A wrong password: xIRC shows xBNC's explanation in the server window and stops retrying.

## The website on the server

After `xirc-admin site` (or a published release) with the server set up as in [WEBSITE.md](WEBSITE.md):

- [ ] `https://irc.xbnc.org/` and `/es/`, `/fr/`, `/de/`, `/pt/`, `/it/` load, each in its language, with the
      screenshots in that language; `/wiki/` and `/es/wiki/` load and their search finds "SASL".
- [ ] The language menu goes to the same page in each language; a browser in another language that the page has
      shows the suggestion bar in that language, never a redirect.
- [ ] `curl -sI https://irc.xbnc.org/` shows `Strict-Transport-Security`, the `Content-Security-Policy` and
      `X-Content-Type-Options: nosniff`; `http://` redirects to `https://`.
- [ ] A missing page (`/nothing/`) shows the 404 page with the site's design.
- [ ] The download buttons point to the files of the published release and they download.
- [ ] Sharing the address in a chat app shows the image of that language.
- [ ] The dark/light switch is remembered between pages, and the page works with JavaScript turned off.
