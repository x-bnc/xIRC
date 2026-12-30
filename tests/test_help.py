"""/help lists every command, grouped by what it is for, in aligned columns."""
from __future__ import annotations

from xirc.core.commands import ALIASES_BUILTIN, COMMANDS, HELP_GROUPS, help_table


def test_every_command_is_in_exactly_one_group():
    listed = [n for _title, names in HELP_GROUPS for n in names]
    assert sorted(listed) == sorted(COMMANDS), set(COMMANDS) ^ set(listed)


def test_columns_line_up():
    groups = list(HELP_GROUPS) + [("Atajos", tuple(f"{a}→{t}" for a, t in ALIASES_BUILTIN.items()))]
    lines = help_table(groups)
    starts = {line.index("/") for line in lines}
    assert len(starts) == 1                              # every command column starts at the same place
    assert all(len(line) <= 78 for line in lines)
    plain = [line for line in lines if "→" not in line]
    cols = {i for line in plain for i, ch in enumerate(line) if ch == "/"}
    assert len(cols) <= 4                                 # four aligned columns at most, in every group
