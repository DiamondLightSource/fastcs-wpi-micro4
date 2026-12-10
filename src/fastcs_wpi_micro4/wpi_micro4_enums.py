"""Choices for the Micro4 settings that take a single command character.

Member names are what the screen shows in the drop down; values are the
character sent to the controller.
"""

from enum import Enum


class Mode(Enum):
    NotGrouped = "N"
    Grouped = "P"
    Disabled = "D"

    @classmethod
    def _missing_(cls, value):
        # ?M reports grouped as "G" although the command is "P", and the
        # pump answers "P;" with "PO"
        if value in {"G", "O"}:
            return cls.Grouped
        return None


# Syringe types are the letters A to P
SyringeType = Enum("SyringeType", {c: c for c in "ABCDEFGHIJKLMNOP"})


class PumpDirection(Enum):
    Infuse = "I"
    Withdraw = "W"


class RateUnits(Enum):
    PerSecond = "S"
    PerMinute = "M"


class PumpState(Enum):
    Run = "G"
    Halt = "H"

    @classmethod
    def _missing_(cls, value):
        # ?G reports "R" while running and "S" when stopped
        return {"R": cls.Run, "S": cls.Halt}.get(value)


class _OnOffSetting(Enum):
    """A setting whose query (e.g. ``?1``) answers true/false.

    The first member is the "true" state, the second the "false" state.
    """

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            answer = value.strip().lower()
            members = list(cls)
            if answer in {"true", "t"}:
                return members[0]
            if answer in {"false", "f"}:
                return members[1]
        return None


class Beeper(_OnOffSetting):
    # Checked on the pump: "2;" makes ?1 report T (enabled), "1;" makes it F
    On = "2"
    Off = "1"


class HoldToggle(Enum):
    Hold = "3"
    Toggle = "4"

    @classmethod
    def _missing_(cls, value):
        # ?3 reports "H" for hold and "T" for toggle (not true/false)
        return {"H": cls.Hold, "T": cls.Toggle}.get(value)


class Microstepping(_OnOffSetting):
    On = "6"
    Off = "7"


def parse_setting(dtype: type, raw: str):
    """Convert a reply from the controller to ``dtype``.

    Replies that differ from the command character (e.g. ``G`` for grouped
    mode, ``true`` for beeper on) are handled by each enum's ``_missing_``.
    """
    return dtype(raw)
