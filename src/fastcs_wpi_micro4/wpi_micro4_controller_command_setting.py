import asyncio
from dataclasses import KW_ONLY, dataclass
from enum import Enum
from typing import TypeVar

from fastcs.attributes import AttributeIO, AttributeIORef, AttrR, AttrW
from fastcs.connections import (
    IPConnection,
)
from fastcs.connections.ip_connection import IPConnectionSettings
from fastcs.util import ONCE

from fastcs_wpi_micro4.wpi_micro4_enums import parse_setting

NumberT = TypeVar("NumberT", int, float, str)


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
    def __init__(self, connection: IPConnection, lock: asyncio.Lock):
        super().__init__()

        self._connection = connection
        # Shared by all IOs: held for a whole "select line + command" exchange
        self._lock = lock

    async def send(
        self,
        attr: AttrW[NumberT, WpiMicro4ControllerCommandSettingIORef],
        value: NumberT,
    ) -> None:
        line_command = f"L{attr.io_ref.line_num};"
        char = value.value if isinstance(value, Enum) else attr.dtype(value)
        command = f"{char};"
        async with self._lock:
            try:
                await self._connection.send_query(f"{line_command}\n")
                r = await self._connection.send_query(f"{command}\n")
            except Exception as e:
                print(f"error: new line query - {e}")
                await self._reconnect()
                return
        v = r.strip(";\n ")
        if len(v) > 1:
            print(r, " val only:", v[1])
            try:
                await attr.update(parse_setting(attr.dtype, v[1]))
            except ValueError:
                print(f"unexpected reply to {command} : {r!r}")

    async def _reconnect(self) -> None:
        # The pump accepts only one client: close the old socket first
        try:
            await self._connection.close()
        except Exception:
            pass
        await self._connection.connect(IPConnectionSettings("192.168.1.6", 7004))

    async def update(
        self, attr: AttrR[NumberT, WpiMicro4ControllerCommandSettingIORef]
    ) -> None:
        line_command = f"L{attr.io_ref.line_num};"
        query = f"?{attr.io_ref.name}"
        async with self._lock:
            await self._connection.send_query(f"{line_command}\n")
            response = await self._connection.send_query(f"{query}\n")
        value = response.strip(query + "; \n")

        try:
            parsed = parse_setting(attr.dtype, value)
        except ValueError:
            line = attr.io_ref.line_num
            print(f"unexpected reply to {query} on line {line}: {response!r}")
            return
        await attr.update(parsed)
