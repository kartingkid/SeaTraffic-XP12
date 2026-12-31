# SeaTraffic for X-Plane 12 — Linux

Moving maritime traffic along configurable routes in X-Plane 12. Studio configures; SeaTraffic delivers.

## SeaTraffic v3.6

This release extends the fleet to **15 vessel categories**, adding sailing vessels with a separate map icon, narrower stern trail and softer ripples. Studio supports the new category, and the optional XP Ship Studio companion handles extended BMP textures and oversized texture atlases.

| Download | Purpose |
| --- | --- |
| [SeaTraffic v3.6 — Linux x86-64](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.6/SeaTraffic-v3.6-Linux-x86_64.zip) | Required X-Plane runtime |
| [SeaTraffic Studio v3.6 — independent repository](https://github.com/kartingkid/SeaTraffic-Studio) | Optional configuration, import and deployment |
| [Little Xpconnect 1.4.5-r2](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r2) | Optional Little Navmap integration; independent binary and corresponding source release |
| [XP Ship Studio v3.6 — independent repository](https://github.com/kartingkid/XP-Ship-Studio) | Optional static FSX MDLX to OBJ8 converter |
| [Regions v3.3.1](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.6/SeaTraffic-Regions-v3.3.1.zip) | Previously published optional regional configurations |
| [Documentation](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.6/SeaTraffic-v3.6-Documentation.zip) | Manuals, installation, current supplement and map key |
| [Runtime source](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.6/SeaTraffic-v3.6-Source.tar.gz) | Developers and source rebuilds |

[Release page](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/v3.6) · [SHA-256 checksums](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.6/SHA256SUMS) · [Release notes](RELEASE_NOTES.md)

## Install

1. Close X-Plane. Back up any existing plugin and Studio configuration outside the live installation.
2. Extract the Linux runtime ZIP. Copy the complete `SeaTraffic` folder to `X-Plane 12/Resources/plugins/`.
3. Verify `SeaTraffic/64/lin.xpl` and `SeaTraffic/map_icons/vessel_types.png` are present. Replace the new binary and atlas together. Preserve your personal routes, registered vessels, assignments, settings, lighting and resources when upgrading.
4. Start X-Plane near a covered route and verify SeaTraffic in Plugin Admin.

Linux x86-64 build, tested on Debian 13 and X-Plane 12. Requires glibc 2.38 or newer and applicable shared libraries. Other operating systems and X-Plane 11 are not validated. System requirements and upgrade detail: [installation](Documentation/INSTALLATION.md).

## Optional companion applications

- **Studio:** standalone Python/Tk application. Read the [independent Studio repository instructions](https://github.com/kartingkid/SeaTraffic-Studio). On a fresh installation the packaged defaults initialise the workspace and regions. Existing workspaces are preserved.
- **Little Navmap:** install the separate SeaTraffic-modified [connector](Little%20Xpconnect/README.md) if desired. See [setup](Documentation/LITTLENAVMAP_SETUP.md).
- **XP Ship Studio:** independent MIT-licensed [converter](https://github.com/kartingkid/XP-Ship-Studio). Convert only models you have permission to use and inspect the final OBJ8.

No sailing model or private route is included. The previous sample fleet and regional files remain available.

## Documentation

- [v3.6 sailing vessel supplement](Documentation/SeaTraffic-v3.6-Sailing-Vessel-Supplement.pdf)
- [15-category map symbol key](Documentation/SeaTraffic-v3.6-Map-Symbols.png)
- [Documentation index](Documentation/README.md)
- [Installation and upgrades](Documentation/INSTALLATION.md)
- [User guide](Documentation/USER_GUIDE.md)
- [Linux build instructions](Documentation/BUILD_LINUX.md)

The Code archive contains the runtime, optional connector, documentation, regions and developer source. Studio and XP Ship Studio are maintained in their independent public repositories; download them there using Code → Download ZIP. Historical SeaTraffic releases remain unchanged.

## Licences and attribution

See [licence](LICENSE.md), [licensing](LICENSING.md), [attribution](ATTRIBUTION.md) and [third-party notices](THIRD_PARTY_NOTICES.md). Little Xpconnect and aTools retain their applicable upstream licences; the independent connector release provides corresponding source and build materials.
