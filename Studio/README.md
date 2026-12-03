# SeaTraffic Studio

Optional standalone configurator for SeaTraffic v3.0. Studio edits and previews configuration; the plugin delivers it in X-Plane. Ordinary SeaTraffic users do not need Studio.

Tested locally with Python 3.13.5 on Debian 13. Install Python with Tk support, then from the Studio directory run:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python seatraffic_gui.py
```

Dependency installation in a fresh environment remains a release acceptance check. Use one Studio instance at a time. See [Studio user guide](STUDIO_USER_GUIDE.md) for onboarding, regional management, editing, simulation and deployment.

Keep workspace/, regions/, backups/, osm_cache/ and deployment_tests/ out of public source control. The application also stores preferences and map tiles under ~/.seatraffic_gui. Internet access is needed for uncached online maps and OSM downloads.

Software licence: LGPL 2.1, subject to inherited-source review. Artwork and route data have separate terms. Public release is pending.

## Geographical route browsing

SeaTraffic Studio supports two route-list scopes:

- Visible map area: displays routes intersecting
  the current map viewport.
- All routes: displays the complete route database.

The visible-area list updates when the map is
panned or zoomed.

To maintain responsiveness, geographical overview
rendering is limited to 400 routes at a time,
distributed across the visible area.

The map status displays the number of routes
drawn and the number available locally.

Zoom in to inspect additional local routes.

Selecting an individual route allows its detailed
geometry to be displayed.

Map position and zoom are retained when switching
between supported map views.

Studio configuration remains independent of the
installed plugin until an explicit deployment.

No particular personal directory structure,
editor or Python environment manager is required.
