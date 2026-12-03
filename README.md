# SeaTraffic v3.0 — X-Plane 12 for Linux

SeaTraffic adds animated marine traffic to X-Plane
along predefined shipping and ferry routes.

This community-maintained continuation of
[Jonathan Harris (Marginal)'s SeaTraffic](https://github.com/Marginal/SeaTraffic)
improves stability, vessel movement, ferry docking,
wakes and regional configuration management.

SeaTraffic is not a live AIS service.

## Download and start flying

Download SeaTraffic v3.0 from the
[GitHub Releases page](https://github.com/kartingkid/SeaTraffic-XP12/releases).

| Download | Purpose |
| --- | --- |
| SeaTraffic-v3.0-Linux-x86_64.zip | Ready-to-install Linux plugin |
| SeaTraffic-v3.0-Source.tar.gz | Plugin source and build resources |
| SeaTraffic-Studio-v3.0.zip | Optional configuration application |
| SeaTraffic-Regions-v3.0.zip | Worldwide and Great Britain configurations |
| SHA256SUMS | Download integrity verification |

For most users, only the Linux runtime is required.

Extract the runtime archive into the X-Plane
Resources/plugins directory, following the
[installation instructions](INSTALLATION.md).

The runtime includes a Worldwide route database
and a generic vessel fleet.

Studio, Python and compilers are not required
to fly with the prebuilt plugin.

## Features

- Smooth vessel acceleration and deceleration.
- Rounded intermediate waypoint turns.
- Configurable ferry terminal dwell and alignment.
- Persistent route and vessel catalogue identifiers.
- Configurable route settings and vessel assignments.
- Generic and individual vessel wakes.
- In-flight wake visibility control.
- Resume movement after disable/enable within a session.
- Optional SeaTraffic Studio for advanced configuration.

## SeaTraffic Studio

SeaTraffic Studio is an independent, optional
configuration application.

It supports:

- Regional route database management.
- Geographical route browsing.
- Interactive waypoint editing.
- Ferry terminal configuration.
- Route simulation and preview.
- Vessel catalogue and assignment management.
- Generic vessel generation.
- Explicit deployment, backups and restoration.

Studio does not change the installed plugin
until the user explicitly deploys a configuration.

See the [Studio documentation](Studio/README.md).

## Compatibility

SeaTraffic v3.0 has been tested on:

- Debian 13 x86-64.
- X-Plane 12.
- AMD graphics hardware using Vulkan.

The prebuilt Linux binary requires glibc 2.38
or later and libGL.so.1.

Other Linux distributions, Windows, macOS
and X-Plane 11 have not been validated.

Meeting the minimum library requirements
does not guarantee compatibility.

The optional modified Little Xpconnect connector
is not included in this release.

## Building from source

Developers may build the Linux plugin using
the supplied source and X-Plane SDK.

No particular personal workstation directory
structure, editor or Python environment manager
is required.

See [Linux build instructions](BUILD_LINUX.md).

## Documentation

- [Installation](INSTALLATION.md)
- [User guide](USER_GUIDE.md)
- [Linux build instructions](BUILD_LINUX.md)
- [Little Navmap information](LITTLENAVMAP_SETUP.md)
- [Changelog](CHANGELOG.md)
- [Development](DEVELOPMENT.md)
- [v3.0 development notes](V3.0-DEVELOPMENT-NOTES.md)
- [Contributing](CONTRIBUTING.md)
- [SeaTraffic Studio](Studio/README.md)

## Attribution and licensing

Original SeaTraffic by Jonathan Harris (Marginal).

SeaTraffic v3.0 continuation maintained by kartingkid.

The original upstream history and documentation
have been preserved.

- [Original upstream project](https://github.com/Marginal/SeaTraffic)
- [Original documentation](Legacy/SeaTraffic-ReadMe.html)
- [Contributor attribution](ATTRIBUTION.md)
- [Software licence](LICENSE.md)
- [Licensing information](LICENSING.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

Original v3.0 artwork is licensed under CC BY-SA 4.0.
Inherited artwork retains its applicable original
licensing terms and contributor acknowledgements.

Route data copyright OpenStreetMap contributors,
distributed under the Open Database Licence.

## Project status

SeaTraffic v3.0 is a community-maintained
production continuation for X-Plane 12 on Linux.

No endorsement by the original developers
or Laminar Research is implied.

Please use GitHub Issues to report reproducible
problems or suggest improvements.
