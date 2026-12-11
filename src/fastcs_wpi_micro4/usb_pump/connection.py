"""USB serial link to the newer Micro4 pump, with exchanges that cannot hang.

Every command is sent with a trailing carriage return and every reply ends
with ``OK\\n\\r``. A reply the pump never finishes (a dropped character, an
unplugged cable) would otherwise block the driver for ever, so every read is
time limited, and a failed exchange reopens the port and tries again.
"""

import asyncio
from collections.abc import Coroutine
from dataclasses import dataclass
from typing import Any

import serial_asyncio
from fastcs.tracer import Tracer

REPLY_END = b"OK\n\r"
REPLY_TIMEOUT = 2.0  # seconds to wait for one reply
RETRIES = 2  # extra attempts at a "select line + command" exchange
CONNECT_RETRY_DELAY = 2.0  # seconds between attempts to open the port


class DisconnectedError(Exception):
    """Raised if the serial port is used before it is opened."""


@dataclass
class USBConnectionSettings:
    port: str = "/dev/ttyUSB0"
    baudrate: int = 9600


class USBConnection(Tracer):
    """A serial port that sends one command and reads its reply.

    It holds no lock of its own: the controller shares one lock between all
    IOs, held for a whole "select line + command" exchange.
    """

    def __init__(self):
        super().__init__()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def connect(self, settings: USBConnectionSettings) -> None:
        # pyserial-asyncio is untyped
        self._reader, self._writer = await serial_asyncio.open_serial_connection(  # pyright: ignore[reportUnknownMemberType]
            url=settings.port, baudrate=settings.baudrate
        )

    async def close(self) -> None:
        if self._writer is not None:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:
                pass
        self._reader = self._writer = None

    async def send_query(self, command: str) -> str:
        """Send ``command`` and return the whole reply, up to ``OK\\n\\r``.

        Raises TimeoutError if the reply does not end within REPLY_TIMEOUT.
        """
        if self._reader is None or self._writer is None:
            raise DisconnectedError("Need to call connect() before using the pump.")
        self._writer.write(f"{command}\r".encode())
        await self._writer.drain()
        data = await asyncio.wait_for(self._reader.readuntil(REPLY_END), REPLY_TIMEOUT)
        response = data.decode(errors="replace")
        self.log_event(  # pyright: ignore[reportUnknownMemberType]
            "Received query response", query=command, response=response
        )
        return response


async def connect(connection: USBConnection, settings: USBConnectionSettings) -> None:
    """Open the port, retrying until it can be opened (e.g. pump plugged in)."""
    attempt = 1
    while True:
        try:
            await connection.connect(settings)
            if attempt > 1:
                print(f"opened {settings.port}")
            return
        except OSError as e:  # includes serial.SerialException
            print(f"cannot open {settings.port} (attempt {attempt}: {e}), retrying")
            attempt += 1
            await asyncio.sleep(CONNECT_RETRY_DELAY)


async def reconnect(connection: USBConnection, settings: USBConnectionSettings) -> None:
    """Reopen the port, dropping any late reply still in the old one."""
    await connection.close()
    await connect(connection, settings)


async def exchange_on_line(
    connection: USBConnection,
    settings: USBConnectionSettings,
    line: int,
    command: str,
) -> str:
    """Select ``line``, send ``command`` and return the pump's reply to it.

    Used for queries (``?V``) and settings (``V12.5``) alike. The caller must
    hold the shared lock. After a timeout the port is reopened, so a late
    reply cannot be read as the answer to the next command, and the whole
    exchange is tried again.
    """
    for attempt in range(RETRIES + 1):
        try:
            await connection.send_query(f"L{line}")
            return await connection.send_query(command)
        except (TimeoutError, asyncio.IncompleteReadError):
            print(
                f"no reply to {command} on line {line} "
                f"(attempt {attempt + 1} of {RETRIES + 1}), reconnecting"
            )
            await reconnect(connection, settings)
    raise TimeoutError(f"pump did not answer {command} on line {line}")


_background_writes: set[asyncio.Task[None]] = set()  # keeps running writes alive


def write_in_background(coro: Coroutine[Any, Any, None], what: str) -> None:
    """Run a write to the pump without making the caller wait for it.

    FastCS makes setpoint PVs blocking: the IOC only publishes a new setpoint
    once ``send`` returns, and in the meantime Phoebus combo boxes redraw from
    the old setpoint, so they flick new -> old -> new. Returning at once
    publishes the setpoint immediately; the readback follows when the pump
    confirms. Writes still reach the pump one at a time and in order, because
    each one waits for the shared lock.
    """

    async def run() -> None:
        try:
            await coro
        except Exception as e:
            print(f"error: writing {what} - {e!r}")

    task = asyncio.create_task(run())
    _background_writes.add(task)
    task.add_done_callback(_background_writes.discard)
