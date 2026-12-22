# Optional Little Navmap integration for SeaTraffic

## Current release: SeaTraffic v3.4

**Use the v3.4 plugin and Studio.** Read [SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf](SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf) and [V3.4-RELEASE-NOTES.md](V3.4-RELEASE-NOTES.md) for the current collision avoidance, tracking and diagnostic behaviour. The Edition 3 manual and earlier supplements remain available for unchanged features. The new public package includes 20 km rendering and 75 km tracking. Keep personal settings and configurations when upgrading; do not replace them with the supplied sample data unintentionally. Detailed collision diagnostics is off by default; automatic collision avoidance remains active. LittleXpconnect and Regions downloads retain their previous versions. The following earlier guide text is retained for other installation, operation and reference details; this section supersedes its older version and visibility guidance.


> **Status:** Documented from a working Debian 13 / X-Plane 12 configuration. SeaTraffic support requires a **modified Little Xpconnect**, not the unmodified upstream connector. A local installation package has passed testing in a separate simulator installation on the same workstation. Public corresponding source and dependency details remain to be supplied.

## What this adds

SeaTraffic simulates ships in X-Plane. The modified Little Xpconnect reads five custom **read-only float-array datarefs** from SeaTraffic and adds validated vessel entries to the traffic information sent to Little Navmap. This does **not** require SeaTraffic to occupy TCAS aircraft slots.

```text
SeaTraffic vessel simulation
    → seatraffic/ships/* datarefs
    → modified Little Xpconnect (BOAT traffic records)
    → Little Navmap moving map
```

This is optional: SeaTraffic ships and their wakes should operate in X-Plane without Little Navmap.

## Tested environment

| Component | Tested setup |
| --- | --- |
| Simulator | X-Plane 12 on Debian 13, Linux x86-64 |
| SeaTraffic | Local v3.0 development build with ship telemetry |
| Little Navmap | 3.0.18 |
| Little Navconnect | 3.0.17 (used during testing; not required for a same-computer direct connection) |
| Connector | Locally modified Little Xpconnect, Qt 6 / qmake6 release build |
| Connector installed path | `Resources/plugins/Little Xpconnect/64/lin.xpl` |

Other versions and operating systems have not been verified for this modified connector.

## Prerequisites

1. A working SeaTraffic plugin installed in `X-Plane 12/Resources/plugins/SeaTraffic/`.
2. Little Navmap installed outside the X-Plane plugin directory.
3. A **version-compatible SeaTraffic-enabled Little Xpconnect** build. The stock connector normally supports X-Plane aircraft traffic but does not necessarily include these custom SeaTraffic datarefs.
4. Little Navconnect **only if** your connection setup requires its network relay; it is not a requirement for Little Navmap and X-Plane running locally.

See [BUILD_LINUX.md](BUILD_LINUX.md) for developer build details. Use the matching custom package when publicly available; these steps document the tested local configuration.

## Install and connect

1. Close X-Plane. Back up the current `Little Xpconnect` plugin directory.
2. Install the matching stock Little Xpconnect from Little Navmap first if necessary, using its **Tools → Install Little Xpconnect in X-Plane Plugins** command. This creates the correct plugin layout, but **does not add SeaTraffic support**.
3. If you have built the verified custom connector for your Little Navmap version, install its shared library as `Little Xpconnect/64/lin.xpl`, preserving the plugin layout. Do not overwrite the connector while X-Plane is running.
4. Start X-Plane, confirm both SeaTraffic and Little Xpconnect load, and verify that vessels appear in the simulator.
5. Start Little Navmap and connect to X-Plane using its simulator connection dialog. For remote installations, configure Little Navconnect according to the upstream manual.
6. Enable AI/ship traffic fetching in Little Xpconnect and ensure traffic display is enabled in Little Navmap. SeaTraffic data is appended only when the client requests AI traffic.
7. Check moving vessels on the map. Vessels should appear as boat traffic, with labels such as `ST-001`.

## SeaTraffic telemetry interface

| Dataref | Meaning |
| --- | --- |
| `seatraffic/ships/latitude` | Latitude in degrees |
| `seatraffic/ships/longitude` | Longitude in degrees |
| `seatraffic/ships/heading_deg` | True heading in degrees |
| `seatraffic/ships/speed_mps` | Speed in metres per second |
| `seatraffic/ships/ship_kind` | Vessel type code |

The verified modified connector code:

- Resolves all five datarefs on each requested AI update, so SeaTraffic can be enabled after Little Xpconnect.
- Requires float-array datarefs and reads at most **256** vessel entries.
- Normalises negative headings (e.g. `-90°` becomes `270°`).
- Rejects invalid or out-of-range positions, headings, speeds and ship-kind values (accepted kind range: **1–10**).
- Converts speed to knots and classifies each valid vessel as `BOAT`.
- Assigns traffic object IDs from `100000 + array index` and display labels `ST-001`, `ST-002`, etc.
- Appends valid boats to the existing AI traffic collection, without replacing ordinary aircraft entries.

**Identifier limitation:** The `ST-xxx` labels are derived from the current telemetry-array index; they are **not persistent ship identities**. A ship's label may change when route assignments or array ordering change.

## Troubleshooting

**Ships visible in X-Plane but absent from Little Navmap:** Confirm the *modified* connector is installed, not a stock replacement. Verify SeaTraffic telemetry is available, AI traffic fetching is enabled, and the map is configured to display boat/AI traffic. Check X-Plane `Log.txt` for plugin load errors.

**Ship icons disappear or reappear at terminals:** During local testing, some ferry icons disappeared at terminals and later returned. The simulator ships remained present; map refresh/display behaviour was a factor. Check whether the ship is still visible in X-Plane before diagnosing SeaTraffic itself.

**Some directions are missing:** The modified connector normalises negative headings before validation. Ensure the heading normalisation change is present in the binary you installed.

**Connection fails or reports version incompatibility:** Confirm that Little Navmap and Little Xpconnect use compatible versions. Check for duplicate connector installations; inspect X-Plane `Log.txt` to see which binary loaded.

**Custom integration disappears after updating Little Navmap:** Its standard installer may restore the stock connector. Back up the working custom plugin and reinstall a compatible modified build only after confirming version compatibility.

## Verified local binary identity (23 November 2026)

```text
Modified source: littlexpconnect-master/src/xpconnect/xpconnect.cpp
SHA-256: 13694d2befc4001380f78b688149b09e0fcf9320f3a493fc0758f6c62cc6ccbf

Release build: build-littlexpconnect-release/liblittlexpconnect.so.1.0.0
Installed file: X-Plane 12/Resources/plugins/Little Xpconnect/64/lin.xpl
SHA-256 (both): f178ef2b6a3e44793a0796ff82b25f4d5ee2ebf2353e47dc57f8ab94302c5b0e
```

The binary hash match confirms that the installed connector is identical to the inspected local release binary; it does not prove reproducibility on another system.

## Attribution and publication

The inspected `littlexpconnect.pro` identifies **Alexander Barthel** and the **GNU GPL v3-or-later**. Preserve the relevant upstream licence and copyright notices when publishing modified source or binaries. Verify the exact upstream revision and any applicable atools and other dependency licences before distributing a combined release. A source patch against a named upstream revision is recommended.

## Upstream documentation

- [Little Navmap installation](https://www.littlenavmap.org/manuals/littlenavmap/release/latest/en/INSTALLATION.html)
- [Little Xpconnect installation and connection](https://www.littlenavmap.org/manuals/littlenavmap/release/latest/en/XPCONNECT.html)

## December 2026 acceptance update

The maintainer confirmed moving-map contacts during extended runtime and ferry docking tests with the existing modified connector. The SeaTraffic runtime candidate has changed; connector checksum above refers only to the previously verified connector. Public connector distribution remains subject to corresponding source and dependency review.
