import asyncio
from dataclasses import KW_ONLY, dataclass
from enum import Enum
from typing import TypeVar

from fastcs.attributes import AttributeIO, AttributeIORef, AttrR, AttrW
from fastcs.connections import (
    IPConnection,
    IPConnectionSettings,
)
from fastcs.util import ONCE

from fastcs_wpi_micro4.wpi_micro4_enums import parse_setting

NumberT = TypeVar("NumberT", int, float, str)

CHAR_DELAY = 0.05  # seconds between characters, as the manual requires


@dataclass
class WpiMicro4ControllerValueSettingIORef(AttributeIORef):
    command: str
    query: str
    line_num: int
    _: KW_ONLY
    update_period: float | None = ONCE


# for the settings which require both the command and value
# query is the same a the comm
class WpiMicro4ControllerValueSettingIO(
    AttributeIO[NumberT, WpiMicro4ControllerValueSettingIORef]
):
    def __init__(self, connection: IPConnection, lock: asyncio.Lock):
        super().__init__()

        self._connection = connection
        # Shared by all IOs: held for a whole "select line + command" exchange
        self._lock = lock

    async def _reconnect(self) -> None:
        # The pump accepts only one client: close the old socket first
        try:
            await self._connection.close()
        except Exception:
            pass
        await self._connection.connect(IPConnectionSettings("192.168.1.6", 7004))
        await asyncio.sleep(3)

    async def task(self, ch):
        try:
            await self._connection.send_command(f"{ch}")
            # The pump drops characters sent faster than ~50 ms apart
            await asyncio.sleep(CHAR_DELAY)
        except Exception as e:
            print(f"error: CHAR command - {e}")
            await self._reconnect()

    async def send(
        self, attr: AttrW[NumberT, WpiMicro4ControllerValueSettingIORef], value: NumberT
    ) -> None:
        line_command = f"L{attr.io_ref.line_num};"
        if isinstance(value, Enum):
            char = value.value
        else:
            # "20" not "20.0", so values fit the pump's 4 digit limit
            char = f"{attr.dtype(value):g}"
        command = f"{attr.io_ref.command}{char};"
        list_of_chars = list(command)
        if "e" in char:  # e.g. 1e+06 - not something the pump understands
            print(f"Value {value} out of range for the pump.")
            return
        if len(list_of_chars) > 7:  # command letter + 4 numerals +'.' + ';'
            print("Too many chars. The limit is 4.")
            return

        async with self._lock:
            try:
                await self._connection.send_query(f"{line_command}\n")
            except Exception as e:
                print(f"error: LINE query - {e}")
                await self._reconnect()
                return
            for ch in list_of_chars:
                await self.task(ch)
            try:
                resp = await self._connection.send_query("\n")
            except Exception as e:
                print(f"error: new line query - {e}")
                await self._reconnect()
                return

        if len(resp) > 5:
            val = resp.strip(f"{attr.io_ref.command};\n ")
            print("val only:", val)
            try:
                if ";" in val:  # for values
                    updated = val.split(";")[1]
                else:  # for syringe type
                    updated = val[1].capitalize()
                parsed = parse_setting(attr.dtype, updated)
            except (ValueError, IndexError):
                print(f"unexpected reply to {command} : {resp!r}")
                return
            await attr.update(parsed)

    async def update(
        self, attr: AttrR[NumberT, WpiMicro4ControllerValueSettingIORef]
    ) -> None:
        line_command = f"L{attr.io_ref.line_num};"
        query = f"?{attr.io_ref.query}"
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
