# SeaTraffic v3.6 — Sailing vessel integration

31 December 2026

- Fifteen vessel categories throughout the runtime, Studio, route editor, catalogue, import, assignment and X-Plane map.
- New sailing category (`sail`, kind 15); all earlier IDs and icon pixels retained.
- Sailing defaults: approximately 7.8 knots and 30 m full length; registered vessel details and explicit route overrides may take precedence.
- Narrow individual sailing stern trail without the shared motor-propelled stern patches, with softer ripple timing. Existing wake controls and the other fourteen category paths are retained. Sailing funnel smoke is opt-in.
- Optional separately maintained Little Xpconnect 1.4.5-r2 supports kind 15. The upstream Little Xpconnect and aTools versions remain 1.4.5 and 4.2.5. Obtain the matching connector binary, corresponding source and checksums together.
- XP Ship Studio companion: extended FS70 DXT1/DXT3/DXT5 BMP texture decoding and automatic texture atlas fitting within 4096 × 4096, without modifying source textures.
- Fresh Studio installation initialises the approved default workspace, regions and lighting seeds; existing personal configurations are preserved.
- The previously published sample vessel resources and regional data are unchanged. No personal model or sailing route is included; a compatible sailing vessel must be supplied by the user.

## Upgrading

Back up personal data. Install the runtime binary **and** shared `map_icons/vessel_types.png` together. Update Studio code and documentation without overwriting its existing workspace. For Little Navmap use the matching optional r2 connector; it is released independently. See the sailing vessel supplement and the 15-category map key. The earlier Edition 3 manual and supplements remain applicable to unchanged and historical features.


---

# SeaTraffic — Release notes

## Repository separation — 29 December 2026

The current master branch is maintained as the standalone SeaTraffic runtime and source project. [SeaTraffic Studio](https://github.com/kartingkid/SeaTraffic-Studio) and [XP Ship Studio](https://github.com/kartingkid/XP-Ship-Studio) are maintained in independent repositories. The bundled Python directories and duplicate detailed companion manuals are retired from current master; the companion manuals and configuration guidance are maintained with those projects. The plugin executable, runtime configuration and assets are unchanged. The repository includes the standalone runtime and its concise documentation, optional connector and regional resources. No previous release tags or assets have been replaced, and the published v3.5.1 release is still the original distribution-only release.

## Supplementary connector update — 27 December 2026

[SeaTraffic Little Xpconnect 1.4.5-r1](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1) is the current optional independent Linux connector. Tested with Little Navmap and Little Navconnect 3.2.5. SeaTraffic and Route Studio remain v3.5; v3.5.1 remains the original distribution-only release. No previous release assets were changed. The current Code ZIP includes this updated connector.

## v3.5.1 — Distribution and documentation maintenance

- At the time of v3.5.1, the repository Code ZIP included the Linux runtime, Route Studio with its supplied workspace, XP Ship Studio, optional Little Xpconnect and region configurations. This historical combined distribution remains available from the v3.5.1 release; the current master is now separated.
- Installation and feature guides, the current manual and illustrated map key are grouped under Documentation.
- These consolidated release notes replace separate version-specific note files in the current distribution. Historical releases, tags and original release notes remain in the [release archive](https://github.com/kartingkid/SeaTraffic-XP12/releases).
- Separate downloads remain available for individual components.
- No simulation or Python program changes: the accepted v3.5 plugin, Studio and converter code, vessel resources, configurations and connector binaries are retained. Program version displays therefore remain v3.5 (the connector retains its own upstream version). The distribution version is v3.5.1.

## v3.5 — Vessel integration

- Fourteen vessel categories, including fishing, military, tug and work vessels, available in the catalogue, route assignments and map presentation.
- Standard colour-coded, heading-aligned category symbols on the XP12 map, approximately constant on-screen size as the map zoom changes; an illustrated symbol key in Help and the vessel integration supplement.
- Modified Little Xpconnect supports all fourteen categories.
- Improved import and registration, category selection, vessel name editing, full saved OBJ8 preview, enabled catalogue checks, assignment guidance and deployment workflow.
- Individual vessel wakes and longer side ripples extending along the stern wake; existing wake, smoke and lighting resources retained.
- Optional MIT-licensed XP Ship Studio companion source for FSX MDL to OBJ8 conversion, final OBJ8 inspection and export into the SeaTraffic workflow. Third-party FSX models and textures are not bundled.

## Earlier functionality retained

### v3.4 — Collision avoidance and tracking

- Vessel collision avoidance, passing on shared/opposing routes, speed management and berth occupancy.
- Configurable local visibility and tracking coverage, with optional traffic diagnostics.
- Studio controls and published collision-avoidance documentation.

### v3.3.1 — Maintenance

- Restored inherited Belfast route wake behaviour and retained v3.3 smoke and fleet functionality.

### v3.3 — Animated smoke and fleet

- Animated funnel smoke with speed-dependent behaviour, configurable visibility and smoke quality.
- Studio smoke editor and profiles, standard 18-vessel fleet and matching route/resource configuration.
- Edition 3 manual and integrated searchable Help.

### v3.2 — Timetables and seasonal operation

- Daily departure times, days of the week and seasonal schedules alongside inherited continuous services.
- Schedule editing and route deployment through Studio; handling of simulator time changes.

### v3.1 — Vessel lighting

- Vessel navigation and other lighting, lighting profiles, mirrored light placement and Studio lighting tools.

### v3.0 — X-Plane 12 foundation

- Linux XP12 runtime restored and developed with route configuration, vessel rendering, terminal navigation and berth positioning.
- SeaTraffic Route Studio graphical configuration and support for Little Navmap through the modified connector.

## Installation and compatibility

The prebuilt runtime targets Linux x86-64, glibc 2.38 or later; Debian 13 was the tested platform. Python applications require their own documented dependencies and Tk. The published default fleet and route configurations are supplied; privately imported models, textures, user workspaces and installation preferences are not part of the standard distribution.

Back up personal configuration before upgrading. Keep the plugin binary and shared map atlas together. Install program resources without overwriting private vessel or route data. See the documentation and licensing notices supplied with the distribution.

For the original detailed notes and downloads of any earlier version, use the historical release or its tag. They are retained, not duplicated in this current distribution.
