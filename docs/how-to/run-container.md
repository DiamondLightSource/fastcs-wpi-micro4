# Run the IOC in a container

This guide adds a Micro4 pump IOC to an epics-containers *services*
repository, the kind created from
[services-template-compose](https://github.com/epics-containers/services-template-compose)
and run with `docker compose` (backed by podman at DLS). It uses the
`me18x-services` repository and its `me18x-ea-spump-01` service as the
example.

## How a services repository is laid out

```
me18x-services/
├── environment.sh            # source this first: sets up docker compose / podman
├── compose.yaml              # lists the services deployed on this server
├── include/
│   └── ioc.yml               # settings shared by every IOC ("linux_ioc")
├── opi/
│   └── auto-generated/       # screens written by the IOCs at startup (not in git)
└── services/
    ├── .ioc_template/        # starting point for a new IOC
    └── me18x-ea-spump-01/
        └── compose.yml       # one folder and compose file per IOC
```

Each IOC is a folder in `services/` with its own `compose.yml`. The top
level `compose.yaml` decides which of them run.

## 1. Choose the command for your pump

The image is `ghcr.io/diamondlightsource/fastcs-wpi-micro4`. Its entrypoint
is `fastcs-wpi-micro4`, so the compose `command` is just the subcommand and
its arguments:

| Pump | Connection | `command` |
| --- | --- | --- |
| Older pump | RS-232 through a terminal server (TCP) | `["serial-ioc", "PV_PREFIX", "--ip", "IP", "--port", "PORT"]` |
| Newer pump | USB serial | `["usb-ioc", "PV_PREFIX", "--device", "/dev/ttyUSB0"]` |

The `serial-ioc` and `usb-ioc` commands need a release newer than 0.1.3;
0.1.3 and earlier only have a single `ioc PV_PREFIX` command for the USB pump.

`PV_PREFIX` is used as given, so `me18x-ea-spump-01` gives PVs such as
`me18x-ea-spump-01:VolumeL1`. Defaults: `--ip 192.168.1.6`, `--port 7004`,
`--device /dev/ttyUSB0`, `--baudrate 9600`.

## 2. Create the service

Make a folder named after the IOC and add a `compose.yml` to it.

### Newer pump (USB)

`services/me18x-ea-spump-01/compose.yml`:

```yaml
services:

  me18x-ea-spump-01:
    container_name: me18x-ea-spump-01

    extends:
      service: linux_ioc
      file: ../../include/ioc.yml

    image: ghcr.io/diamondlightsource/fastcs-wpi-micro4:<version>

    command: ["usb-ioc", "me18x-ea-spump-01", "--device", "/dev/ttyUSB0"]

    # pass the pump into the container as /dev/ttyUSB0
    devices:
      - "/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A10Q2NG8-if00-port0:/dev/ttyUSB0"

    # let rootless podman open the device through your own groups (dialout)
    annotations:
      run.oci.keep_original_groups: "1"

    # where the IOC writes its screens
    volumes:
      - ../../opi/auto-generated/me18x-ea-spump-01:/epics/opi

    # the IOC ignores SIGTERM; don't wait 10 s for it on stop
    stop_grace_period: 2s

    labels:
      version: <version>

    environment:
      IOC_NAME: me18x-ea-spump-01
```

Find the `by-id` name of your pump with `ls /dev/serial/by-id/` on the server
it is plugged into. Use that name rather than `/dev/ttyUSB0` on the host side,
because `ttyUSBn` numbers change when other USB serial devices are plugged in.
Inside the container it is always `/dev/ttyUSB0`.

### Older pump (serial through a terminal server)

No device is needed; the IOC connects over the network:

```yaml
services:

  me18x-ea-spump-02:
    container_name: me18x-ea-spump-02

    extends:
      service: linux_ioc
      file: ../../include/ioc.yml

    image: ghcr.io/diamondlightsource/fastcs-wpi-micro4:<version>

    command: ["serial-ioc", "me18x-ea-spump-02", "--ip", "192.168.1.6", "--port", "7004"]

    volumes:
      - ../../opi/auto-generated/me18x-ea-spump-02:/epics/opi

    stop_grace_period: 2s

    labels:
      version: <version>

    environment:
      IOC_NAME: me18x-ea-spump-02
```

The terminal server port must be a raw TCP socket in server mode (not
"reverse telnet"), 9600 baud, 8 data bits, no parity, 1 stop bit, no flow
control. Check it from the server first with `nc -vz 192.168.1.6 7004`.

### What the settings do

- `extends: linux_ioc` pulls in the shared settings from `include/ioc.yml`:
  `network_mode: host` (so Channel Access clients on the network find the
  PVs), `tty` and `stdin_open` (the IOC exits at once without a terminal),
  `restart: unless-stopped`, and the IOC labels. They don't need repeating.
- `image`: pin a released version rather than `latest`, so a redeploy
  doesn't silently change the IOC. Released versions are listed at
  <https://github.com/DiamondLightSource/fastcs-wpi-micro4/pkgs/container/fastcs-wpi-micro4>.
- `volumes`: the IOC writes its Phoebus screen to `/epics/opi` if that folder
  exists, so mounting it makes the screen appear in `opi/auto-generated/`.

## 3. Add it to the server's compose file

List the new service in the top level `compose.yaml`:

```yaml
include:
  - services/me18x-ea-spump-01/compose.yml
```

## 4. Start it

From the root of the services repository:

```bash
source ./environment.sh               # loads docker compose, sets the `dc` alias
mkdir -p opi/auto-generated/me18x-ea-spump-01
dc up -d me18x-ea-spump-01
dc logs -f me18x-ea-spump-01          # "iocRun: All initialization complete" when ready
caget me18x-ea-spump-01:VolumeL1      # check the PVs are served
```

The USB IOC takes about 2 s to start; the serial IOC about 30 s, because it
reads every setting at the 50 ms per character the pump requires.

## Day to day

```bash
dc logs -f me18x-ea-spump-01      # follow the log
dc attach me18x-ea-spump-01       # IOC shell; leave with Ctrl+P then Ctrl+Q
dc stop me18x-ea-spump-01         # stop
dc start me18x-ea-spump-01        # start again
dc pull me18x-ea-spump-01         # after changing the image version...
dc up -d me18x-ea-spump-01        # ...recreate the container with it
dc down me18x-ea-spump-01         # remove the container
```

## Screens

The generated screen lands in
`opi/auto-generated/me18x-ea-spump-01/`, e.g. `me18x-ea-spump-01.bob`.
Open it in Phoebus by its full path.

For the USB pump there is also a hand-made screen, `wpi_micro4_custom.bob`
in this repository. Copy it into the services repository's `opi/` folder
(which is kept in git) and open it with the macro `P` set to the PV prefix:

```bash
phoebus -resource "file:$PWD/opi/wpi_micro4_custom.bob?P=me18x-ea-spump-01"
```

## Troubleshooting

- **Only one IOC per pump.** The terminal server accepts one TCP client and
  a serial port can only be opened once. Stop any other IOC for the same pump
  first (another container, or one running in a devcontainer). Until then
  the serial IOC prints `cannot connect ... retrying` and the USB IOC
  `cannot open ... retrying`. Right after a client disconnects the terminal
  server holds the port for a few seconds, so a few retries are normal.
- **`Permission denied` opening the USB device:** the
  `run.oci.keep_original_groups` annotation is missing, or your user is not in
  the group that owns the device (check with `ls -l /dev/ttyUSB*`).
- **`no reply to ... reconnecting`** means the pump did not answer within
  2 s. The IOC reopens the connection and retries; if it keeps happening,
  check cabling, power and the terminal server settings.

## Trying the image without a services repository

To test a pump quickly, run the image directly with podman:

```bash
podman run --rm -it --network host \
    ghcr.io/diamondlightsource/fastcs-wpi-micro4:<version> \
    serial-ioc me18x-ea-spump-02 --ip 192.168.1.6 --port 7004
```

To run code that is not released yet, build the image from this repository
with `podman build --target runtime -t fastcs-wpi-micro4:dev .` (from a full
clone, not `--depth 1`, as the version comes from the git tags) and use
`fastcs-wpi-micro4:dev` as the image.
