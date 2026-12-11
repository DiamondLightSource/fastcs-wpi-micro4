"""Interface for ``python -m fastcs_wpi_micro4``."""

from pathlib import Path
from typing import Optional

import typer
from fastcs.connections import IPConnectionSettings
from fastcs.controllers import Controller
from fastcs.launch import FastCS
from fastcs.transports.epics import EpicsCAOptions
from fastcs.transports.epics.ca.transport import EpicsCATransport
from fastcs.transports.epics.options import EpicsGUIOptions

from fastcs_wpi_micro4 import __version__

__all__ = ["main"]

app = typer.Typer()

OPI_PATH = Path("/epics/opi")
DEFAULT_IP = "192.168.1.6"
DEFAULT_PORT = 7004
DEFAULT_DEVICE = "/dev/ttyUSB0"
DEFAULT_BAUDRATE = 9600


def version_callback(value: bool):
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(
    # TODO: typer does not support `bool | None` yet
    # https://github.com/tiangolo/typer/issues/533
    version: Optional[bool] = typer.Option(  # noqa
        None,
        "--version",
        callback=version_callback,
        is_eager=True,
        help="Print the version and exit",
    ),
):
    pass


def _run(controller: Controller, pv_prefix: str, title: str) -> None:
    ui_path = OPI_PATH if OPI_PATH.is_dir() else Path.cwd() / "opi"

    options = EpicsCATransport(
        epicsca=EpicsCAOptions(),
        gui=EpicsGUIOptions(output_dir=ui_path, title=f"{title} - {pv_prefix}"),
    )
    controller.set_path([pv_prefix])
    launcher = FastCS(controller, [options])
    launcher.run()  # type: ignore


@app.command("serial-ioc")
def serial_ioc(
    pv_prefix: str = typer.Argument(),
    ip: str = typer.Option(DEFAULT_IP, help="IP address of the terminal server"),
    port: int = typer.Option(DEFAULT_PORT, help="TCP port of the terminal server"),
):
    """IOC for the older Micro4 pump, RS-232 through a terminal server."""
    from fastcs_wpi_micro4.serial_pump.controller import WpiMicro4Controller

    controller = WpiMicro4Controller(IPConnectionSettings(ip, port))
    _run(controller, pv_prefix, "WPI-MICRO4 serial")


@app.command("usb-ioc")
def usb_ioc(
    pv_prefix: str = typer.Argument(),
    device: str = typer.Option(DEFAULT_DEVICE, help="Serial device of the pump"),
    baudrate: int = typer.Option(DEFAULT_BAUDRATE, help="Serial baud rate"),
):
    """IOC for the newer Micro4 pump, USB serial connection."""
    from fastcs_wpi_micro4.usb_pump.connection import USBConnectionSettings
    from fastcs_wpi_micro4.usb_pump.controller import WpiMicro4Controller

    controller = WpiMicro4Controller(USBConnectionSettings(device, baudrate))
    _run(controller, pv_prefix, "WPI-MICRO4 USB")


if __name__ == "__main__":
    app()
