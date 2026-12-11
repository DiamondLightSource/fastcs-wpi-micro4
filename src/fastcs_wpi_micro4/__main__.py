"""Interface for ``python -m fastcs_kds_legato``."""

from pathlib import Path
from typing import Optional

import typer
from fastcs.connections import IPConnectionSettings
from fastcs.launch import FastCS
from fastcs.transports.epics import EpicsCAOptions
from fastcs.transports.epics.ca.transport import EpicsCATransport
from fastcs.transports.epics.options import EpicsGUIOptions

from fastcs_wpi_micro4 import __version__
from fastcs_wpi_micro4.wpi_micro4_controller import WpiMicro4Controller

__all__ = ["main"]

app = typer.Typer()

OPI_PATH = Path("/epics/opi")
DEFAULT_IP = "192.168.1.6"
DEFAULT_PORT = 7004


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


@app.command()
def ioc(
    pv_prefix: str = typer.Argument(),
    ip: str = typer.Option(DEFAULT_IP, help="IP address of the Micro4 pump"),
    port: int = typer.Option(DEFAULT_PORT, help="TCP port of the Micro4 pump"),
):
    ui_path = OPI_PATH if OPI_PATH.is_dir() else Path.cwd() / "opi"

    connection_settings = IPConnectionSettings(ip, port)
    # Create a controller instance
    controller = WpiMicro4Controller(connection_settings)

    # IOC options
    options = EpicsCATransport(
        epicsca=EpicsCAOptions(),
        gui=EpicsGUIOptions(
            output_dir=ui_path,
            title=f"WPI-MICRO4 - {pv_prefix}",
        ),
    )
    controller.set_path([pv_prefix])
    # ...and pass them both to FastCS
    launcher = FastCS(controller, [options])
    # launcher.create_docs()
    # launcher.create_gui()
    launcher.run()  # type: ignore


if __name__ == "__main__":
    app()
