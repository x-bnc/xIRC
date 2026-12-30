# Performance

**English** · [Español](es/PERFORMANCE.md)

Figures measured with `scripts/benchmark.py` in the build environment of version 1.0.0 (Linux, 2 virtual
cores, no GPU, Python 3.13, PySide6 6.12, Qt in `offscreen` mode). Take them as an order of magnitude: on a
normal desktop computer they are usually better.

| Test | Result |
|---|---|
| Parsing IRC lines with IRCv3 tags | ≈ 230,000 lines/s |
| Splitting the network stream into lines | ≈ 1,900,000 lines/s |
| Storing in the SQLite history (with the full-text index) | ≈ 18,000 messages/s |
| Full-text search in 50,000 messages | ≈ 42 ms per search |
| HTML formatting + adding to the chat window, compact style (the default) | ≈ 10,000 lines/s |
| HTML formatting + adding to the chat window, classic style | ≈ 9,400 lines/s |
| HTML formatting + adding to the chat window, modern style | ≈ 9,900 lines/s |
| HTML formatting + adding to the chat window, modern style with profile pictures | ≈ 2,300 lines/s |
| Peak memory of the test process (Qt + 50,000 messages + 68,000 lines) | ≈ 218 MB |

A very busy channel gets a few dozen messages per second at most, and a bouncer's history playback usually
brings a few hundred lines per channel; both cases stay well below these figures.

Profile pictures (optional, off by default) are slower because each one is an image inside Qt's text document,
and each one costs something when it is inserted and when the oldest lines are discarded. It is still far above
what arrives in practice, but it shows when a whole window is redrawn; that is why changing the style or the
theme only redraws the visible window, and the others when they are opened.

## Load test

`scripts/loadtest.py` runs the real xIRC (connection manager + window) against simulated local IRC servers.
Results of three runs: many networks; six networks behind a bouncer, as in a normal xBNC setup; and the same
with a burst ten times longer, like a bouncer replaying hours of history on every network when you connect.

| Measure | 50 networks × 10 channels, 5,000 users, 3,000 messages | 6 networks × 30 channels, 3,000 users, 3,000 messages | 6 × 30, 30,000 messages | `--check` limit |
|---|---|---|---|---|
| Connecting every network and joining every channel | 1.4 s (501 channels) | 0.5 s (181 channels) | 0.5 s | 90 s |
| Opening the biggest channel with its user list | 0.18 s | 0.10 s | 0.10 s | 3 s |
| Messages processed, stored and shown | ≈ 1,350 messages/s | ≈ 1,800 messages/s | ≈ 1,600 messages/s | 150 messages/s |
| Longest pause of the interface during the burst | 163 ms | 80 ms | 88 ms | 1,500 ms |
| Process memory at the end | 189 MB | 170 MB | 254 MB | 1,500 MB |

GitHub Actions runs it with `--check` on every change, together with the fuzzing (20,000 cases per parser).

## Long histories

The chat window keeps in memory only the last `max_scrollback` lines (5,000 by default). When you scroll to the
top, xIRC loads the previous 200 messages from the local history, keeping your reading position, and can go on
to the first message stored. When you go back down, the window returns to its normal size. So a channel with
hundreds of thousands of messages can be read from start to end without the window holding them all at once.

## How it stays smooth

- The network runs in its own thread (asyncio); the interface never waits for the network.
- Events reach the interface through a queue that it handles in slices of at most 30 ms, letting the window
  paint and read the keyboard between slices; a long burst never freezes it, and the order is kept.
- Each window has its own document with a maximum number of lines (`max_scrollback`, 5,000 by default); the
  oldest are dropped from the screen but stay in the history and in search.
- User-list updates are grouped, and the channel list arrives in batches.
- Link previews are downloaded in the background with a size limit.

## Known limits

- The chat window uses Qt's text widget (`QTextDocument`) with paged loading, not a widget that only draws what
  is visible. While you read old pages the window grows; raising `max_scrollback` to hundreds of thousands of
  lines will make resizing the window slower.
- Memory grows with the number of open windows and with `max_scrollback`.

## Repeating the measurements

```sh
QT_QPA_PLATFORM=offscreen python scripts/benchmark.py
QT_QPA_PLATFORM=offscreen python scripts/loadtest.py [--networks 50] [--channels 10] [--users 5000] [--messages 3000] [--check]
```
