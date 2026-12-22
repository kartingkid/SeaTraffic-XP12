# SeaTraffic v3.4 — Collision avoidance and tracking

SeaTraffic v3.4 adds automatic simulated vessel coordination to the Linux X-Plane 12 plugin, with matching Studio v3.4 configuration and help. The previous Edition 3 User and Technical Manual and scheduling and smoke supplements remain applicable, except where this supplement updates behaviour.

## What is new

- Head-on encounters: suitable ships move to starboard, pass with verified clearance, and recover their own routes. The planner checks buffered hull corridors and can try a narrower verified alternative.
- Crossing and following: bounded speed adjustment for suitable encounters, followed by a return to normal route speed.
- Terminals: occupancy and reservations, approach speed control and verified short departure holds to reduce berth congestion.
- Independent 3D render distance and aircraft-centred tracking radius, with presets suitable for local and general aviation flights. Little Navmap vessel reporting respects tracking coverage. Committed recovery can continue after a vessel leaves this coverage.
- Detailed collision diagnostics is a persistent X-Plane SeaTraffic menu option, off by default. Active avoidance is independent of diagnostic logging; key actions and failures remain recorded in Log.txt.
- Studio v3.4 adds a collision avoidance and tracking help topic and updates the visibility dialog help. Existing Edition 3 help is retained.

## Installation and settings

Use the v3.4 Linux plugin and optional v3.4 Studio. Close X-Plane before installation or Studio deployment. On an existing installation, back up and retain private assignments, routes, terminal and vessel settings, smoke configuration, prefs and visibility.conf; do not replace them with the sample configurations unless intended. Follow the installation and Little Navmap setup guides. Existing v3.1 LittleXpconnect and v3.3.1 Regions packages are retained unchanged; they are separate optional downloads, not new v3.4 components.

New packaged visibility defaults are 20 km 3D rendering and 75 km tracking. Studio can save other supported presets for future use and deploy only visibility.conf to an existing installation. The legacy missing/invalid visibility file fallback remains 20 km rendering and original tile coverage.

## Limitations

Avoidance is not guaranteed for all encounters. The planner depends on available X-Plane terrain/water probe results, route geometry, hull estimates, time and other traffic. Missing or invalid probes, insufficient clearance, crowded terminals or late entry may leave an encounter unresolved. Little Navmap icons are not physical hull outlines. Coverage exit is not the same event as route recovery. SeaTraffic is simulated marine traffic, not a real-world navigation aid.

Existing schedules, seasonal operation, docking, lights, wake effects, smoke and labels were checked in the development acceptance sequence. Performance is installation- and scenario-dependent.

See SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf for the new controls, log meanings and limitations.
