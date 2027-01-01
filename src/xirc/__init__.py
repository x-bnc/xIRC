"""xIRC — a modern, cross-platform IRC client."""

# The one place the version is written: scripts/set_version.py puts the release tag (vX.Y.Z) here.
__version__ = "1.1.0"
VERSION_LABEL = "v" + __version__   # how the version is shown: "xIRC v1.1.0"
APP_NAME = "xIRC"
APP_ID = "xirc"
# Author and copyright holder. The credits are one line, "© 2026 Luis P. (y2k)" (COPYRIGHT). pyproject.toml,
# the packages and the web site take them from here (tests check they match). Free software: GPL-3.0-or-later.
AUTHOR = "Luis P. (y2k)"
AUTHOR_NICK = "y2k"
LICENSE_NAME = "GPL-3.0-or-later"
COPYRIGHT_YEAR = "2026"
COPYRIGHT = f"© {COPYRIGHT_YEAR} {AUTHOR}"
# xIRC's web site: the one place it is written (pyproject.toml's Homepage must match; a test checks it)
WEBSITE = "https://irc.xbnc.org"
XBNC_WEBSITE = "https://xbnc.org"     # the bouncer's site (xBNC menu)
