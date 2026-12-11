import asyncio
from dataclasses import KW_ONLY, dataclass
from enum import Enum
from typing import Any

from fastcs.attributes import AttributeIO, AttributeIORef, AttrR, AttrW
from fastcs.connections import (
    IPConnection,
    IPConnectionSettings,
)
from fastcs.util import ONCE

from fastcs_wpi_micro4.serial_pump.connection import (
    query_on_line,
    reconnect,
    send_query,
    write_in_background,
)
from fastcs_wpi_micro4.serial_pump.enums import parse_setting

NumberT = Any  # float or an enum, depending on the attribute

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

    async def _reconnect(self) -> None:
        await reconnect(self._connection, self._settings)
        await asyncio.sleep(3)

    async def task(self, ch: str) -> None:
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
        # Return at once so the setpoint PV updates without flicker,
        # see write_in_background
        write_in_background(self._send(attr, value), f"{attr.io_ref} = {value!r}")

    async def _send(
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
                await send_query(self._connection, f"{line_command}\n")
            except Exception as e:
                print(f"error: LINE query - {e}")
                await self._reconnect()
                return
            for ch in list_of_chars:
                await self.task(ch)
            try:
                resp = await send_query(self._connection, "\n")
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
            assert isinstance(attr, AttrR)
            await attr.update(parsed)

    async def update(
        self, attr: AttrR[NumberT, WpiMicro4ControllerValueSettingIORef]
    ) -> None:
        query = f"?{attr.io_ref.query}"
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
