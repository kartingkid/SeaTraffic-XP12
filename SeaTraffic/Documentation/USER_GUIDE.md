# SeaTraffic v3.5 — User guide

## Current distribution: SeaTraffic v3.5.1 (program v3.5)

Read [SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf](SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf) and [RELEASE_NOTES.md](../../RELEASE_NOTES.md). All fourteen vessel types are supported in Route Studio and the XP12 map; use the illustrated key for map symbols. The updated SeaTraffic-LittleXpconnect-v3.5 download enables kinds 1–14 in Little Navmap; its upstream identity is unchanged. The optional XP-Ship-Studio-v3.5-Source.zip is a separate MIT-licensed converter source download requiring Python, Tkinter, NumPy and Pillow. It contains no vessel models or textures. Regions and the previously published sample route/vessel files are unchanged. For an upgrade, back up the plugin and Studio workspace; preserve your routes, vessel catalogue, assignments, settings, lighting and models. Install the new plugin binary AND map_icons/vessel_types.png together. Use the new Studio source and docs; keep your personal workspace. Legacy per-vessel/category map PNGs are no longer used; never remove a referenced model texture. See the new supplement for vessel import/deployment and longer ripple wakes. This Linux runtime requires GLIBC symbol versions up to 2.38; other library dependencies also apply. The public visibility configuration retains 20 km render / 75 km tracking; private preferences and ferry frequencies are not included. The existing Edition 3 manual and earlier supplements remain valid for historical and unchanged features.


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

See the scheduling supplement for supported calendar fields and the v3.4 collision-avoidance supplement for current automatic passing, speed adjustment and berth-occupancy handling. Calendar handling uses simulator day-of-year without a year.

## Animated smoke and the supplied fleet (v3.3)

The 18 supplied vessels have lighting, wakes and smoke configured. Use Plugins → SeaTraffic → Show smoke to enable or disable smoke globally. Smoke is enabled by default on a fresh installation; the choice persists. Vessels do not emit new smoke while fully berthed. See [Animated Smoke and Fleet Guide](V3.3-SMOKE-AND-FLEET.md). Studio is optional. Use the compatible SeaTraffic-Regions-v3.3.1.zip region package with v3.5; preserve personal catalogue entries.

## X-Plane map vessel categories

See the illustrated key in SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf and Studio Help. The fourteen coloured category symbols rotate with heading and remain approximately constant in on-screen size when zooming. Little Navmap uses its own boat symbols.
