# SeaTraffic v3.0 — Development guide

## Source layout

```text
SeaTraffic-plugin-for-X-Plane-master/
├── Makefile
├── src/
│   ├── models.c
│   ├── routes.c
│   ├── seatraffic.c
│   └── seatraffic.h
├── SDK/                 # SDK headers required for building
├── build/               # generated output
├── SeaTraffic/          # runtime assets and local binary staging
├── buildroutes.py       # route development utility
└── *.md                 # documentation
```

`models.c` handles model-related logic; `routes.c` handles route data; `seatraffic.c` contains the main plugin and lifecycle logic; `seatraffic.h` contains shared declarations. Consult the actual source before modifying interfaces. See [Linux build](BUILD_LINUX.md).

## Wake resources

All files remain in the runtime plugin root. For category `c` = 0 (small), 1 (medium), 2 (large), and fade stage `s` = 0, 1, 2:

| Effect | Object pattern | Texture pattern | Pairs |
| --- | --- | --- | ---: |
| Stern | `st_wake_c_s.obj` | `st_wake_foam_c_s.png` | 9 |
| Bow | `st_wake_bow_c.obj` | `st_wake_bow_foam_c.png` | 3 |
| Side | `st_wake_side_c.obj` | `st_wake_side_foam_c.png` | 3 |

The letters in the patterns are placeholders for numeric indices. Keep texture references valid and preserve all 15 OBJ/PNG pairs. See [Installation](INSTALLATION.md) for the complete inventory.

## Adding original ship models

Suggested workflow for future development:

1. Create an original vessel in Blender and retain its editable source and texture sources.
2. Export an X-Plane-compatible OBJ with appropriate scale, orientation and texture references.
3. Inspect existing model selection in `models.c` and route handling in `routes.c` before registering a new vessel. Copying an OBJ alone is not sufficient.
4. Choose a suitable wake category and verify bow, stern and side alignment in the simulator.
5. Test movement, turns, route endpoints, disable/enable and shutdown. Check optional map telemetry if affected.
6. Record model name, creator, licence and third-party dependencies. Publish only assets with suitable rights.

This is a proposed development workflow, not a verified exporter tutorial or a claim that arbitrary models can be loaded without code changes.

## Repository hygiene

Keep generated binaries, local build dependencies, experimental archives and private development assets outside normal source commits. Do not globally ignore `*.obj`: X-Plane uses that extension for required model resources. Preserve source and editable assets required by applicable licences in the appropriate distribution.

## Regression testing

Build, check plugin loading, observe ships and wakes, test disable/enable continuity and clean shutdown. For the optional connector, confirm ordinary aircraft traffic and SeaTraffic boat records coexist. Test release archives in a separate installation before publishing.

## Current runtime modules

- assignments.c/.h: route vessel assignments.
- route_settings.c/.h: route operating settings.
- route_terminals.c/.h: terminal configuration.
- motion_profile.c/.h: motion profile logic.
- journey_leg.c/.h: journey leg logic.
- vessels.c/.h: vessel catalogue.

Studio provides a procedural OBJ8/PNG generator and independent configuration workspace. The tools directory includes individual bow, side, stern, ripple and icon generators. Preserve model/texture references and verify generated assets. No plugin rebuild is required for supported configuration-only changes. Keep the accepted binary separate from experimental builds.
