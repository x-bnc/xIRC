"""Filesystem locations used by xIRC (config, data, logs)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir, user_log_dir

APP = "xirc"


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
