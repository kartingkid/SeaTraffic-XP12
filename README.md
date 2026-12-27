# SeaTraffic for X-Plane 12 — Linux

Add moving ships, ferries and other maritime traffic to X-Plane 12 on predefined routes.

## Download SeaTraffic v3.5.1

**v3.5.1 is a distribution-only update.** The accepted SeaTraffic and Route Studio programs remain at v3.5; their functionality is unchanged.

**New to SeaTraffic? You only need the Linux plugin download to get started.** Studio, Little Xpconnect and XP Ship Studio are optional.

### [Download SeaTraffic v3.5.1 for Linux (x86-64)](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-v3.5.1-Linux-x86_64.zip)

This is the ready-to-install plugin, including the compiled binary, sample vessel models, routes, textures, wakes and map icons. No Python or compilation is needed for the plugin.

**For the complete current distribution, select the green Code → Download ZIP button.** The ZIP contains the ready-to-install Linux plugin, optional companion applications, public sample resources, documentation and developer source. It does not include earlier release packages. Use the individual download links if you only need one component.

The original main application packages remain in the **Assets** section of the [v3.5.1 release page](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/v3.5.1). The current optional connector has its own [independent release page](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1). Expand the assets list if necessary. The direct links below take you to the appropriate current file.

## Updated optional Little Xpconnect — 1.4.5-r1

**Using Little Navmap?** [Download the current SeaTraffic-compatible Linux connector](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SeaTraffic-LittleXpconnect-1.4.5-r1-Linux-x86_64.zip). Tested with standard Little Navmap and Little Navconnect 3.2.5, including all 14 vessel categories. See [the separate connector release](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1) for corresponding source and checksums. This update does not change SeaTraffic v3.5, Route Studio v3.5 or the original v3.5.1 distribution assets. The current Code ZIP and [Little Xpconnect folder](Little%20Xpconnect/) contain the updated connector.

## Which downloads do I need?

| Application or package | What it does | When to download |
| --- | --- | --- |
| [SeaTraffic v3.5.1 — Linux plugin](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-v3.5.1-Linux-x86_64.zip) | Displays and operates vessels in X-Plane 12 | **Required** for SeaTraffic in X-Plane |
| [SeaTraffic Route Studio v3.5 (v3.5.1 distribution)](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-Studio-v3.5.1.zip) | Configures routes, vessels, schedules, lighting, wakes and deployment | Optional — for customising SeaTraffic |
| [SeaTraffic Little Xpconnect 1.4.5-r1 — Linux](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SeaTraffic-LittleXpconnect-1.4.5-r1-Linux-x86_64.zip) | Displays SeaTraffic vessels in Little Navmap (all 14 types) | Optional — if you use Little Navmap |
| [XP Ship Studio — converter source](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/XP-Ship-Studio-v3.5-Source.zip) | Converts supported static FSX MDLX ships into X-Plane OBJ8 for import into Route Studio | Optional — only if you want to convert vessels |
| [Regions package v3.3.1](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-Regions-v3.3.1.zip) | Alternative matching regional configuration sets | Optional — the runtime already includes a default route configuration |

Download ZIP files individually, or extract the complete Code ZIP. Each application is in its own folder. Studio and XP Ship Studio are standalone Python applications, **not** X-Plane plugins.

## Quick installation

1. Close X-Plane. For an upgrade, back up your existing plugin and Studio workspace; read the [upgrade instructions](Documentation/INSTALLATION.md) before replacing anything.
2. Extract the Linux plugin ZIP or the complete repository Code ZIP.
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

The **Code** page contains the complete current distribution, organised into application folders, documentation and developer source. The individual download links above provide the accepted components separately, including the independently updated connector. The original v3.5.1 release assets and release history are unchanged.

```text
SeaTraffic-XP12/
├── SeaTraffic/                  Ready-to-install Linux plugin
│   ├── 64/lin.xpl               Compiled runtime
│   ├── ships/                   Supplied vessel assets
│   ├── map_icons/               Shared map symbol atlas
│   └── Documentation/           Plugin guides supplied with the runtime
├── Studio/                      SeaTraffic Route Studio
│   ├── seatraffic_gui.py         Start Route Studio
│   ├── requirements.txt
│   ├── workspace/               Supplied public working data
│   ├── regions/                 Regional configuration
│   └── README.md
├── XP-Ship-Studio/               Optional FSX-to-OBJ8 converter source
│   ├── xp_ship_studio.py         Start XP Ship Studio
│   ├── seatraffic_export.py      Combined OBJ8 export
│   ├── requirements.txt
│   ├── README.md
│   ├── LICENSE.txt
│   └── THIRD-PARTY-NOTICES.txt
├── Little Xpconnect/            Optional current Linux connector 1.4.5-r1
├── SeaTraffic-Regions/          Regional configuration sets
├── Documentation/               Manuals, guides and map symbol key
├── src/                         SeaTraffic plugin C source
├── SDK/                         X-Plane SDK headers and supporting files
├── Artwork/                     Published editable artwork
├── tools/                       Developer utilities
├── Licences/                    Distribution licensing references
├── Legacy/                      Inherited upstream material
├── Makefile                     Linux plugin build configuration
├── buildroutes.py               Route-building utility
├── RELEASE_NOTES.md             Current release and consolidated history
├── LICENSE.md                   Software licence
├── LICENSING.md                 Licensing information
├── ATTRIBUTION.md               Acknowledgements
├── THIRD_PARTY_NOTICES.md        Third-party notices
└── README.md                    This page
```

- [Browse SeaTraffic runtime resources](SeaTraffic/) · [Plugin source](src/)
- [Browse Route Studio source](Studio/) · [Studio instructions](Studio/README.md)
- [Browse XP Ship Studio source](XP-Ship-Studio/) · [Converter instructions](XP-Ship-Studio/README.md)

The repository includes the compiled Linux runtime and the complete public Route Studio workspace. The converter folder contains the same six source-package files as the optional v3.5 converter ZIP; no FSX models, converted vessels or textures are included.

## Optional applications

**Route Studio:** extract its own ZIP or use the `Studio/` folder in the complete Code ZIP, follow [Studio instructions](Studio/README.md), run the requirements installation in your chosen Python environment, and start `seatraffic_gui.py`. Use Studio to register, configure, assign and deploy your vessels and routes.

**XP Ship Studio:** extract the converter ZIP or use the `XP-Ship-Studio/` folder in the complete Code ZIP, keep both Python modules together, install the listed dependencies in a Python environment with Tkinter, and start `xp_ship_studio.py`. The converter supports selected static FSX MDLX models. Only use assets you have the right to convert and redistribute. Import compatible existing OBJ8 models directly into Route Studio without the converter. See the [companion guide](Documentation/XP-Ship-Studio-Companion-Guide.md).

**Little Navmap:** use the [SeaTraffic Little Xpconnect 1.4.5-r1 connector](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1) with official Little Navmap and Little Navconnect 3.2.5. It is maintained independently: SeaTraffic and Route Studio do not need to change when the connector is updated. Follow [Little Navmap setup](Documentation/LITTLENAVMAP_SETUP.md). The XP12 map icon colours are specific to the X-Plane map; Little Navmap uses its own boat symbols.

## Manuals and help

[Browse all documentation](Documentation/README.md) or [download the complete documentation ZIP](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-v3.5.1-Documentation.zip).

| Guide | Open PDF |
| --- | --- |
| User and technical manual | [Edition 3 PDF](Documentation/SeaTraffic-User-and-Technical-Manual-Edition-3.pdf) |
| Vessel integration and XP12 map symbol key | [v3.5 supplement PDF](Documentation/SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf) |
| Collision avoidance, passing and berths | [v3.4 supplement PDF](Documentation/SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf) |
| Animated smoke and fleet | [v3.3 supplement PDF](Documentation/SeaTraffic-v3.3-Smoke-and-Fleet-Supplement.pdf) |
| Scheduling | [v3.2 supplement PDF](Documentation/SeaTraffic-v3.2-Scheduling-Supplement.pdf) |

[Installation](Documentation/INSTALLATION.md) · [User guide](Documentation/USER_GUIDE.md) · [Illustrated X-Plane map symbol key](Documentation/SeaTraffic-v3.5-Map-Symbols.png) · [Release notes — current and consolidated history](RELEASE_NOTES.md)

## For developers and release verification

- [SeaTraffic v3.5.1 plugin source archive](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-v3.5.1-Source.tar.gz)
- [SeaTraffic Little Xpconnect 1.4.5-r1 corresponding source archive](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SeaTraffic-LittleXpconnect-1.4.5-r1-Source.tar.gz)
- [Connector release checksums](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SHA256SUMS.txt)
- The Studio and XP Ship Studio downloads above contain their Python source.
- [SHA256SUMS — original v3.5.1 release download checksums](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SHA256SUMS)

Build instructions: [BUILD_LINUX.md](Documentation/BUILD_LINUX.md). Use the versioned release archives for the exact published distribution. Earlier versions remain available under [Releases](https://github.com/kartingkid/SeaTraffic-XP12/releases); you do not need them to install the current version.

SeaTraffic is a community-maintained continuation of [Jonathan Harris (Marginal)'s SeaTraffic](https://github.com/Marginal/SeaTraffic). It is not a live AIS service. See [attribution](ATTRIBUTION.md), [licensing](LICENSING.md), [licence](LICENSE.md) and [third-party notices](THIRD_PARTY_NOTICES.md). The separate XP Ship Studio converter is distributed under its included MIT licence.
