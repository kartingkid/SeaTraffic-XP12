# SeaTraffic Studio

Optional standalone configurator for SeaTraffic v3.2. Studio edits and previews configuration; the plugin delivers it in X-Plane. Ordinary SeaTraffic users do not need Studio.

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
