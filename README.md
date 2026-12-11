[![CI](https://github.com/DiamondLightSource/fastcs-wpi-micro4/actions/workflows/ci.yml/badge.svg)](https://github.com/DiamondLightSource/fastcs-wpi-micro4/actions/workflows/ci.yml)
[![Coverage](https://codecov.io/gh/DiamondLightSource/fastcs-wpi-micro4/branch/main/graph/badge.svg)](https://codecov.io/gh/DiamondLightSource/fastcs-wpi-micro4)
[![PyPI](https://img.shields.io/pypi/v/fastcs-wpi-micro4.svg)](https://pypi.org/project/fastcs-wpi-micro4)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://www.apache.org/licenses/LICENSE-2.0)

# fastcs_wpi_micro4

FastCS support for Micro4 controller of UltraMircoPumpIII syringe pump.

This is where you should write a short paragraph that describes what your module does,
how it does it, and why people should use it.

Source          | <https://github.com/DiamondLightSource/fastcs-wpi-micro4>
:---:           | :---:
PyPI            | `pip install fastcs-wpi-micro4`
Docker          | `docker run ghcr.io/diamondlightsource/fastcs-wpi-micro4:latest`
Documentation   | <https://diamondlightsource.github.io/fastcs-wpi-micro4>
Releases        | <https://github.com/DiamondLightSource/fastcs-wpi-micro4/releases>

This is where you should put some images or code snippets that illustrate
some relevant examples. If it is a library then you might put some
introductory code here:

```python
from fastcs_wpi_micro4 import __version__

print(f"Hello fastcs_wpi_micro4 {__version__}")
```

The IOC supports two versions of the Micro4 pump, each with its own command:

```
# older pump: RS-232 through a terminal server
fastcs-wpi-micro4 serial-ioc me18x-ea-spump-01:serial --ip 192.168.1.6 --port 7004

# newer pump: USB serial
fastcs-wpi-micro4 usb-ioc me18x-ea-spump-01:usb --device /dev/ttyUSB0
```

To run them in a container with podman, see
[Run the IOC in a container](https://diamondlightsource.github.io/fastcs-wpi-micro4/main/how-to/run-container.html).

<!-- README only content. Anything below this line won't be included in index.md -->

See https://diamondlightsource.github.io/fastcs-wpi-micro4 for more detailed documentation.
