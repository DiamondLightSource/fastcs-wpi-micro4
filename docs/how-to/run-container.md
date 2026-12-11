# Run the IOC in a container

The same container image runs the IOC for either Micro4 pump:

| Pump | Connection | Command |
| --- | --- | --- |
| Older pump | RS-232 through a terminal server (TCP) | `serial-ioc PV_PREFIX --ip IP --port PORT` |
| Newer pump | USB serial | `usb-ioc PV_PREFIX --device DEVICE` |

The examples below use [podman](https://podman.io); `docker` takes the same
options.

## Get the image

Released versions are published to the
[GitHub Container Registry](https://ghcr.io/DiamondLightSource/fastcs-wpi-micro4)
when a release is tagged:

```
podman pull ghcr.io/diamondlightsource/fastcs-wpi-micro4:<version>
```

To run code that is not released yet, build the image from a branch instead.
The full history is needed (no `--depth`), because the version number comes
from the git tags:

```
git clone --branch <branch> https://github.com/DiamondLightSource/fastcs-wpi-micro4.git
cd fastcs-wpi-micro4
podman build --target runtime -t fastcs-wpi-micro4:<branch> .
```

The clone is only needed for the build and can be deleted afterwards.

Check that the image works; it prints the version:

```
podman run --rm ghcr.io/diamondlightsource/fastcs-wpi-micro4:<version> --version
```

Below, `IMAGE` stands for the image name used above, e.g.
`ghcr.io/diamondlightsource/fastcs-wpi-micro4:<version>`.

## Older pump: serial, through a terminal server

The terminal server port must be configured as a raw TCP socket in server
mode (not "reverse telnet"), 9600 baud, 8 data bits, no parity, 1 stop bit,
no flow control.

Check that the server can reach it first, e.g. with `telnet 192.168.1.6 7004`.

```
podman run -dit --name wpi-micro4-serial --network host \
    IMAGE serial-ioc me18x-ea-spump-01:serial --ip 192.168.1.6 --port 7004
```

`--ip` and `--port` default to `192.168.1.6` and `7004`.

## Newer pump: USB

Pass the pump's serial device into the container with `--device`. Use the
stable `/dev/serial/by-id/` name rather than `/dev/ttyUSB0`, which can change
when other USB serial devices are plugged in:

```
ls /dev/serial/by-id/
```

```
podman run -dit --name wpi-micro4-usb --network host \
    --device /dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A10Q2NG8-if00-port0:/dev/ttyUSB0 \
    --group-add keep-groups \
    IMAGE usb-ioc me18x-ea-spump-01:usb --device /dev/ttyUSB0
```

`--group-add keep-groups` lets rootless podman use the device through your
own group membership (usually `dialout`); without it opening the port fails
with "Permission denied". `--device` defaults to `/dev/ttyUSB0` and
`--baudrate` to `9600`.

## Options explained

- `-dit`: runs in the background (`-d`) while keeping a terminal open (`-it`).
  The IOC starts an interactive IPython shell and exits at once without one.
- `--network host`: lets Channel Access clients (Phoebus, `caget`) on the
  network find the PVs.
- The PV prefix is used as given, so `me18x-ea-spump-01:usb` gives PVs such as
  `me18x-ea-spump-01:usb:VolumeL1`.

## Day to day

```
podman logs -f wpi-micro4-usb     # "iocRun: All initialization complete" when ready
podman attach wpi-micro4-usb      # IOC shell; leave with Ctrl+P then Ctrl+Q
podman stop -t 2 wpi-micro4-usb   # stop
podman start wpi-micro4-usb       # start again
podman rm -f wpi-micro4-usb       # remove, e.g. before running a new image
```

The same commands work for `wpi-micro4-serial`.

The serial IOC takes about 30 s to start (it reads every setting at the 50 ms
per character the pump requires); the USB IOC about 2 s.

The IOC ignores SIGTERM, so `podman stop` waits for its timeout and then kills
it; `-t 2` keeps that to 2 seconds.

## Screens

The IOC writes a Phoebus screen for its PVs at startup, to `/epics/opi` if
that folder exists in the container. Mount a host folder there to get it:

```
mkdir -p opi
podman run ... -v ./opi:/epics/opi IMAGE usb-ioc me18x-ea-spump-01:usb ...
```

This gives e.g. `opi/me18x-ea-spump-01:usb.bob` and `opi/index.bob`.

For the USB pump there is also a hand-made screen, `wpi_micro4_custom.bob` in
the repository. Open it with the macro `P` set to the PV prefix, e.g.
`P=me18x-ea-spump-01:usb`.

## Troubleshooting

- **Only one IOC per pump.** The terminal server accepts one TCP client, and a
  serial port can only be opened once. Stop any other IOC for the same pump
  first (e.g. one running in a devcontainer). Until then the serial IOC prints
  `cannot connect ... retrying` and the USB IOC `cannot open ... retrying`.
- **`no reply to ... reconnecting`** in the log means the pump did not answer
  within 2 s. The IOC reopens the connection and retries; if it keeps
  happening, check cabling, power and the terminal server settings.
