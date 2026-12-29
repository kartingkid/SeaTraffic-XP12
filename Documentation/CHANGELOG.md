# SeaTraffic Changelog

This document records the development history of the
community-maintained SeaTraffic project for X-Plane 12.

SeaTraffic is a continuation of the original project developed
by Jonathan Harris (Marginal).

## Repository separation — 29 December 2026

- SeaTraffic Studio and XP Ship Studio now use their independent public repositories.
- The SeaTraffic repository contains the runtime, its source, concise runtime guides and development documentation.
- Optional Little Xpconnect and region packages remain separate installation choices.
- No runtime binary, simulation behaviour or previously published release assets changed.

## v3.5.1 — Distribution maintenance

- Reorganised the public repository and documentation.
- Removed outdated material from the repository root.
- Retained the accepted SeaTraffic and Route Studio v3.5 programs.
- No runtime functionality changes.

This is a distribution-only update.

## v3.5 — Vessel integration

- Extended support to 14 vessel categories.
- Improved vessel registration, catalogue management and assignment.
- Introduced category and vessel ID directories for Studio-managed
  vessel assets.
- Retained the supplied legacy vessel assets for standalone use
  and backward compatibility.
- Improved vessel model previews and import workflows.
- Introduced shared heading-aware X-Plane map icons.
- Extended vessel ripple trails.
- Updated vessel telemetry integration for Little Navmap.
- Added optional XP Ship Studio vessel conversion support.

## v3.4 — Collision avoidance and traffic management

- Introduced vessel collision avoidance and passing manoeuvres.
- Added speed management for opposing and crossing traffic.
- Introduced shared berth occupancy and terminal protection.
- Improved recovery to the original route following avoidance
  manoeuvres.
- Introduced configurable rendering and tracking distances.
- Added optional traffic diagnostics.
- Retained previous scheduling, docking, lighting, wakes and
  smoke functionality.

## v3.3.1 — Configuration maintenance

- Configuration and distribution maintenance following v3.3.
- Preserved the accepted smoke and fleet functionality.
- Updated associated documentation and distribution materials.

## v3.3 — Animated smoke and fleet

- Introduced animated vessel funnel smoke.
- Added diesel and steam smoke profiles.
- Introduced configurable funnel position, intensity and
  multiple-funnel support.
- Added global smoke visibility and quality controls.
- Improved smoke behaviour during vessel acceleration,
  deceleration and berthing.
- Expanded the supplied fleet.
- Added Studio smoke configuration and preview functionality.

## v3.2 — Vessel scheduling

- Introduced daily, day-of-week and seasonal operating schedules.
- Added configurable service departure intervals.
- Improved timetable handling across midnight and simulator
  time changes.
- Integrated scheduling with ferry routes and terminal dwell.
- Added scheduling configuration and validation in Studio.

## v3.1 — Vessel lighting

- Introduced configurable vessel and navigation lighting.
- Added vessel lighting profiles and family-based light templates.
- Added lighting visualisation and editing in Studio.
- Improved night-time vessel appearance.
- Retained compatibility with the existing vessel catalogue,
  routes and individual wakes.

## v3.0 — X-Plane 12 modernisation

- Modernised the original SeaTraffic plugin for X-Plane 12
  on Linux.
- Addressed observed loading and runtime failures.
- Introduced persistent route and vessel catalogue identifiers.
- Added configurable terminal alignment, offsets and dwell.
- Introduced smooth acceleration and deceleration.
- Added rounded intermediate turns and heading smoothing.
- Introduced automatic legacy vessel motion profiles.
- Added individual bow, side and stern wakes.
- Added global wake visibility control.
- Improved route and waypoint bounds validation.
- Preserved vessel route positions across plugin
  disable/enable within a session.
- Introduced optional SeaTraffic Studio route editing,
  simulation, validation, deployment and recovery.
- Introduced optional Little Navmap vessel telemetry integration.
- Added Linux installation, build and user documentation.

The modernised plugin was accepted for operation on the
maintainer's Debian 13 X-Plane 12 Linux/Vulkan workstation.

## Independently maintained companion releases

### Little Xpconnect 1.4.5-r1 — December 2026

- Migrated the SeaTraffic integration to Little Xpconnect 1.4.5
  using aTools 4.2.5.
- Separated SeaTraffic-specific integration from upstream
  connector maintenance.
- Established a repeatable source overlay, build, verification
  and rollback process.
- Verified compatibility with standard Little Navmap and
  Little Navconnect 3.2.5.
- Retained support for all 14 SeaTraffic vessel categories.
- Published the connector binary, corresponding source and
  checksums separately.

This is an optional connector release and does not change
the SeaTraffic or Route Studio application versions.

https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1

## Earlier versions

The original SeaTraffic project is credited to
Jonathan Harris (Marginal).

This changelog describes the X-Plane 12 modernisation and
subsequent development. It does not attempt to reconstruct
the complete history of earlier upstream releases.

## Release archives

https://github.com/kartingkid/SeaTraffic-XP12/releases
