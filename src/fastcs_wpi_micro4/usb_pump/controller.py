import asyncio
from enum import Enum

from fastcs.attributes import AttrR, AttrRW
from fastcs.controllers import Controller

from fastcs_wpi_micro4.usb_pump.command_setting_io import (
    WpiMicro4ControllerCommandSettingIO,
    WpiMicro4ControllerCommandSettingIORef,
)
from fastcs_wpi_micro4.usb_pump.connection import (
    USBConnection,
    USBConnectionSettings,
    connect,
)
from fastcs_wpi_micro4.usb_pump.enums import (
    Mode,
    MotorDrive,
    PumpDirection,
    PumpState,
    RateUnits,
    SyringeType,
    VolumeCounterMode,
)
from fastcs_wpi_micro4.usb_pump.query_io import (
    WpiMicro4ControllerQueryIO,
    WpiMicro4ControllerQueryIORef,
)
from fastcs_wpi_micro4.usb_pump.type_setting_io import (
    WpiMicro4ControllerTypeSettingIO,
    WpiMicro4ControllerTypeSettingIORef,
)
from fastcs_wpi_micro4.usb_pump.value_setting_io import (
    WpiMicro4ControllerValueSettingIO,
    WpiMicro4ControllerValueSettingIORef,
)

NUM_LINES = 2  # syringes connected to this controller
POLL_PERIOD = 1.0  # seconds between reads while a line runs


class WpiMicro4Controller(Controller):
    def __init__(self, settings: USBConnectionSettings):
        self._usb_settings = settings
        self.connection = USBConnection()

        # One exchange with the pump at a time, so a background read can never
        # get between selecting a line and the command meant for that line
        lock = asyncio.Lock()
        self._value_io = WpiMicro4ControllerValueSettingIO(
            self.connection, lock, settings
        )
        self._command_io = WpiMicro4ControllerCommandSettingIO(
            self.connection, lock, settings
        )
        self._query_io = WpiMicro4ControllerQueryIO(self.connection, lock, settings)
        self._type_io = WpiMicro4ControllerTypeSettingIO(
            self.connection, lock, settings
        )
        super().__init__(
            ios=[self._value_io, self._command_io, self._query_io, self._type_io]
        )
        self._watcher: asyncio.Task[None] | None = None

        self.creat_setting_attributes()
        self.watch_lines_while_running()

    async def connect(self):
        await connect(self.connection, self._usb_settings)

    def watch_lines_while_running(self):
        """Keep state and delivered volume up to date while any line runs.

        While a line reports Run, every line's state is polled (a grouped run
        starts several) and the volume counter of each running line is read,
        so it updates as the pump delivers. When a line stops, its counter is
        read once more to show the final volume. Polling stops when every
        line has stopped, which keeps the link free otherwise.
        """

        async def on_state(value: Enum) -> None:
            if value is PumpState["Run"] and (
                self._watcher is None or self._watcher.done()
            ):
                self._watcher = asyncio.create_task(self._poll_until_stopped())

        for line in range(1, NUM_LINES + 1):
            getattr(self, f"pump_state_l{line}").add_on_update_callback(on_state)

    async def _poll_until_stopped(self):
        run = PumpState["Run"]
        while True:
            await asyncio.sleep(POLL_PERIOD)
            any_running = False
            for line in range(1, NUM_LINES + 1):
                state = getattr(self, f"pump_state_l{line}")
                counter = getattr(self, f"volume_counter_l{line}")
                was_running = state.get() is run
                await self._command_io.update(state)
                if state.get() is run:
                    any_running = True
                    await self._query_io.update(counter)
                elif was_running:
                    # Just stopped: show the final volume
                    await self._query_io.update(counter)
            if not any_running:
                return

    def creat_setting_attributes(self):
        float_atrr_names_commands = ["volume_l", "delivery_rate_l"]
        float_commands = ["V", "R"]  # queries same as commands
        enum_atrr_base_names = [  # pv values are commands
            "pump_direction_l",  # I/W
            "rate_units_l",  # S/M
            "mode_l",  # N/P/D
            "motor_drive_l",  # BT/BS
            "volume_counter_mode_l",  # EN/EI
            "pump_state_l",  # G/H/U
        ]
        enum_queries = ["D", "U", "M", "B", "E", "G"]
        # drop down choices, in the same order as enum_atrr_base_names
        enum_types = [
            PumpDirection,
            RateUnits,
            Mode,
            MotorDrive,
            VolumeCounterMode,
            PumpState,
        ]
        for line in range(1, NUM_LINES + 1):
            group = f"Line{line}"
            for name, command in zip(
                float_atrr_names_commands, float_commands, strict=True
            ):
                setattr(
                    self,
                    f"{name}{line}",
                    AttrRW(
                        float,
                        io_ref=WpiMicro4ControllerValueSettingIORef(
                            command, command, line
                        ),
                        precision=1,
                        group=group,
                    ),
                )
            for name, query, enum_type in zip(
                enum_atrr_base_names, enum_queries, enum_types, strict=True
            ):
                setattr(
                    self,
                    f"{name}{line}",
                    AttrRW(
                        enum_type,
                        io_ref=WpiMicro4ControllerCommandSettingIORef(query, line),
                        group=group,
                    ),
                )
            # read only: delivered/remaining volume, depending on the counter mode
            setattr(
                self,
                f"volume_counter_l{line}",
                AttrR(
                    float,
                    io_ref=WpiMicro4ControllerQueryIORef("C", line),
                    group=group,
                ),
            )
            # syringe type, with the volume and length the pump reports for it
            volume = AttrR(str, group=group)
            length = AttrR(str, group=group)
            setattr(self, f"syringe_volume_l{line}", volume)
            setattr(self, f"syringe_length_l{line}", length)
            setattr(
                self,
                f"type_l{line}",
                AttrRW(
                    SyringeType,
                    io_ref=WpiMicro4ControllerTypeSettingIORef(line, volume, length),
                    group=group,
                ),
            )
