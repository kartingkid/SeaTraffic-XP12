# SeaTraffic for X-Plane 12 — Linux

Add moving ships, ferries and other maritime traffic to X-Plane 12 on predefined routes.

## Download SeaTraffic v3.5

**New to SeaTraffic? You only need the Linux plugin download to get started.** Studio, Little Xpconnect and XP Ship Studio are optional.

### [Download SeaTraffic v3.5 for Linux (x86-64)](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-v3.5-Linux-x86_64.zip)

This is the ready-to-install plugin, including the compiled binary, sample vessel models, routes, textures, wakes and map icons. No Python or compilation is needed for the plugin.

**Do not use the green Code → Download ZIP button to install SeaTraffic.** That downloads the GitHub source repository, not the ready-to-install plugin or its separately packaged companion applications.

All downloadable packages are in the **Assets** section at the bottom of the [v3.5 release page](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/v3.5). Expand the assets list if necessary. The direct links below take you straight to the appropriate file.

## Which downloads do I need?

| Application or package | What it does | When to download |
| --- | --- | --- |
| [SeaTraffic v3.5 — Linux plugin](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-v3.5-Linux-x86_64.zip) | Displays and operates vessels in X-Plane 12 | **Required** for SeaTraffic in X-Plane |
| [SeaTraffic Route Studio v3.5](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-Studio-v3.5.zip) | Configures routes, vessels, schedules, lighting, wakes and deployment | Optional — for customising SeaTraffic |
| [SeaTraffic Little Xpconnect v3.5 — Linux](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-LittleXpconnect-v3.5-Linux-x86_64.zip) | Displays SeaTraffic vessels in Little Navmap (all 14 types) | Optional — if you use Little Navmap |
| [XP Ship Studio — converter source](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/XP-Ship-Studio-v3.5-Source.zip) | Converts supported static FSX MDLX ships into X-Plane OBJ8 for import into Route Studio | Optional — only if you want to convert vessels |
| [Regions package v3.3.1](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-Regions-v3.3.1.zip) | Alternative matching regional configuration sets | Optional — the runtime already includes a default route configuration |

Download ZIP files individually. Extract each application into its own folder. Studio and XP Ship Studio are standalone Python applications, **not** X-Plane plugins.

## Quick installation

1. Close X-Plane. For an upgrade, back up your existing plugin and Studio workspace; read the [upgrade instructions](INSTALLATION.md) before replacing anything.
2. Extract the Linux plugin ZIP.
3. Copy the complete extracted `SeaTraffic` folder into `X-Plane 12/Resources/plugins/`.
4. Check the following path exists (avoid an extra nested SeaTraffic folder):

   ```text
   X-Plane 12/
   └── Resources/
       └── plugins/
           └── SeaTraffic/
               ├── 64/lin.xpl
               ├── ships/
               ├── map_icons/
               └── routes.txt
   ```

5. Start X-Plane near a covered route and check Plugins → SeaTraffic.

Keep the supplied models, textures, wakes and map atlas in their original locations. If upgrading an existing personalised installation, do not overwrite your private route, vessel, assignment or other configuration files with the sample data.

The supplied binary was tested on Debian 13 x86-64, X-Plane 12, AMD/Vulkan. It requires glibc 2.38 or newer and the applicable OpenGL runtime libraries. Windows, macOS, X-Plane 11 and other Linux configurations are not validated by this release.

## Repository layout — where are the program files?

The **Code** page is useful for browsing source and documentation. Use the release downloads above to install the tested packages.

```text
SeaTraffic-XP12/
├── SeaTraffic/                  Plugin resources and documentation
│   ├── ships/                   Supplied vessel assets
│   ├── map_icons/               Shared map symbol atlas
│   └── Documentation/           Manuals and guides
├── Studio/                      SeaTraffic Route Studio source
│   ├── seatraffic_gui.py         Start Route Studio
│   ├── requirements.txt
│   └── README.md
├── XP-Ship-Studio/               Optional FSX-to-OBJ8 converter source
│   ├── xp_ship_studio.py         Start XP Ship Studio
│   ├── seatraffic_export.py      Combined OBJ8 export
│   ├── requirements.txt
│   ├── README.md
│   ├── LICENSE.txt
│   └── THIRD-PARTY-NOTICES.txt
├── src/                         SeaTraffic plugin C source
├── SDK/                         X-Plane SDK headers and supporting files
├── Artwork/                     Published editable artwork
├── tools/                       Developer utilities
├── Licences/                    Distribution licensing references
├── Legacy/                      Historical material
├── Makefile                     Linux plugin build configuration
├── INSTALLATION.md               Installation and upgrade instructions
├── USER_GUIDE.md                 Operating guide
├── LITTLENAVMAP_SETUP.md          Little Navmap integration
└── README.md                     This page
```

- [Browse SeaTraffic runtime resources](SeaTraffic/) · [Plugin source](src/)
- [Browse Route Studio source](Studio/) · [Studio instructions](Studio/README.md)
- [Browse XP Ship Studio source](XP-Ship-Studio/) · [Converter instructions](XP-Ship-Studio/README.md)

The repository does not contain the compiled SeaTraffic runtime binary; download the Linux runtime ZIP. The converter folder contains the same six source-package files as the optional v3.5 converter ZIP; no FSX models, converted vessels or textures are included.

## Optional applications

**Route Studio:** extract its own ZIP, follow [Studio instructions](Studio/README.md), run the requirements installation in your chosen Python environment, and start `seatraffic_gui.py`. Use Studio to register, configure, assign and deploy your vessels and routes.

**XP Ship Studio:** extract the converter ZIP, keep both Python modules together, install the listed dependencies in a Python environment with Tkinter, and start `xp_ship_studio.py`. The converter supports selected static FSX MDLX models. Only use assets you have the right to convert and redistribute. Import compatible existing OBJ8 models directly into Route Studio without the converter. See the [companion guide](XP-Ship-Studio-Companion-Guide.md).

**Little Navmap:** install the matching optional SeaTraffic-compatible Little Xpconnect plugin as described in [Little Navmap setup](LITTLENAVMAP_SETUP.md). The XP12 map icon colours are specific to the X-Plane map; Little Navmap uses its own boat symbols.

## Manuals and help

| Guide | Download |
| --- | --- |
| User and technical manual | [Edition 3 PDF](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-User-and-Technical-Manual-Edition-3.pdf) |
| Vessel integration and XP12 map symbol key | [v3.5 supplement PDF](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf) |
| Collision avoidance, passing and berths | [v3.4 supplement PDF](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf) |
| Animated smoke and fleet | [v3.3 supplement PDF](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-v3.3-Smoke-and-Fleet-Supplement.pdf) |
| Scheduling | [v3.2 supplement PDF](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-v3.2-Scheduling-Supplement.pdf) |

[Installation](INSTALLATION.md) · [User guide](USER_GUIDE.md) · [Illustrated X-Plane map symbol key](SeaTraffic-v3.5-Map-Symbols.png) · [v3.5 release notes](V3.5-RELEASE-NOTES.md) · [Changelog](CHANGELOG.md)

## For developers and release verification

- [SeaTraffic v3.5 plugin source archive](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-v3.5-Source.tar.gz)
- [SeaTraffic Little Xpconnect v3.5 source archive](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SeaTraffic-LittleXpconnect-v3.5-Source.tar.gz)
- The Studio and XP Ship Studio downloads above contain their Python source.
- [SHA256SUMS — all twelve release download checksums](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5/SHA256SUMS)

Build instructions: [BUILD_LINUX.md](BUILD_LINUX.md). Use the versioned release archives for the exact tested distribution.

SeaTraffic is a community-maintained continuation of [Jonathan Harris (Marginal)'s SeaTraffic](https://github.com/Marginal/SeaTraffic). It is not a live AIS service. See [attribution](ATTRIBUTION.md), [licensing](LICENSING.md), [licence](LICENSE.md) and [third-party notices](THIRD_PARTY_NOTICES.md). The separate XP Ship Studio converter is distributed under its included MIT licence.
