# Changelog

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
