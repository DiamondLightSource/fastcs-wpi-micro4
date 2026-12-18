"""Exchanges with the pump that cannot hang the driver.

``IPConnection.send_query`` waits for a reply line with no time limit, so a
single reply the pump never sends (a dropped character, say) would block the
driver for ever. Every read from the pump goes through here instead.
"""

import asyncio
from collections.abc import Coroutine
from typing import Any

from fastcs.connections import IPConnection, IPConnectionSettings

REPLY_TIMEOUT = 2.0  # seconds to wait for one reply line
RETRIES = 2  # extra attempts at a "select line + query" exchange
CONNECT_TIMEOUT = 5.0  # seconds to wait for the terminal server to accept


async def connect(connection: IPConnection, settings: IPConnectionSettings) -> None:
    """Connect, retrying until the terminal server accepts.

    The terminal server takes one client at a time and holds the port for a few
    seconds after the previous client goes (e.g. just after an IOC restart).
    Meanwhile it ignores new connections rather than refusing them, so without a
    timeout the connect would wait for ever.
    """
    attempt = 1
    while True:
        try:
            await asyncio.wait_for(connection.connect(settings), CONNECT_TIMEOUT)
            if attempt > 1:
                print(f"connected to {settings.ip}:{settings.port}")
            return
        except (TimeoutError, OSError) as e:
            print(
                f"cannot connect to {settings.ip}:{settings.port} "
                f"(attempt {attempt}: {e!r}), port may still be held, retrying"
            )
            attempt += 1
            await asyncio.sleep(1)


async def reconnect(connection: IPConnection, settings: IPConnectionSettings) -> None:
    """Open a fresh socket, dropping any late reply still in the old one."""
    # The pump accepts only one client: close the old socket first
    try:
        await connection.close()
    except Exception:
        pass
    await connect(connection, settings)


async def send_query(connection: IPConnection, message: str) -> str:
    """Send ``message`` and return the reply line.

    Raises TimeoutError if no reply arrives within REPLY_TIMEOUT.
    """
    return await asyncio.wait_for(connection.send_query(message), REPLY_TIMEOUT)


async def query_on_line(
    connection: IPConnection,
    settings: IPConnectionSettings,
    line: int,
    query: str,
) -> str:
    """Select ``line`` and send ``query``, returning the pump's reply.

    The caller must hold the shared lock. After a timeout the connection is
    reopened, so a late reply cannot be read as the answer to the next query,
    and the whole exchange is tried again.
    """
    for attempt in range(RETRIES + 1):
        try:
            await send_query(connection, f"L{line};\n")
            return await send_query(connection, f"{query}\n")
        except TimeoutError:
            print(
                f"no reply to {query} on line {line} "
                f"(attempt {attempt + 1} of {RETRIES + 1}), reconnecting"
            )
            await reconnect(connection, settings)
    raise TimeoutError(f"pump did not answer {query} on line {line}")


_background_writes: set[asyncio.Task[None]] = set()  # keeps running writes alive


def write_in_background(coro: Coroutine[Any, Any, None], what: str) -> None:
    """Run a write to the pump without making the caller wait for it.

    FastCS makes setpoint PVs blocking: the IOC only publishes a new setpoint
    once ``send`` returns. A write takes ~0.5 s of serial traffic, and in that
    time Phoebus combo boxes redraw from the old setpoint, so they flick
    new -> old -> new. Returning at once publishes the setpoint immediately;
    the readback follows when the pump confirms. Writes still reach the pump
    one at a time and in order, because each one waits for the shared lock.
    """

    async def run() -> None:
        try:
            await coro
        except Exception as e:
            print(f"error: writing {what} - {e!r}")

    task = asyncio.create_task(run())
    _background_writes.add(task)
    task.add_done_callback(_background_writes.discard)
