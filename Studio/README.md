# SeaTraffic Studio

## Current release: SeaTraffic v3.4

**Use the v3.4 plugin and Studio.** Read [SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf](SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf) and [V3.4-RELEASE-NOTES.md](V3.4-RELEASE-NOTES.md) for the current collision avoidance, tracking and diagnostic behaviour. The Edition 3 manual and earlier supplements remain available for unchanged features. The new public package includes 20 km rendering and 75 km tracking. Keep personal settings and configurations when upgrading; do not replace them with the supplied sample data unintentionally. Detailed collision diagnostics is off by default; automatic collision avoidance remains active. LittleXpconnect and Regions downloads retain their previous versions. The following earlier guide text is retained for other installation, operation and reference details; this section supersedes its older version and visibility guidance.


Optional standalone configurator for SeaTraffic v3.4. Studio edits and previews configuration; the plugin delivers it in X-Plane. Ordinary SeaTraffic users do not need Studio.

Tested locally with Python 3.13.5 on Debian 13. Install Python with Tk support, then from the Studio directory run:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python seatraffic_gui.py
```

Dependency installation in a fresh environment remains a release acceptance check. Use one Studio instance at a time. See [Studio user guide](STUDIO_USER_GUIDE.md) for onboarding, regional management, editing, simulation and deployment.

Keep workspace/, regions/, backups/, osm_cache/ and deployment_tests/ out of public source control. The application also stores preferences and map tiles under ~/.seatraffic_gui. Internet access is needed for uncached online maps and OSM downloads.

Software licence: LGPL 2.1, subject to inherited-source review. Artwork and route data have separate terms. See the release notes and licensing notices.

## New in v3.3

The standard 18-vessel fleet is preconfigured. See [Animated Smoke and Fleet Guide](V3.3-SMOKE-AND-FLEET.md) and the new Help menu entry. Studio settings and personal routes are not included.


**Edition 3 manual:** See SeaTraffic-User-and-Technical-Manual-Edition-3.pdf (also supplied as searchable Studio Help). Clean Studio includes two registered public regions, Worldwide and Great Britain, and the full 18-vessel catalogue. Browse model lists on-disk model files; the catalogue selector lists registered vessels.
