"""Reply parsing for both pumps, checked against replies recorded from them."""

import subprocess
import sys

import pytest

from fastcs_wpi_micro4.serial_pump import enums as serial_enums
from fastcs_wpi_micro4.usb_pump import enums as usb_enums
from fastcs_wpi_micro4.usb_pump.replies import (
    reply_number,
    reply_syringe,
    reply_text,
    reply_value,
)

# Recorded from the USB pump (usb_pump/expected_replies.py)
USB_V = "?V>Target Volume = 200.6nL \n\rOK\n\r"
USB_R = "?R>Rate = 0.7 \n\rOK\n\r"
USB_C = "?C>Volume Counter = 12.1nL \n\rOK\n\r"
USB_D = "?D>Direction: Withdraw\n\r>OK\n\r"
USB_G = "?G>Motor State: Stopped\n\r>OK\n\r"
USB_U = "?U>Rate Units: nL/Min\n\r>OK\n\r"
USB_M = "?M>Mode: Non-Grouped\n\r>OK\n\r"
USB_B = "?B>Smooth Drive\n\r>OK\n\r"
USB_E = "?E>Delivered Volume\n\r>OK\n\r"
USB_S = "?S>Type A, 10.0uL, 60.0\n\r>OK\n\r"


def test_usb_reply_text():
    assert reply_text(USB_V) == "Target Volume = 200.6nL"
    assert reply_text(USB_D) == "Direction: Withdraw"
    assert reply_text(USB_B) == "Smooth Drive"


@pytest.mark.parametrize(
    "response, expected", [(USB_V, 200.6), (USB_R, 0.7), (USB_C, 12.1)]
)
def test_usb_numbers(response: str, expected: float):
    assert reply_number(response) == expected


@pytest.mark.parametrize(
    "response, dtype, expected",
    [
        (USB_D, usb_enums.PumpDirection, "Withdraw"),
        (USB_G, usb_enums.PumpState, "Stop"),
        ("?G>Motor State: Running\n\r>OK\n\r", usb_enums.PumpState, "Run"),
        ("?G>Motor State: Paused\n\r>OK\n\r", usb_enums.PumpState, "Pause"),
        (USB_U, usb_enums.RateUnits, "nL/Min"),
        (USB_M, usb_enums.Mode, "Non-Grouped"),
        (USB_B, usb_enums.MotorDrive, "Smooth Drive"),
        (USB_E, usb_enums.VolumeCounterMode, "Delivered Volume"),
    ],
)
def test_usb_settings(response: str, dtype: type, expected: str):
    assert usb_enums.parse_setting(dtype, reply_value(response)).name == expected


def test_usb_syringe():
    name, volume, length = reply_syringe(USB_S)
    assert usb_enums.parse_setting(usb_enums.SyringeType, name).value == "11"
    assert (volume, length) == ("10.0uL", "60.0")


# Recorded from the real USB pump (2026-12-16): no echo of the query. The
# ">" sent after each "OK" may or may not reach the start of the next reply.
REAL_REPLIES = [
    "Target Volume = 2000.0nL \n\rOK\n\r",
    "Rate = 100000.0 \n\rOK\n\r",
    "Volume Counter = -99999.9nL \n\rOK\n\r",
    "Direction: Withdraw\n\r>OK\n\r",
    "Motor State: Stopped\n\r>OK\n\r",
    "Rate Units: nL/Min\n\r>OK\n\r",
    "Mode: Non-Grouped\n\r>OK\n\r",
    "Smooth Drive\n\r>OK\n\r",
    "Delivered Volume\n\r>OK\n\r",
    "Type 8, 100.0uL, 60.0\n\r>OK\n\r",
]
REAL_TEXTS = [
    "Target Volume = 2000.0nL",
    "Rate = 100000.0",
    "Volume Counter = -99999.9nL",
    "Direction: Withdraw",
    "Motor State: Stopped",
    "Rate Units: nL/Min",
    "Mode: Non-Grouped",
    "Smooth Drive",
    "Delivered Volume",
    "Type 8, 100.0uL, 60.0",
]


@pytest.mark.parametrize("prefix", ["", ">"], ids=["no-prompt", "stale-prompt"])
@pytest.mark.parametrize(
    "response, expected", list(zip(REAL_REPLIES, REAL_TEXTS, strict=True))
)
def test_usb_real_pump_reply_text(prefix: str, response: str, expected: str):
    assert reply_text(prefix + response) == expected


@pytest.mark.parametrize("prefix", ["", ">"], ids=["no-prompt", "stale-prompt"])
@pytest.mark.parametrize(
    "response, expected",
    [
        (REAL_REPLIES[0], 2000.0),
        (REAL_REPLIES[1], 100000.0),
        (REAL_REPLIES[2], -99999.9),
    ],
)
def test_usb_real_pump_numbers(prefix: str, response: str, expected: float):
    assert reply_number(prefix + response) == expected


@pytest.mark.parametrize("prefix", ["", ">"], ids=["no-prompt", "stale-prompt"])
@pytest.mark.parametrize(
    "response, dtype, expected",
    [
        (REAL_REPLIES[3], usb_enums.PumpDirection, "Withdraw"),
        (REAL_REPLIES[4], usb_enums.PumpState, "Stop"),
        (REAL_REPLIES[5], usb_enums.RateUnits, "nL/Min"),
        (REAL_REPLIES[6], usb_enums.Mode, "Non-Grouped"),
        (REAL_REPLIES[7], usb_enums.MotorDrive, "Smooth Drive"),
        (REAL_REPLIES[8], usb_enums.VolumeCounterMode, "Delivered Volume"),
    ],
)
def test_usb_real_pump_settings(prefix: str, response: str, dtype: type, expected: str):
    value = reply_value(prefix + response)
    assert usb_enums.parse_setting(dtype, value).name == expected


@pytest.mark.parametrize("prefix", ["", ">"], ids=["no-prompt", "stale-prompt"])
def test_usb_real_pump_syringe(prefix: str):
    name, volume, length = reply_syringe(prefix + REAL_REPLIES[9])
    assert usb_enums.parse_setting(usb_enums.SyringeType, name).value == "8"
    assert (volume, length) == ("100.0uL", "60.0")


def test_usb_unknown_reply_is_an_error():
    with pytest.raises(ValueError):
        usb_enums.parse_setting(usb_enums.PumpDirection, "Sideways")


# Recorded from the serial pump: replies to ?M, ?G, ?S, ?D, ?U, and to "1;"
@pytest.mark.parametrize(
    "raw, dtype, expected",
    [
        ("G", serial_enums.Mode, serial_enums.Mode.Grouped),
        ("N", serial_enums.Mode, serial_enums.Mode.NotGrouped),
        ("S", serial_enums.PumpState, serial_enums.PumpState.Halt),
        ("R", serial_enums.PumpState, serial_enums.PumpState.Run),
        ("G", serial_enums.SyringeType, serial_enums.SyringeType.G),
        ("I", serial_enums.PumpDirection, serial_enums.PumpDirection.Infuse),
        ("M", serial_enums.RateUnits, serial_enums.RateUnits.PerMinute),
        ("T", serial_enums.Beeper, serial_enums.Beeper.On),
        ("F", serial_enums.Beeper, serial_enums.Beeper.Off),
    ],
)
def test_serial_settings(raw: str, dtype: type, expected: object):
    assert serial_enums.parse_setting(dtype, raw) is expected


@pytest.mark.parametrize("command", ["serial-ioc", "usb-ioc"])
def test_cli_has_both_iocs(command: str):
    cmd = [sys.executable, "-m", "fastcs_wpi_micro4", command, "--help"]
    assert "PV_PREFIX" in subprocess.check_output(cmd).decode().upper()
