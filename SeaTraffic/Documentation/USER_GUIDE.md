# SeaTraffic v3.4 — User guide

## Current release: SeaTraffic v3.4

**Use the v3.4 plugin and Studio.** Read [SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf](SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf) and [V3.4-RELEASE-NOTES.md](V3.4-RELEASE-NOTES.md) for the current collision avoidance, tracking and diagnostic behaviour. The Edition 3 manual and earlier supplements remain available for unchanged features. The new public package includes 20 km rendering and 75 km tracking. Keep personal settings and configurations when upgrading; do not replace them with the supplied sample data unintentionally. Detailed collision diagnostics is off by default; automatic collision avoidance remains active. LittleXpconnect and Regions downloads retain their previous versions. The following earlier guide text is retained for other installation, operation and reference details; this section supersedes its older version and visibility guidance.


Start X-Plane near a covered marine route. SeaTraffic animates predefined traffic, not live AIS. Visibility depends on route coverage, available models and simulator conditions.

Use the SeaTraffic menu to control smoke, wakes and labels independently and X-Plane plugin controls to disable or enable the plugin. Vessels resume their saved positions within the same session; persistence across simulator restarts is not promised.

Vessels can accelerate, decelerate, round intermediate turns and align at configured terminals. Terminal dwell and berth offsets are configurable. Legacy routes receive automatic motion profiles. Geometry and vessel suitability still depend on the route data.

Generic and individual vessel wakes are supported; appearance varies by model and configuration. Continuous routes retain assignment pools; scheduled routes support configurable fleet counts. Runtime ST-series tags are distinct from persistent catalogue IDs.

## Regions and Studio

See INSTALLATION.md to switch supplied regions without Studio. Studio is optional and provides map-based editing, vessel assignments, terminal settings, simulation and deployment. Save changes locally, validate, close X-Plane, deploy the intended region and restart X-Plane. Configuration changes do not require recompilation. Recovery changes the selected plugin installation, not the active Studio workspace.

## Support

See INSTALLATION.md and LITTLENAVMAP_SETUP.md. Include simulator version, OS, release identifier, route area and relevant Log.txt excerpts when reporting problems. Remove private information from logs before sharing.

## Scheduling in v3.2

Select a route in Studio, choose Settings and set Operation to scheduled. Assign a suitable vessel using Assignments. Set Number of vessels and Departure interval (minutes). Continuous remains the default for legacy routes.

Enter both First departure and Last departure in UTC HH:MM, or leave both blank for unrestricted daily operation. Enter both seasonal dates in MM-DD format, or leave both blank for year-round operation. Departures are based on simulator UTC, not the computer clock. Existing journeys may finish after the departure window closes. Inactive scheduled vessels may be hidden.

For example, five vessels on a shuttle with a cycle of about 810 minutes and a 180-minute interval can depart at 10:00, 13:00, 16:00 and 19:00 UTC with a 10:00–21:30 departure window. A season of 04-01 to 09-30 restricts new departures. If too few vessels are available, the effective interval increases rather than increasing vessel speed. Check the Studio advisory, save, validate, close X-Plane, deploy and restart.

Day-of-week scheduling is not implemented. Calendar handling uses simulator day-of-year without a year. Scheduled fleets currently use a common model; full berth collision avoidance is not provided.

## Animated smoke and the supplied fleet (v3.3)

The 18 supplied vessels have lighting, wakes and smoke configured. Use Plugins → SeaTraffic → Show smoke to enable or disable smoke globally. Smoke is enabled by default on a fresh installation; the choice persists. Vessels do not emit new smoke while fully berthed. See [Animated Smoke and Fleet Guide](V3.3-SMOKE-AND-FLEET.md). Studio is optional. Use the v3.3 region configuration with v3.3 so the complete catalogue is retained.
