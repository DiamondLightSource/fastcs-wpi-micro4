import asyncio
from dataclasses import KW_ONLY, dataclass
from typing import Any

from fastcs.attributes import AttributeIO, AttributeIORef, AttrR
from fastcs.connections import (
    IPConnection,
    IPConnectionSettings,
)
from fastcs.util import ONCE

from fastcs_wpi_micro4.serial_pump.connection import query_on_line

NumberT = Any  # float or an enum, depending on the attribute


@dataclass
class WpiMicro4ControllerQueryIORef(AttributeIORef):
    name: str
    line_num: int
    _: KW_ONLY
    update_period: float | None = ONCE


class WpiMicro4ControllerQueryIO(AttributeIO[NumberT, WpiMicro4ControllerQueryIORef]):
    def __init__(
        self,
        connection: IPConnection,
        lock: asyncio.Lock,
        settings: IPConnectionSettings,
    ):
        super().__init__()

        self._connection = connection
        self._settings = settings  # used to reconnect after a timeout
        # Shared by all IOs: held for a whole "select line + query" exchange
        self._lock = lock

    async def update(self, attr: AttrR[NumberT, WpiMicro4ControllerQueryIORef]) -> None:
        query = f"?{attr.io_ref.name}"
        try:
            async with self._lock:
                response = await query_on_line(
                    self._connection, self._settings, attr.io_ref.line_num, query
                )
        except TimeoutError as e:
            print(f"error: {e}")
            return
        value = response.strip(query + "; \n")

        await attr.update(attr.dtype(value))
