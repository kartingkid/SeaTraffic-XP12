# SeaTraffic v3.0 — X-Plane 12 for Linux

SeaTraffic adds animated marine traffic to X-Plane along predefined routes. This community-maintained continuation of [Jonathan Harris (Marginal)'s SeaTraffic](https://github.com/Marginal/SeaTraffic) improves stability, vessel movement, ferry docking and wakes. It is not a live AIS service.

## Start flying

Install the complete Linux runtime, choose Worldwide or Great Britain configuration, and start X-Plane near a covered route. Studio, Python and compilers are not required. See [Installation](INSTALLATION.md).

## Features

- Smooth acceleration, deceleration, rounded intermediate turns and configurable terminal dwell and alignment.
- Persistent route and vessel catalogue IDs, route settings and vessel assignment pools.
- Generic and individual vessel wakes; in-flight Show wakes control.
- Resume movement after disable/enable within a session.
- Optional SeaTraffic Studio for editing, previewing and deploying regional configurations.
- Optional modified Little Xpconnect integration, separately distributed if cleared.

## Compatibility

Tested on Debian 13 x86-64, X-Plane 12, AMD/Vulkan. The prebuilt binary requires glibc 2.38 or later and libGL.so.1. Other Linux distributions, Windows, macOS and X-Plane 11 are not validated. Minimum library requirements do not guarantee compatibility.

## Documentation

[Installation](INSTALLATION.md) · [User guide](USER_GUIDE.md) · [Build](BUILD_LINUX.md) · [Little Navmap](LITTLENAVMAP_SETUP.md) · [Changelog](CHANGELOG.md) · [Development](DEVELOPMENT.md) · [Attribution](ATTRIBUTION.md) · [Licence](LICENSE.md)

## Release status

Private production candidate; public package acceptance and artwork clearance pending. The optional modified Little Xpconnect connector is not included in the initial runtime package. No endorsement by the original developers or Laminar Research is implied.
