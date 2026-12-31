# SeaTraffic v3.6 — Runtime user guide

**Independent companions:** [SeaTraffic Studio](https://github.com/kartingkid/SeaTraffic-Studio) and [XP Ship Studio](https://github.com/kartingkid/XP-Ship-Studio) are downloaded from their own public repositories. They are not bundled in the active SeaTraffic-XP12 Code ZIP.

**Current release: SeaTraffic and Studio v3.6.** Fifteen categories; matching optional Little Xpconnect 1.4.5-r2. See the [sailing supplement](SeaTraffic-v3.6-Sailing-Vessel-Supplement.pdf) and the [15-category map key](SeaTraffic-v3.6-Map-Symbols.png). Back up personal data before upgrading.

SeaTraffic displays animated marine traffic on predefined routes in X-Plane 12. It is not live AIS and does not require a route editor to operate.

## Start flying

Install the complete [SeaTraffic runtime](INSTALLATION.md), start X-Plane near a supplied route and look for moving ships and ferries. The **Plugins → SeaTraffic** menu and X-Plane Plugin Admin provide runtime controls. Traffic depends on the route coverage, available models, simulator time and configured tracking or rendering distance.

## Vessel appearance and movement

SeaTraffic supports fifteen vessel types, rounded turns, acceleration and deceleration, configured ferry docking and terminal waits, automatic passing/speed adjustment and berth occupancy. Movement follows the supplied route geometry and configuration; it is not a guarantee of exact real-world vessel movements.

Use the SeaTraffic menu to control wakes, smoke and labels independently:

- **Wakes:** generic and per-vessel wakes respond to vessel movement and settings.
- **Smoke:** new emissions depend on movement and configured funnels. Fully berthed vessels do not produce new smoke; intensity and visibility can be adjusted using available settings.
- **Labels:** runtime ST-series identifiers are distinct from persistent catalogue IDs.

Disabling and re-enabling the plugin within a simulator session can resume saved vessel positions; persistence across simulator restarts is not promised. Legacy routes may operate continuously. Configured timetables and seasonal availability depend on simulator time.

## X-Plane map

[View the vessel category symbol key](SeaTraffic-v3.5-Map-Symbols.png). Shared category icons rotate with heading and remain approximately constant in screen size as the map zoom changes. The compatible optional Little Navmap integration uses its own boat symbols; see [Little Navmap setup](LITTLENAVMAP_SETUP.md).

## Visibility and performance

The previously published default visibility configuration is 20 km rendering and 75 km tracking. Actual display coverage and load depend on simulator conditions, settings and the active traffic. Use the SeaTraffic controls provided by the installed version and reduce unnecessary visual effects if needed. Personal visibility settings may differ.

## Optional customisation

You do not need to edit the supplied configuration to use SeaTraffic. For your own route and vessel catalogue, use the independently maintained [SeaTraffic Studio](https://github.com/kartingkid/SeaTraffic-Studio) and its user guide. [XP Ship Studio](https://github.com/kartingkid/XP-Ship-Studio) is an optional converter for suitable FSX MDLX models. Those applications have separate installation and configuration manuals.

For region installation and safe upgrades, see [Installation and upgrading](INSTALLATION.md). Never overwrite personal route or model resources without a verified backup.

## Reporting a problem

Provide the simulator version, OS, installed release, route or area, symptom and relevant redacted X-Plane Log.txt excerpts. Confirm the plugin binary and resources are installed together. Remove personal information and credentials before sharing logs.

For source code, development documentation and release history see the [SeaTraffic project](https://github.com/kartingkid/SeaTraffic-XP12).
