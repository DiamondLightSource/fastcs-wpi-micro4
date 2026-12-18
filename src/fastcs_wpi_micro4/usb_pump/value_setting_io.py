import asyncio
from dataclasses import KW_ONLY, dataclass

from fastcs.attributes import AttributeIO, AttributeIORef, AttrR, AttrW
from fastcs.util import ONCE

from fastcs_wpi_micro4.usb_pump.connection import (
    USBConnection,
    USBConnectionSettings,
    exchange_on_line,
    write_in_background,
)
from fastcs_wpi_micro4.usb_pump.replies import reply_number


@dataclass
class WpiMicro4ControllerValueSettingIORef(AttributeIORef):
    command: str  # e.g. "V" - sent as "V12.5"
    query: str  # e.g. "V" - sent as "?V"
    line_num: int
    _: KW_ONLY
    update_period: float | None = ONCE


# for the settings that take a number: volume and delivery rate
class WpiMicro4ControllerValueSettingIO(
    AttributeIO[float, WpiMicro4ControllerValueSettingIORef]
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
        self, attr: AttrW[float, WpiMicro4ControllerValueSettingIORef], value: float
    ) -> None:
        # Return at once so the setpoint PV updates without flicker,
        # see write_in_background
        write_in_background(self._send(attr, value), f"{attr.io_ref} = {value!r}")

    async def _send(
        self, attr: AttrW[float, WpiMicro4ControllerValueSettingIORef], value: float
    ) -> None:
        command = f"{attr.io_ref.command}{attr.dtype(value)}"
        async with self._lock:
            await exchange_on_line(
                self._connection, self._settings, attr.io_ref.line_num, command
            )
        # The pump may adjust the value (e.g. limit the rate), so read it back
        assert isinstance(attr, AttrR)
        await self.update(attr)

    async def update(self, attr: AttrR[float, WpiMicro4ControllerValueSettingIORef]):
        query = f"?{attr.io_ref.query}"
        line = attr.io_ref.line_num
        try:
            async with self._lock:
                response = await exchange_on_line(
                    self._connection, self._settings, line, query
                )
            value = reply_number(response)
        except (TimeoutError, ValueError) as e:
            print(f"error: {query} on line {line} - {e}")
            return
        await attr.update(attr.dtype(value))
