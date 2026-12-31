# SeaTraffic v3.6 — Installation and upgrades

**Independent companions:** [SeaTraffic Studio](https://github.com/kartingkid/SeaTraffic-Studio) and [XP Ship Studio](https://github.com/kartingkid/XP-Ship-Studio) are downloaded from their own public repositories. They are not bundled in the active SeaTraffic-XP12 Code ZIP.

**Current release: SeaTraffic and Studio v3.6.** Fifteen categories; matching optional Little Xpconnect 1.4.5-r2. See the [sailing supplement](SeaTraffic-v3.6-Sailing-Vessel-Supplement.pdf) and the [15-category map key](SeaTraffic-v3.6-Map-Symbols.png). Back up personal data before upgrading.

SeaTraffic is the X-Plane 12 runtime plugin. The v3.5.1 release was a distribution-only update; the accepted runtime remains v3.5.

## Requirements

- X-Plane 12 on Linux x86-64.
- glibc 2.38 or later and `libGL.so.1`.
- Permission to install into `X-Plane 12/Resources/plugins/`.

Debian 13, AMD graphics and Vulkan were the tested environment. Other platforms are unverified. Some inherited routes may reference separately installed OpenSceneryX models. The prebuilt runtime does not require Python, Studio, Little Navmap, Qt or a compiler.

## Standard installation

1. Close X-Plane.
2. Back up any existing SeaTraffic folder outside `Resources/plugins/`.
3. Download the [Linux runtime ZIP](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.6/SeaTraffic-v3.6-Linux-x86_64.zip). Alternatively use the current [repository Code ZIP](https://github.com/kartingkid/SeaTraffic-XP12/archive/refs/heads/master.zip) and extract only its `SeaTraffic/` directory. The developer source archive is not a ready-to-install runtime.
4. Copy the full supplied SeaTraffic folder to `X-Plane 12/Resources/plugins/`.
5. Check for `64/lin.xpl` directly within that folder. Start X-Plane near a covered marine route.

### Installed layout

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
            │   └── vessel_types.png
            ├── Documentation/
            ├── Licences/
            ├── routes.txt
            ├── ships.csv
            ├── route_assignments.csv
            ├── route_settings.csv
            ├── route_terminals.csv
            ├── vessel_smoke.csv
            ├── visibility.conf
            └── Supplied legacy OBJ/DDS models and generic wake resources
```

This tree groups the many legacy models, their textures and generic OBJ/PNG wake files held directly in the plugin root. Keep those files in place as well as the subdirectories. Do not flatten the `ships/` directory.

## Updating a personalised installation

Close X-Plane and any companion application first. Back up the complete plugin and any personal Studio workspace separately. If replacing a binary, install the compatible shared map icon atlas with it. Preserve the working route database, matching CSV configuration files, vessel catalogue, model and texture paths, custom lighting/wakes, smoke resources and visibility settings. Do not copy default data over a personal configuration just to update the executable.

Older or substantially different installations may need a clean runtime baseline followed by migration of compatible data using [SeaTraffic Studio](https://github.com/kartingkid/SeaTraffic-Studio). Do not remove a PNG simply because its filename resembles a retired map icon; an OBJ8 model may reference it.

## Optional regional configurations

The published default route collection is Worldwide, with an alternative Great Britain collection. The [regional package](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/v3.5.1/SeaTraffic-Regions-v3.3.1.zip) is optional. Follow the instructions supplied with the selected regional package. Keep the route database and its matching route settings, assignments and terminals together with the compatible catalogue and smoke configuration. The region package does not replace model or smoke resources. Back up the existing configuration; never mix incompatible data from different regions or releases. For a personalised fleet, use Studio's regional manager and deployment validation instead of overwriting the files manually.

## Optional Little Navmap

The [SeaTraffic-compatible Little Xpconnect 1.4.5-r2](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r2) is installed separately. See [Little Navmap setup](LITTLENAVMAP_SETUP.md). Standard SeaTraffic does not require it.

## Troubleshooting

| Symptom | Check |
|---|---|
| Plugin fails to load | Binary location, Linux architecture, library dependencies and X-Plane Log.txt |
| No vessels | Route coverage, simulator conditions, referenced models and the SeaTraffic plugin menu |
| Missing wakes or smoke | Menu switches, vessel movement, catalogue settings and complete resource paths |
| Missing map symbols | Shared map atlas and compatible plugin binary |
| No Little Navmap vessels | Optional compatible connector and traffic display settings |

See the [runtime user guide](USER_GUIDE.md) for normal operation. Source compilation and advanced development are documented in the [SeaTraffic project documentation](https://github.com/kartingkid/SeaTraffic-XP12/tree/master/Documentation).
