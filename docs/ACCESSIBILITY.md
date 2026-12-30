# Accessibility

**English** · [Español](es/ACCESSIBILITY.md)

## Keyboard

Everything can be done without a mouse:

| Action | Key |
|---|---|
| Move between panels (networks → chat → input → users) | F6 |
| Go to window 1–9 | Alt+1 … Alt+9 |
| Previous / next window / next unread | Ctrl+PgUp / Ctrl+PgDown / Alt+A |
| Command palette (go to any channel, action or setting by typing) | Ctrl+P |
| Show or hide the network panel / the user list | F9 / F7 |
| Fold / unfold the selected network in the network panel (or click its arrow, or double-click it) | ← / → |
| Show the menu bar if it is hidden | Ctrl+Shift+M |
| Go to the input box | Ctrl+Shift+I |

Every shortcut can be changed in *Preferences → Shortcuts*.

## Screen readers

- Every control has an accessible name. The buttons of the header and of the input box are icons, but they have
  a name and a tooltip ("Show/hide the user list", "Insert emoji"…).
- In the window list, the unread counter is drawn as a badge, but the reader hears "#channel, 3 unread, with a
  mention". In the user list it hears the rank and whether the user is away ("ana, operator").
- With *Announce mentions and private messages to the screen reader* (on by default), xIRC sends a notice to the
  reader when a mention or a private message arrives.
- The conversation is selectable text that the reader can move through.
- The interface is available in English and Spanish, and the first start follows the system language.

xIRC uses Qt 6 accessibility (AT-SPI on Linux, UI Automation on Windows, NSAccessibility on macOS). It has not
yet been tried with NVDA, VoiceOver or Orca; if you use them, problem reports are very welcome.

## Vision

- Every included theme meets **WCAG 2.1 AA** contrast (4.5:1) for all text, including times, secondary texts
  and nick colors. Custom themes and chosen accent colors are corrected automatically up to that minimum. An
  automatic test checks it on every change.
- Keyboard focus is always visible (a border in the accent color on buttons, checkboxes, lists and tabs).
- **High contrast** theme (*View → Theme*, or *Tools → Themes*).
- *Interface scale* from 75 % to 300 %, and separate font sizes for the chat and the interface.
- Configurable chat font, including a monospace one.
- Nick and rank colors can be turned off or changed.
- The state of channels does not depend on color alone: new messages are shown in bold and with a counter.
