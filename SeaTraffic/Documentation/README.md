# SeaTraffic v3.4 — X-Plane 12 for Linux

## Current release: SeaTraffic v3.4

**Use the v3.4 plugin and Studio.** Read [SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf](SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf) and [V3.4-RELEASE-NOTES.md](V3.4-RELEASE-NOTES.md) for the current collision avoidance, tracking and diagnostic behaviour. The Edition 3 manual and earlier supplements remain available for unchanged features. The new public package includes 20 km rendering and 75 km tracking. Keep personal settings and configurations when upgrading; do not replace them with the supplied sample data unintentionally. Detailed collision diagnostics is off by default; automatic collision avoidance remains active. LittleXpconnect and Regions downloads retain their previous versions. The following earlier guide text is retained for other installation, operation and reference details; this section supersedes its older version and visibility guidance.


SeaTraffic adds animated marine traffic to X-Plane along predefined routes. This community-maintained continuation of [Jonathan Harris (Marginal)'s SeaTraffic](https://github.com/Marginal/SeaTraffic) improves stability, vessel movement, ferry docking and wakes. It is not a live AIS service.

## Start flying

Install the complete Linux runtime, choose Worldwide or Great Britain configuration, and start X-Plane near a covered route. Studio, Python and compilers are not required. See [Installation](INSTALLATION.md).

## Features

- Smooth acceleration, deceleration, rounded intermediate turns and configurable terminal dwell and alignment.
- Persistent route and vessel catalogue IDs, route settings and vessel assignment pools.
- Generic and individual vessel wakes, including earlier spreading side ripples.
- Animated funnel smoke with a separate Show smoke control and an 18-vessel configured catalogue.
- Vessel categories include fishing and military/naval vessels; compatible imports are supported.
- Resume movement after disable/enable within a session.
- Optional SeaTraffic Studio for editing, previewing and deploying regional configurations.
- Optional modified Little Xpconnect integration, separately distributed if cleared.

## Compatibility

Tested on Debian 13 x86-64, X-Plane 12, AMD/Vulkan. The prebuilt binary requires glibc 2.38 or later and libGL.so.1. Other Linux distributions, Windows, macOS and X-Plane 11 are not validated. Minimum library requirements do not guarantee compatibility.

## Documentation

[Installation](INSTALLATION.md) · [User guide](USER_GUIDE.md) · [Build](BUILD_LINUX.md) · [Little Navmap](LITTLENAVMAP_SETUP.md) · [Changelog](CHANGELOG.md) · [Development](DEVELOPMENT.md) · [Attribution](ATTRIBUTION.md) · [Licence](LICENSE.md)

## Release status

Version 3.4; see the release notes, animated smoke guide and scheduling supplement. The optional modified Little Xpconnect connector is not included in the initial runtime package. No endorsement by the original developers or Laminar Research is implied.

## Scheduling in v3.2

Select a route in Studio, choose Settings and set Operation to scheduled. Assign a suitable vessel using Assignments. Set Number of vessels and Departure interval (minutes). Continuous remains the default for legacy routes.

Enter both First departure and Last departure in UTC HH:MM, or leave both blank for unrestricted daily operation. Enter both seasonal dates in MM-DD format, or leave both blank for year-round operation. Departures are based on simulator UTC, not the computer clock. Existing journeys may finish after the departure window closes. Inactive scheduled vessels may be hidden.

For example, five vessels on a shuttle with a cycle of about 810 minutes and a 180-minute interval can depart at 10:00, 13:00, 16:00 and 19:00 UTC with a 10:00–21:30 departure window. A season of 04-01 to 09-30 restricts new departures. If too few vessels are available, the effective interval increases rather than increasing vessel speed. Check the Studio advisory, save, validate, close X-Plane, deploy and restart.

Day-of-week scheduling is not implemented. Calendar handling uses simulator day-of-year without a year. Scheduled fleets currently use a common model; full berth collision avoidance is not provided.

## Animated smoke and the supplied fleet (v3.3)

The 18 supplied vessels have lighting, wakes and smoke configured. Use Plugins → SeaTraffic → Show smoke to enable or disable smoke globally. Smoke is enabled by default on a fresh installation; the choice persists. Vessels do not emit new smoke while fully berthed. See [Animated Smoke and Fleet Guide](V3.3-SMOKE-AND-FLEET.md). Studio is optional. Use the v3.3 region configuration with v3.3 so the complete catalogue is retained.


**Edition 3 manual:** See SeaTraffic-User-and-Technical-Manual-Edition-3.pdf (also supplied as searchable Studio Help). Clean Studio includes two registered public regions, Worldwide and Great Britain, and the full 18-vessel catalogue. Browse model lists on-disk model files; the catalogue selector lists registered vessels.
