import asyncio
from dataclasses import KW_ONLY, dataclass

from fastcs.attributes import AttributeIO, AttributeIORef, AttrR
from fastcs.util import ONCE

from fastcs_wpi_micro4.usb_pump.connection import (
    USBConnection,
    USBConnectionSettings,
    exchange_on_line,
)
from fastcs_wpi_micro4.usb_pump.replies import reply_number


@dataclass
class WpiMicro4ControllerQueryIORef(AttributeIORef):
    name: str  # e.g. "C" - sent as "?C"
    line_num: int
    _: KW_ONLY
    update_period: float | None = ONCE


# for read only numbers, e.g. the volume counter
class WpiMicro4ControllerQueryIO(AttributeIO[float, WpiMicro4ControllerQueryIORef]):
    def __init__(
        self,
        connection: USBConnection,
        lock: asyncio.Lock,
        settings: USBConnectionSettings,
    ):
        super().__init__()

        self._connection = connection
        self._settings = settings  # used to reopen the port after a timeout
        # Shared by all IOs: held for a whole "select line + query" exchange
        self._lock = lock

    async def update(self, attr: AttrR[float, WpiMicro4ControllerQueryIORef]) -> None:
        query = f"?{attr.io_ref.name}"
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
