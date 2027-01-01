"""The user's settings. The store keeps the ones they changed, and the rest have defaults."""

import os
from dataclasses import dataclass

from media_memory.errors import MediaMemoryError


@dataclass(frozen=True)
class Setting:
    name: str
    choices: tuple[str, ...]  # The default is first.
    about: str
    old_variable: str  # The environment variable that used to set it.

    @property
    def default(self) -> str:
        return self.choices[0]

    def check(self, value: str) -> str:
        if value not in self.choices:
            raise MediaMemoryError(
                f"'{value}' is not a choice for {self.name}. Use {' or '.join(self.choices)}."
            )
        return value


DATES = Setting(
    "dates",
    ("short", "precise"),
    "Show relative dates as '1 year ago' or '1 year, 2 months, 5 days ago'",
    "MEDIA_MEMORY_DATES",
)
FINISH_DATE = Setting(
    "finish-date",
    ("keep", "today"),
    "Keep a title's date when you mark it done or dropped, or change it to today",
    "MEDIA_MEMORY_FINISH_DATE",
)
HISTORY = Setting(
    "history",
    ("on", "off"),
    "Log changes for 'mm history'",
    "MEDIA_MEMORY_HISTORY",
)

SETTINGS = (DATES, FINISH_DATE, HISTORY)


def find(name: str) -> Setting:
    for setting in SETTINGS:
        if setting.name == name:
            return setting
    names = ", ".join(setting.name for setting in SETTINGS)
    raise MediaMemoryError(f"There is no setting '{name}'. The settings are {names}.")


def old_variable_warnings() -> list[str]:
    """What to tell a user who still has environment variables from before ``mm config``."""
    warnings = []
    for setting in SETTINGS:
        if value := os.environ.get(setting.old_variable):
            command = f"mm config {setting.name}"
            if value in setting.choices:
                command += f" {value}"
            warnings.append(
                f"{setting.old_variable} no longer does anything."
                f" Use '{command}' instead, and remove the variable."
            )
    return warnings
