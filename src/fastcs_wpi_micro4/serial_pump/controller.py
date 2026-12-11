import asyncio
from enum import Enum

from fastcs.attributes import AttrR, AttrRW
from fastcs.connections import (
    IPConnection,
    IPConnectionSettings,
)
from fastcs.controllers import Controller

from fastcs_wpi_micro4.serial_pump.command_setting_io import (
    WpiMicro4ControllerCommandSettingIO,
    WpiMicro4ControllerCommandSettingIORef,
)
from fastcs_wpi_micro4.serial_pump.connection import connect
from fastcs_wpi_micro4.serial_pump.enums import (
    Beeper,
    HoldToggle,
    Microstepping,
    Mode,
    PumpDirection,
    PumpState,
    RateUnits,
    SyringeType,
)
from fastcs_wpi_micro4.serial_pump.query_io import (
    WpiMicro4ControllerQueryIO,
    WpiMicro4ControllerQueryIORef,
)
from fastcs_wpi_micro4.serial_pump.value_setting_io import (
    WpiMicro4ControllerValueSettingIO,
    WpiMicro4ControllerValueSettingIORef,
)

POLL_PERIOD = 1.0  # seconds between pump state reads while a line runs


class WpiMicro4Controller(Controller):
    def __init__(self, settings: IPConnectionSettings):
        self._ip_settings = settings
        self.connection = IPConnection()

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
        super().__init__(ios=[self._value_io, self._command_io, self._query_io])
        self._watcher: asyncio.Task[None] | None = None

        self.creat_setting_attributes()
        self.refresh_rate_on_microstepping_change()
        self.watch_pump_state_while_running()

    def refresh_rate_on_microstepping_change(self):
        """Re-read the delivery rate whenever microstepping changes.

        The pump resets the delivery rate to 1 when microstepping is turned on,
        so the value shown would otherwise be stale.
        """
        for line in range(1, 5):
            microstepping = getattr(self, f"microstepping_on_l{line}")
            rate = getattr(self, f"delivery_rate_l{line}")

            async def refresh(
                _value: Enum,
                rate: AttrRW[float, WpiMicro4ControllerValueSettingIORef] = rate,
            ) -> None:
                await self._value_io.update(rate)
                # FastCS only copies the readback to the setpoint at startup;
                # the pump changed the setting itself, so show it in both
                await rate._call_sync_setpoint_callbacks(  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
                    rate.get()
                )

            microstepping.add_on_update_callback(refresh)

    def watch_pump_state_while_running(self):
        """Keep state and delivered volume up to date while any line runs.

        The pump stops by itself once the volume is delivered, so while any line
        reports Run all four lines' states are polled (a grouped run starts
        several) and the volume counter of each running line is read, so it
        updates as the pump delivers. When a line stops its counter is read once
        more to show the final volume. Polling only while running keeps the
        link free otherwise.
        """

        async def on_state(value: Enum) -> None:
            if value is PumpState.Run and (
                self._watcher is None or self._watcher.done()
            ):
                self._watcher = asyncio.create_task(self._poll_until_stopped())

        for line in range(1, 5):
            getattr(self, f"pump_state_l{line}").add_on_update_callback(on_state)

    async def _poll_until_stopped(self):
        while True:
            await asyncio.sleep(POLL_PERIOD)
            any_running = False
            for line in range(1, 5):
                state = getattr(self, f"pump_state_l{line}")
                counter = getattr(self, f"volume_counter_l{line}")
                was_running = state.get() is PumpState.Run
                await self._command_io.update(state)
                running = state.get() is PumpState.Run
                any_running = any_running or running
                if running or was_running:
                    # Delivered so far, or the final volume if it just stopped
                    await self._value_io.update(counter)
                    await counter._call_sync_setpoint_callbacks(counter.get())  # noqa: SLF001
            if not any_running:
                return

    async def connect(self):
        await connect(self.connection, self._ip_settings)

    def creat_setting_attributes(self):
        float_atrr_names_commands = ["volume_l", "volume_counter_l", "delivery_rate_l"]
        float_commands = ["V", "C", "R"]  # queries same as commands
        float_queries = ["V", "C", "R"]
        string_atrr_base_names = [  # pv values are commands
            "mode_l",  # P/N/D
            "pump_direction_l",  # I/W
            "rate_units_l",  # S/M
            "pump_state_l",  # G/H
            "beeper_l",  # 2 (on)/1 (off)
            "hold_toggle_l",  # 3(hold)/4(toggle)
            "microstepping_on_l",  # 6(on)/7(off)
        ]
        string_queries = ["M", "D", "U", "G", "1", "3", "6"]
        # drop down choices, in the same order as string_atrr_base_names
        enum_types: list[type[Enum]] = [
            Mode,
            PumpDirection,
            RateUnits,
            PumpState,
            Beeper,
            HoldToggle,
            Microstepping,
        ]
        float_atrr_names_queries = [
            "maximum_rate_l",
            "step_rate_l",
            "number_of_steps_l",
        ]
        float_queries_only = ["X", "P", "T"]  # ?P = nL/step, ?T = steps taken
        for line in range(4):
            group = f"Line{line + 1}"
            for j in range(len(float_atrr_names_commands)):
                base_name = float_atrr_names_commands[j]
                attr_name = f"{base_name}{line + 1}"
                setattr(
                    self,
                    attr_name,
                    AttrRW(
                        float,
                        io_ref=WpiMicro4ControllerValueSettingIORef(
                            float_commands[j], float_queries[j], line + 1
                        ),
                        group=group,
                    ),
                )
            for j in range(len(string_atrr_base_names)):
                base_name = string_atrr_base_names[j]
                attr_name = f"{base_name}{line + 1}"
                setattr(
                    self,
                    attr_name,
                    AttrRW(
                        enum_types[j],
                        io_ref=WpiMicro4ControllerCommandSettingIORef(
                            string_queries[j], line + 1
                        ),
                        group=group,
                    ),
                )
            for j in range(len(float_atrr_names_queries)):
                base_name = float_atrr_names_queries[j]
                attr_name = f"{base_name}{line + 1}"
                setattr(
                    self,
                    attr_name,
                    AttrR(
                        float,
                        io_ref=WpiMicro4ControllerQueryIORef(
                            float_queries_only[j], line + 1
                        ),
                        group=group,
                    ),
                )
            # special case
            base_name = "type_l"
            attr_name = f"{base_name}{line + 1}"
            setattr(
                self,
                attr_name,
                AttrRW(
                    SyringeType,
                    io_ref=WpiMicro4ControllerValueSettingIORef("T", "S", line + 1),
                    group=group,
                ),
            )
