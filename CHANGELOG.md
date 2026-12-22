# Changelog

## v3.4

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


## 3.3 — December 2026

- Animated native particle funnel smoke with four profiles and Off/Low/Medium/High intensity per funnel; independent persistent global smoke switch.
- Studio funnel geometry editor, geometry defaults and safe configuration of previously unconfigured vessel IDs.
- Automatic size-based profiles, extended fishing and military categories, and assignment report with visible-map scope.
- 18 supplied catalogue vessels, including the three Cunard vessels; individual wakes and earlier moving side ripples.
- Existing v3.2 scheduling, docking, labels, navigation lighting, wakes and Little Navmap behaviour retained.
- Regions package updated to retain the full v3.3 catalogue; Little Xpconnect is unchanged.

## 3.2 — December 2026

- Simulator UTC-driven scheduled departures, fleet count and departure interval.
- Optional daily departure windows and seasonal restrictions.
- Continuous operation remains available for existing routes.
- Studio scheduling validation and fleet-size advisory.
- Corrected runtime and Studio version identification.
- Preserves docking, lighting, wakes and optional Little Navmap integration.

Tested on Debian 13 x86-64 with X-Plane 12. Little Xpconnect and regional packages retain their v3.1 identifiers; they are unchanged. Other platforms are not validated. See the scheduling supplement and existing installation documentation.

## 3.1 — December 2026

- Vessel navigation lighting and illumination configuration.


## 3.0 — December 2026 production candidate

- Persistent route database identities, route IDs, catalogue and assignments.
- Configurable terminal alignment, offsets, dwell and route operating settings.
- Smooth acceleration/deceleration, heading smoothing and rounded intermediate turns; automatic legacy motion profiles.
- Optimised -O2 build and individual vessel wakes, with global Show wakes control.
- Optional Studio route editing, simulation, validation, deployment and verified restore.
- Maintainer accepted extended runtime, Mersey docking and Little Navmap operation on Debian 13. Public fleet, regional clean installation and redistribution review remain pending.


## 3.0 — November 2026 (locally validated)

### Added
- Separate bow and side wakes for three vessel-size categories.
- Nine stern wake stages across three vessel-size categories, with matching foam textures.
- Read-only vessel telemetry for optional modified Little Xpconnect integration.
- Linux installation, build and moving-map documentation.

### Changed
- Modernised the plugin for the tested X-Plane 12 Linux/Vulkan environment.
- Preserved vessel route positions across disable/enable within a session.
- Refined wake geometry, transparency and appearance.
- Removed obsolete wake-loading paths and separated historical development resources.

### Fixed
- Guarded active-route retrieval and traversal.
- Added waypoint bounds validation and safe handling of invalid route state.
- Addressed observed loading and runtime failures through staged testing.
- Optional connector normalises negative headings and validates vessel telemetry before forwarding boat records.

### Validation
Local packages passed installation and runtime testing in a separate simulator installation on the maintainer's workstation. Other platforms and clean-room compilation remain unverified. Public distribution is subject to corresponding source and asset rights requirements.

## Earlier versions
The original SeaTraffic project is credited to Jonathan Harris (Marginal). This changelog describes the modernisation, not a reconstructed history of all upstream releases.


## December 2026 production candidate

Added persistent route IDs, vessel assignment pools, terminal dwell/alignment, automatic motion profiles, rounded turns, individual wakes and optional Studio regional management, map editing, simulation and verified deployment/recovery. Public package acceptance remains pending.
