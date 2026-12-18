import asyncio
from dataclasses import KW_ONLY, dataclass
from enum import Enum
from typing import Any

from fastcs.attributes import AttributeIO, AttributeIORef, AttrR, AttrW
from fastcs.connections import (
    IPConnection,
)
from fastcs.connections.ip_connection import IPConnectionSettings
from fastcs.util import ONCE

from fastcs_wpi_micro4.serial_pump.connection import (
    query_on_line,
    reconnect,
    send_query,
    write_in_background,
)
from fastcs_wpi_micro4.serial_pump.enums import parse_setting

NumberT = Any  # float or an enum, depending on the attribute


@dataclass
class WpiMicro4ControllerCommandSettingIORef(AttributeIORef):
    name: str
    line_num: int
    _: KW_ONLY
    update_period: float | None = ONCE


# for the settings which only requires command only
class WpiMicro4ControllerCommandSettingIO(
    AttributeIO[NumberT, WpiMicro4ControllerCommandSettingIORef]
):
    def __init__(
        self,
        connection: IPConnection,
        lock: asyncio.Lock,
        settings: IPConnectionSettings,
    ):
        super().__init__()

        self._connection = connection
        self._settings = settings  # used to reconnect after an error
        # Shared by all IOs: held for a whole "select line + command" exchange
        self._lock = lock

    async def send(
        self,
        attr: AttrW[NumberT, WpiMicro4ControllerCommandSettingIORef],
        value: NumberT,
    ) -> None:
        # Return at once so the setpoint PV updates without flicker,
        # see write_in_background
        write_in_background(self._send(attr, value), f"{attr.io_ref} = {value!r}")

    async def _send(
        self,
        attr: AttrW[NumberT, WpiMicro4ControllerCommandSettingIORef],
        value: NumberT,
    ) -> None:
        line_command = f"L{attr.io_ref.line_num};"
        char = value.value if isinstance(value, Enum) else attr.dtype(value)
        command = f"{char};"
        async with self._lock:
            try:
                await send_query(self._connection, f"{line_command}\n")
                r = await send_query(self._connection, f"{command}\n")
            except Exception as e:
                print(f"error: new line query - {e}")
                await self._reconnect()
                return
        v = r.strip(";\n ")
        if len(v) > 1:
            print(r, " val only:", v[1])
            try:
                assert isinstance(attr, AttrR)
                await attr.update(parse_setting(attr.dtype, v[1]))
            except ValueError:
                print(f"unexpected reply to {command} : {r!r}")

    async def _reconnect(self) -> None:
        await reconnect(self._connection, self._settings)

    async def update(
        self, attr: AttrR[NumberT, WpiMicro4ControllerCommandSettingIORef]
    ) -> None:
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

        try:
            parsed = parse_setting(attr.dtype, value)
        except ValueError:
            line = attr.io_ref.line_num
            print(f"unexpected reply to {query} on line {line}: {response!r}")
            return
        await attr.update(parsed)
