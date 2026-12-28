# SeaTraffic for X-Plane 12 — Linux

Animated ships, ferries and other marine traffic for X-Plane 12.

SeaTraffic is a community-maintained continuation of
[Jonathan Harris (Marginal)'s original SeaTraffic](https://github.com/Marginal/SeaTraffic).

It displays vessels following predefined routes and is not a live
AIS tracking service.

## Current version

**SeaTraffic v3.5 is the accepted runtime version.**

**v3.5.1 is a distribution-only update.** The accepted SeaTraffic
and Route Studio programs remain at v3.5; their functionality
is unchanged.

The independently maintained optional Little Xpconnect connector
is at version 1.4.5-r1.

## Download SeaTraffic

### [Download SeaTraffic v3.5.1 for Linux (x86-64)][plugin]

This is the complete, ready-to-install standalone plugin.

It includes the compiled runtime, supplied legacy/default vessel
assets, route configuration, textures, wakes, smoke effects,
map icons and runtime documentation.

Studio, Python, Little Navmap and compilers are not required.

## Installation options

### Standard installation

Install SeaTraffic only to experience animated marine traffic
using the supplied vessels and route configuration.

No additional applications are necessary.

### Customised installation

The optional companion applications allow users to configure
their own vessels, routes, schedules and visual effects.

Each customised installation can have different vessel assets,
route assignments and runtime settings.

- **SeaTraffic delivers:** operates vessels in X-Plane.
- **SeaTraffic Studio configures:** manages vessels and routes.
- **XP Ship Studio prepares:** converts supported vessel models.
- **Little Xpconnect connects:** supplies vessel information to
  Little Navmap.

## Available downloads

| Package | Purpose |
| --- | --- |
| [SeaTraffic v3.5.1 — Linux plugin][plugin] | Required standalone runtime |
| [SeaTraffic Route Studio v3.5][studio] | Optional vessel and route configuration |
| [XP Ship Studio — converter source][converter] | Optional vessel conversion |
| [Little Xpconnect 1.4.5-r1][connector] | Optional Little Navmap integration |
| [SeaTraffic Regions v3.3.1][regions] | Optional regional configurations |
| [Complete documentation][documentation] | User and technical guides |

Individual packages are available from the
[v3.5.1 release page][release].

The optional connector has its own
[independent release page][connector-release].

The repository Code ZIP also contains the current public
distribution, including its companion application folders.

For a standard installation, only the Linux plugin ZIP is needed.

## Quick installation

1. Close X-Plane.
2. Download and extract the Linux plugin ZIP.
3. Copy the complete extracted SeaTraffic folder into:

   X-Plane 12/Resources/plugins/

4. Check that the installation has the following structure:

   ```text
   X-Plane 12/
   └── Resources/
       └── plugins/
           └── SeaTraffic/
               ├── 64/
               │   └── lin.xpl
               ├── ships/
               ├── smoke/
               ├── map_icons/
               ├── Documentation/
               ├── routes.txt
               ├── ships.csv
               └── visibility.conf
   ```

5. Start X-Plane near a covered route.
6. Check Plugins → SeaTraffic.

Keep all supplied models, textures, wakes, smoke assets and map
icons in their original locations.

See the [detailed installation guide](Documentation/INSTALLATION.md).

## Upgrading an existing installation

Back up your existing SeaTraffic plugin and any personal Studio
workspace before upgrading.

Do not overwrite your customised vessel catalogue, routes,
assignments, settings or imported vessel assets with the default
distribution files.

The supplied legacy vessel assets are retained for standalone
operation and backward compatibility.

Studio-managed vessels use the following directory structure:

    SeaTraffic/ships/<category>/<vessel ID>/

Personal vessel imports and customised runtime configurations
are not required by the standalone distribution.

## Main features

- Support for 14 vessel categories.
- Smooth acceleration, deceleration and rounded intermediate turns.
- Ferry docking, terminal dwell and alignment.
- Configurable vessel lighting, wakes and animated funnel smoke.
- Daily, weekly and seasonal scheduling.
- Vessel collision avoidance, passing and berth management.
- Persistent route and vessel catalogue identifiers.
- Configurable visibility and tracking ranges.
- Shared heading-aware X-Plane map icons.
- Resume movement following plugin disable/enable.
- Optional Studio vessel registration, assignment and deployment.
- Optional Little Navmap vessel integration.

## Optional SeaTraffic Studio

SeaTraffic Studio is a separate Python application used to
configure vessels, routes, schedules, lighting, wakes, smoke
and deployment.

It is not an X-Plane plugin.

Use the [Studio download][studio] or the Studio folder in the
current repository distribution.

See [Studio instructions](Studio/README.md).

## Optional XP Ship Studio

XP Ship Studio converts supported static FSX MDLX vessel models
into X-Plane OBJ8 assets for import into SeaTraffic Studio.

It is not required when importing an existing compatible OBJ8
vessel.

Use the [converter download][converter].

See the
[companion guide](Documentation/XP-Ship-Studio-Companion-Guide.md).

Only use assets that you have the right to convert and distribute.

## Optional Little Navmap integration

The SeaTraffic-compatible Little Xpconnect connector is maintained
independently from the SeaTraffic runtime.

The accepted version is **1.4.5-r1**, tested with standard Little
Navmap and Little Navconnect 3.2.5, including all 14 vessel
categories.

[Download SeaTraffic Little Xpconnect 1.4.5-r1][connector].

See the
[Little Navmap setup guide](Documentation/LITTLENAVMAP_SETUP.md).

The current repository includes the updated optional connector.
The original v3.5.1 release assets remain unchanged.

Do not replace the SeaTraffic-compatible connector with the
standard unmodified connector if SeaTraffic vessel display is
required.

## Compatibility

The Linux runtime has been tested on:

- Debian 13 x86-64.
- X-Plane 12.
- AMD graphics with Vulkan.

The supplied binary requires glibc 2.38 or later and the
applicable OpenGL runtime libraries, including libGL.so.1.

Other Linux configurations, Windows, macOS and X-Plane 11
have not been validated by this release.

Meeting the minimum library requirements does not guarantee
compatibility.

## Repository structure

```text
SeaTraffic-XP12/
├── SeaTraffic/          Standalone installable plugin
├── Documentation/       Complete project documentation
├── src/                 SeaTraffic C source
├── SDK/                 X-Plane SDK
├── Artwork/             Editable published artwork
├── tools/               Development utilities
├── Licences/            Licensing and provenance records
├── Legacy/              Inherited upstream material
├── Little Xpconnect/    Optional connector
├── SeaTraffic-Regions/  Regional configurations
├── Studio/              Optional Route Studio
├── XP-Ship-Studio/      Optional vessel converter
├── Makefile
├── buildroutes.py
├── RELEASE_NOTES.md
├── LICENSE.md
├── LICENSING.md
├── ATTRIBUTION.md
├── THIRD_PARTY_NOTICES.md
└── README.md
```

The SeaTraffic folder contains the files required for standalone
operation. Its Documentation folder contains plugin-specific
documentation.

The main Documentation folder contains the broader user,
technical, developer and companion application documentation.

## Manuals and help

[Browse all documentation](Documentation/README.md).

| Guide | Document |
| --- | --- |
| Installation | [Installation guide](Documentation/INSTALLATION.md) |
| User guide | [User guide](Documentation/USER_GUIDE.md) |
| User and technical manual | [Edition 3 PDF](Documentation/SeaTraffic-User-and-Technical-Manual-Edition-3.pdf) |
| Vessel integration | [v3.5 supplement](Documentation/SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf) |
| Map symbols | [Illustrated symbol key](Documentation/SeaTraffic-v3.5-Map-Symbols.png) |
| Collision avoidance | [v3.4 supplement](Documentation/SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf) |
| Smoke and fleet | [v3.3 supplement](Documentation/SeaTraffic-v3.3-Smoke-and-Fleet-Supplement.pdf) |
| Scheduling | [v3.2 supplement](Documentation/SeaTraffic-v3.2-Scheduling-Supplement.pdf) |

Existing supplements remain applicable where their information
has not been incorporated into a newer manual.

## Source code and release verification

- [SeaTraffic plugin source archive][source]
- [Linux build instructions](Documentation/BUILD_LINUX.md)
- [SeaTraffic release checksums][checksums]
- [Little Xpconnect corresponding source][connector-source]
- [Little Xpconnect checksums][connector-checksums]
- [Release notes and history](RELEASE_NOTES.md)
- [All previous releases][all-releases]

Use the versioned release archives when an exact published
production distribution is required.

## Licensing and attribution

See the following documents:

- [Software licence](LICENSE.md)
- [Licensing information](LICENSING.md)
- [Attribution](ATTRIBUTION.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

Personal imported vessel assets remain subject to their
respective licensing terms.

No endorsement by Laminar Research or the original developers
is implied.

[plugin]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-v3.5.1-Linux-x86_64.zip
[studio]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-Studio-v3.5.1.zip
[converter]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/XP-Ship-Studio-v3.5-Source.zip
[regions]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-Regions-v3.3.1.zip
[documentation]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-v3.5.1-Documentation.zip
[release]: https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/v3.5.1
[source]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-v3.5.1-Source.tar.gz
[checksums]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SHA256SUMS
[connector]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SeaTraffic-LittleXpconnect-1.4.5-r1-Linux-x86_64.zip
[connector-release]: https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1
[connector-source]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SeaTraffic-LittleXpconnect-1.4.5-r1-Source.tar.gz
[connector-checksums]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SHA256SUMS.txt
[all-releases]: https://github.com/kartingkid/SeaTraffic-XP12/releases
