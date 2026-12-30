"""Filesystem locations used by xIRC (config, data, logs)."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir, user_log_dir

APP = "xirc"


PORTABLE_MARKER = "portable.txt"


def portable_root() -> Path | None:
    """The portable edition (a folder you unzip anywhere, a USB stick): when a portable.txt sits next to the
    executable, settings, history and logs live in its "xirc-data" folder instead of the user's profile."""
    if not getattr(sys, "frozen", False):
        return None
    folder = Path(sys.executable).resolve().parent
    return folder / "xirc-data" if (folder / PORTABLE_MARKER).exists() else None


@dataclass(frozen=True)
class Paths:
    config: Path
    data: Path
    logs: Path        # chat logs
    app_log: Path     # diagnostic log file

    @classmethod
    def default(cls) -> "Paths":
        override = os.environ.get("XIRC_HOME")
        if override:
            return cls.portable(Path(override))
        here = portable_root()
        if here is not None:
            return cls.portable(here)
        return cls(
            config=Path(user_config_dir(APP, appauthor=False)),
            data=Path(user_data_dir(APP, appauthor=False)),
            logs=Path(user_data_dir(APP, appauthor=False)) / "logs",
            app_log=Path(user_log_dir(APP, appauthor=False)) / "xirc.log",
        )

    @classmethod
    def portable(cls, root: Path) -> "Paths":
        root = Path(root)
        return cls(config=root / "config", data=root / "data", logs=root / "data" / "logs",
                   app_log=root / "data" / "xirc.log")

    def ensure(self) -> None:
        for d in (self.config, self.data, self.logs, self.app_log.parent):
            d.mkdir(parents=True, exist_ok=True)
            if os.name == "posix":
                try:
                    os.chmod(d, 0o700)
                except OSError:
                    pass
