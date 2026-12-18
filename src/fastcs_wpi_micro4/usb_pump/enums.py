"""Choices for the newer pump's settings.

Member names are what the screen shows in the drop down, and are the texts
the pump itself uses in its replies (``Direction: Withdraw``, ``Smooth
Drive``), so a reply converts straight back to a member. Values are the
command sent to the pump.
"""

from enum import Enum

PumpDirection = Enum("PumpDirection", {"Infuse": "I", "Withdraw": "W"})

RateUnits = Enum("RateUnits", {"nL/Sec": "S", "nL/Min": "M"})

Mode = Enum("Mode", {"Non-Grouped": "N", "Grouped": "P", "Disabled": "D"})

MotorDrive = Enum("MotorDrive", {"Max Load Drive": "BT", "Smooth Drive": "BS"})

VolumeCounterMode = Enum(
    "VolumeCounterMode", {"Delivered Volume": "EN", "Remaining Volume": "EI"}
)

PumpState = Enum("PumpState", {"Run": "G", "Stop": "H", "Pause": "U"})

# Type 10 (a special syringe) is not used at Diamond
SyringeType = Enum(
    "SyringeType",
    {"Type A": "11", "Type B": "12", "Type C": "13"}
    | {f"Type {n}": str(n) for n in range(1, 10)},
)

# Replies whose text is not the member name
REPLY_ALIASES: dict[type[Enum], dict[str, Enum]] = {
    PumpState: {
        # ?G replies "Motor State: Stopped", "... Running" or "... Paused"
        "Stopped": PumpState["Stop"],
        "Running": PumpState["Run"],
        "Paused": PumpState["Pause"],
    },
}


def parse_setting(dtype: type[Enum], text: str) -> Enum:
    """Convert the value part of a reply (e.g. ``Withdraw``) to ``dtype``.

    Raises ValueError for a reply that matches no member, so the caller can
    report it.
    """
    try:
        return dtype[text]
    except KeyError:
        pass
    alias = REPLY_ALIASES.get(dtype, {}).get(text)
    if alias is None:
        raise ValueError(f"{text!r} is not a {dtype.__name__}")
    return alias
