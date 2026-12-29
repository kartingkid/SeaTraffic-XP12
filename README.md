# SeaTraffic for X-Plane 12 — Linux

Animated ships, ferries and other marine traffic following predefined routes in X-Plane 12. SeaTraffic is a community-maintained continuation of [Jonathan Harris (Marginal)'s original plugin](https://github.com/Marginal/SeaTraffic). It is not a live AIS tracking service.

**Accepted runtime: v3.5. Published runtime distribution: v3.5.1.**

The current repository has been reorganised for independent application maintenance. SeaTraffic v3.5 functionality and the published v3.5.1 release remain unchanged.

## Download and install

**[Download SeaTraffic v3.5.1 for Linux (x86-64)][plugin]**

The versioned ZIP is a ready-to-install runtime with the supplied vessels and routes, models and textures, wakes, smoke effects, map symbols and supporting files. Python, Studio, Little Navmap and compilers are not required to fly with SeaTraffic.

For the current repository's consolidated runtime documentation, use [Code → Download ZIP][code] and extract only the `SeaTraffic/` folder for a standard installation. The GitHub source tree also contains developer materials, optional connector and regional configurations; these do not need to be installed with the plugin. The original v3.5.1 release archives are retained as published and may contain the documentation of that distribution.

1. Close X-Plane.
2. Back up an existing SeaTraffic installation outside the X-Plane plugins folder before replacing it.
3. Extract the download and copy the entire `SeaTraffic/` folder into `X-Plane 12/Resources/plugins/`.
4. Confirm that `SeaTraffic/64/lin.xpl` exists directly under the plugin directory, without an extra nested SeaTraffic folder.
5. Start X-Plane near a covered route and use the **Plugins → SeaTraffic** menu.

[Read the installation guide](Documentation/INSTALLATION.md) · [Runtime user guide](Documentation/USER_GUIDE.md) · [Map symbol key](Documentation/SeaTraffic-v3.5-Map-Symbols.png)

### Compatibility

The tested environment is X-Plane 12 on Debian 13, Linux x86-64 with AMD graphics and Vulkan. The supplied Linux binary requires glibc 2.38 or later and applicable runtime libraries including `libGL.so.1`. Other Linux configurations, Windows, macOS and X-Plane 11 were not validated by this release. Some inherited routes reference separately installed OpenSceneryX models.

## Optional companion applications

**Install only what you need.** The companion applications are maintained independently; the current SeaTraffic repository does not bundle their Python source trees.

| Application | Purpose | Download |
|---|---|---|
| SeaTraffic Studio | Configure routes, regions, schedules, vessels, docking, lighting, wakes, smoke and deployment | [SeaTraffic-Studio repository][studio] |
| XP Ship Studio | Convert supported static FSX MDLX models to X-Plane OBJ8 and inspect/export them for Studio | [XP-Ship-Studio repository][converter] |
| Little Xpconnect 1.4.5-r1 | Provide marine traffic as well as aircraft information to Little Navmap | [Independent connector release][connector-release] |
| SeaTraffic Regions | Optional regional route and catalogue configurations | [SeaTraffic-Regions v3.3.1][regions] |

Studio and the converter have their own Python installation instructions and documentation. They are not X-Plane plugins. You do not need the converter if you already have compatible OBJ8 models.

- **SeaTraffic delivers:** the simulator runtime.
- **SeaTraffic Studio configures:** your own vessels, routes and settings.
- **XP Ship Studio prepares:** vessel models when conversion is required.
- **Little Xpconnect connects:** optional map telemetry.

For Little Navmap use the unmodified official Little Navmap and Little Navconnect applications. The SeaTraffic-compatible Little Xpconnect 1.4.5-r1 build, based on upstream 1.4.5 and aTools 4.2.5, was tested with LNM/LNC 3.2.5. Do not replace it with the stock connector if SeaTraffic vessel display is needed. [Setup and troubleshooting](Documentation/LITTLENAVMAP_SETUP.md).

## Runtime features

- Fourteen vessel categories and shared heading-aware map symbols.
- Smooth vessel movement, shaped turns, ferry docking and terminal dwell.
- Configured lighting, generic and individual vessel wakes and animated smoke.
- Continuous, scheduled and seasonal operation using the supplied route configuration.
- Collision avoidance, speed management and berth occupancy.
- Configurable rendering and tracking coverage.
- Optional read-only vessel telemetry for Little Navmap.

Traffic depends on available route coverage, assigned vessels and valid resources. Runtime ST-series tags are distinct from persistent catalogue identifiers.

## Upgrading or customising

Keep the supplied legacy model and texture paths intact. The default distribution is usable without Studio; user-specific imported vessels, routes and settings belong to each user's own installation. Studio-managed vessels may be organised under `SeaTraffic/ships/<category>/<vessel ID>/`.

If upgrading a customised installation, preserve its full route database, CSV sidecars, catalogue, models, textures, lighting, wakes, smoke and visibility settings. Do not overwrite personal assets with defaults. When updating the v3.5 binary, keep its shared `map_icons/vessel_types.png` atlas compatible.

Use the independent [Studio documentation][studio-docs] for editing, validation, deployment and recovery. Configurations may differ between users; supported configuration-only changes do not require a C rebuild.

## Repository and documentation

```text
SeaTraffic-XP12/
├── SeaTraffic/          Installable runtime
│   ├── Documentation/  Runtime instructions
│   └── Licences/       Runtime notices
├── Documentation/       Runtime, build and development guides
├── src/                 C source
├── SDK/                 X-Plane SDK
├── Artwork/             Published editable artwork
├── tools/               Development utilities
├── Licences/            Licensing and provenance
├── Legacy/              Inherited upstream material
├── Little Xpconnect/    Optional connector
├── SeaTraffic-Regions/  Optional regional configurations
├── Makefile
├── buildroutes.py
└── README.md
```

[Documentation index](Documentation/README.md) — runtime usage, Linux compilation, connector integration, development and independent companion manuals.

## Source code and historical releases

- [SeaTraffic published source archive][source]
- [Linux build instructions](Documentation/BUILD_LINUX.md)
- [Original v3.5.1 release checksums][checksums]
- [Little Xpconnect corresponding source][connector-source] and [checksums][connector-checksums]
- [Release notes and history](RELEASE_NOTES.md)
- [All releases][all-releases]

The earlier combined distributions and their individually versioned Studio, converter and documentation downloads remain available from the [v3.5.1 release][release] for historical recovery. Use the independent repositories above for current companion application downloads.

## Licensing and attribution

[Software licence](LICENSE.md) · [Licensing information](LICENSING.md) · [Attribution](ATTRIBUTION.md) · [Third-party notices](THIRD_PARTY_NOTICES.md).

Imported models, textures and route data retain applicable separate terms. Use and distribute only material for which you have permission. No endorsement by Laminar Research or the original developers is implied.

[plugin]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-v3.5.1-Linux-x86_64.zip
[code]: https://github.com/kartingkid/SeaTraffic-XP12/archive/refs/heads/master.zip
[studio]: https://github.com/kartingkid/SeaTraffic-Studio
[studio-docs]: https://github.com/kartingkid/SeaTraffic-Studio/tree/main/docs
[converter]: https://github.com/kartingkid/XP-Ship-Studio
[regions]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-Regions-v3.3.1.zip
[release]: https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/v3.5.1
[source]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-v3.5.1-Source.tar.gz
[checksums]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SHA256SUMS
[connector-release]: https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1
[connector-source]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SeaTraffic-LittleXpconnect-1.4.5-r1-Source.tar.gz
[connector-checksums]: https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SHA256SUMS.txt
[all-releases]: https://github.com/kartingkid/SeaTraffic-XP12/releases
