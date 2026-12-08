## SeaTraffic v3.1

- Native navigation and cabin lighting.
- Integrated Studio lighting and vessel family management.
- Independent vessel and route deployment.
- Configurable rendering and extended tracking distances.
- Enhanced Little Xpconnect integration.
- Updated Edition 2 manual and integrated help.
- Public fleet supplied with lighting configured.

# Changelog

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
