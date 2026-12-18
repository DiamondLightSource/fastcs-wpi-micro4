import asyncio
from dataclasses import KW_ONLY, dataclass
from enum import Enum

from fastcs.attributes import AttributeIO, AttributeIORef, AttrR, AttrW
from fastcs.util import ONCE

from fastcs_wpi_micro4.usb_pump.connection import (
    USBConnection,
    USBConnectionSettings,
    exchange_on_line,
    write_in_background,
)
from fastcs_wpi_micro4.usb_pump.enums import parse_setting
from fastcs_wpi_micro4.usb_pump.replies import reply_syringe


@dataclass
class WpiMicro4ControllerTypeSettingIORef(AttributeIORef):
    line_num: int
    volume_attr: AttrR[str]  # syringe volume, from the ?S reply
    length_attr: AttrR[str]  # syringe length, from the ?S reply
    _: KW_ONLY
    update_period: float | None = ONCE


# Syringe type: set with "T<code>", read with "?S", which also reports the
# syringe's volume and length, e.g. "Type A, 10.0uL, 60.0"
class WpiMicro4ControllerTypeSettingIO(
    AttributeIO[Enum, WpiMicro4ControllerTypeSettingIORef]
):
    def __init__(
        self,
        connection: USBConnection,
        lock: asyncio.Lock,
        settings: USBConnectionSettings,
    ):
        super().__init__()

        self._connection = connection
        self._settings = settings  # used to reopen the port after a timeout
        # Shared by all IOs: held for a whole "select line + command" exchange
        self._lock = lock

    async def send(
        self, attr: AttrW[Enum, WpiMicro4ControllerTypeSettingIORef], value: Enum
    ) -> None:
        # Return at once so the setpoint PV updates without flicker,
        # see write_in_background
        write_in_background(self._send(attr, value), f"{attr.io_ref} = {value!r}")

    async def _send(
        self, attr: AttrW[Enum, WpiMicro4ControllerTypeSettingIORef], value: Enum
    ) -> None:
        command = f"T{value.value}"
        async with self._lock:
            await exchange_on_line(
                self._connection, self._settings, attr.io_ref.line_num, command
            )
        assert isinstance(attr, AttrR)
        await self.update(attr)

    async def update(self, attr: AttrR[Enum, WpiMicro4ControllerTypeSettingIORef]):
        line = attr.io_ref.line_num
        try:
            async with self._lock:
                response = await exchange_on_line(
                    self._connection, self._settings, line, "?S"
                )
        except TimeoutError as e:
            print(f"error: {e}")
            return
        try:
            name, volume, length = reply_syringe(response)
            syringe_type = parse_setting(attr.dtype, name)
        except ValueError:
            print(f"unexpected reply to ?S on line {line}: {response!r}")
            return
        await attr.io_ref.volume_attr.update(volume)
        await attr.io_ref.length_attr.update(length)
        await attr.update(syringe_type)
