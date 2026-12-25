# Optional Little Navmap integration — SeaTraffic v3.5

SeaTraffic works independently of Little Navmap. The optional modified Little Xpconnect connector sends SeaTraffic vessels as BOAT contacts alongside ordinary AI traffic, without occupying TCAS aircraft slots. It is not a live AIS feed.

## Install and connect

The documented test environment is Debian 13 x86-64, X-Plane 12, Little Navmap 3.0.18 and (when using a network relay) Little Navconnect 3.0.17. The modified connector retains its upstream identity; v3.5 is the SeaTraffic distribution version, not a new upstream Little Xpconnect version. Its Linux binary requires GLIBC symbol versions up to 2.38; other library dependencies apply.

1. Close X-Plane. Back up the existing `Little Xpconnect` plugin directory outside Resources/plugins.
2. Extract `SeaTraffic-LittleXpconnect-v3.5-Linux-x86_64.zip` and install its `Little Xpconnect` directory in X-Plane's Resources/plugins. Keep only one connector installation. Confirm the binary is at `Little Xpconnect/64/lin.xpl`.
3. Start X-Plane with SeaTraffic v3.5 and confirm that both plugins load.
4. Start Little Navmap and connect to X-Plane using its simulator connection dialog. Use Little Navconnect only when the connection requires a network relay.
5. Enable fetching and displaying AI/boat traffic. Fly near an active SeaTraffic route. The updated connector accepts all fourteen vessel kinds, including fishing, military, tug and workboats.

Little Navmap controls its own map symbols. The coloured top-down symbols shown in the v3.5 vessel integration supplement and Studio Help are **X-Plane map** symbols, not Little Navmap icons.

## Telemetry and coverage

SeaTraffic exports eight read-only float-array datarefs. All share the same active telemetry ordering:

| Dataref (prefix `seatraffic/ships/`) | Meaning |
| --- | --- |
| latitude | Latitude in degrees |
| longitude | Longitude in degrees |
| heading_deg | True heading in degrees |
| speed_mps | Speed in metres per second |
| ship_kind | Vessel kind, 1–14 |
| runtime_id | Runtime vessel identifier |
| length_m | Length in metres |
| beam_m | Beam in metres |

The additional textual dataref `seatraffic/ships/identity` supplies tab-separated runtime ID, catalogue ID, vessel name and route name. Runtime IDs are not permanent catalogue identifiers. The configured catalogue IDs and route IDs are separate persistent identifiers.

The telemetry capacity is 256 vessels. The tracking and rendering radii, availability, schedule state and map refresh affect which contacts are visible. The public runtime defaults are 75 km tracking and 20 km rendering, independently configurable. The connector validates boat data, accepts kinds 1–14 and appends valid records to ordinary AI traffic. It does not replace the aircraft feed.

## Troubleshooting

- No boats: check that the SeaTraffic-enabled connector is installed rather than the unmodified upstream version; enable AI/boat traffic in the client; check route coverage, schedules and tracking range.
- Some categories missing: update to the v3.5 connector; the former v3.1 SeaTraffic connector accepted only kinds 1–10.
- Connection fails: confirm upstream version compatibility and inspect X-Plane Log.txt for plugin loading errors. Do not run two connector installations.
- After a Little Navmap update, the stock installer may replace the modified connector. Back up and reinstall the compatible SeaTraffic-enabled build if needed.

## Source and attribution

The corresponding modified source and build notes are provided in `SeaTraffic-LittleXpconnect-v3.5-Source.tar.gz`. Follow its BUILD-SEATRAFFIC.md and upstream BUILD.txt for its dependency/build procedure (Qt 6 / qmake6 was used in the tested configuration). The optional connector remains subject to its upstream GNU GPL v3-or-later licence and the included dependency notices. Little Navmap and Little Xpconnect are by Alexander Barthel and contributors.

See [Little Navmap upstream documentation](https://www.littlenavmap.org/manuals/littlenavmap/release/latest/en/XPCONNECT.html) for connection options, and the SeaTraffic v3.5 vessel integration supplement for the XP12 map key.
