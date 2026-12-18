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
from fastcs_wpi_micro4.usb_pump.replies import reply_value


@dataclass
class WpiMicro4ControllerCommandSettingIORef(AttributeIORef):
    query: str  # e.g. "D" - sent as "?D"
    line_num: int
    _: KW_ONLY
    update_period: float | None = ONCE


# for the settings chosen from a drop down; the enum value is the command
class WpiMicro4ControllerCommandSettingIO(
    AttributeIO[Enum, WpiMicro4ControllerCommandSettingIORef]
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
        self, attr: AttrW[Enum, WpiMicro4ControllerCommandSettingIORef], value: Enum
    ) -> None:
        # Return at once so the setpoint PV updates without flicker,
        # see write_in_background
        write_in_background(self._send(attr, value), f"{attr.io_ref} = {value!r}")

    async def _send(
        self, attr: AttrW[Enum, WpiMicro4ControllerCommandSettingIORef], value: Enum
    ) -> None:
        async with self._lock:
            await exchange_on_line(
                self._connection, self._settings, attr.io_ref.line_num, value.value
            )
        assert isinstance(attr, AttrR)
        await self.update(attr)

    async def update(self, attr: AttrR[Enum, WpiMicro4ControllerCommandSettingIORef]):
        query = f"?{attr.io_ref.query}"
        line = attr.io_ref.line_num
        try:
            async with self._lock:
                response = await exchange_on_line(
                    self._connection, self._settings, line, query
                )
        except TimeoutError as e:
            print(f"error: {e}")
            return
        try:
            value = parse_setting(attr.dtype, reply_value(response))
        except ValueError:
            print(f"unexpected reply to {query} on line {line}: {response!r}")
            return
        await attr.update(value)
