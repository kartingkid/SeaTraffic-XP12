#!/usr/bin/env python3

"""
SeaTraffic individual hull-side foam generator.

Extracts the vessel waterline from OBJ8 geometry
and creates independent port/starboard foam strips.

Dependencies: numpy, Pillow
"""

import argparse
import csv
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parents[1] / "SeaTraffic"

STATIONS = 101
FOAM_START = 0.05
FOAM_END = 0.40
MAX_OPACITY = 0.50
HULL_OVERLAP = 0.15


def read_obj(path):

    vertices = []
    indices = []
    batches = []

    for line in path.read_text().splitlines():

        fields = line.split()

        if not fields:
            continue

        cmd = fields[0]

        if cmd == "VT":
            vertices.append(
                list(map(float, fields[1:4]))
            )

        elif cmd in ("IDX", "IDX10"):
            indices.extend(map(int, fields[1:]))

        elif cmd == "TRIS":
            batches.append(
                tuple(map(int, fields[1:3]))
            )

    vertices = np.asarray(vertices, dtype=float)
    indices = np.asarray(indices, dtype=int)

    if not len(vertices) or not batches:
        raise ValueError("No usable OBJ geometry")

    if not np.isfinite(vertices).all():
        raise ValueError("Invalid vertex coordinates")

    triangles = []

    for start, count in batches:

        if start < 0 or count % 3:
            raise ValueError("Invalid TRIS batch")

        if start + count > len(indices):
            raise ValueError("TRIS batch out of range")

        triangles.extend(
            indices[start:start + count].reshape(-1, 3)
        )

    triangles = np.asarray(triangles, dtype=int)

    if triangles.min() < 0 or triangles.max() >= len(vertices):
        raise ValueError("Invalid triangle index")

    return vertices, triangles


def waterline_segments(vertices, triangles):

    segments = []

    for triangle in triangles:

        points = vertices[triangle]
        crossings = []

        for i, j in ((0, 1), (1, 2), (2, 0)):

            a = points[i]
            b = points[j]

            if abs(a[1]) < 1e-7:
                crossings.append(a)

            if abs(b[1]) < 1e-7:
                crossings.append(b)

            if a[1] * b[1] < 0:

                t = -a[1] / (b[1] - a[1])

                crossings.append(
                    a + t * (b - a)
                )

        for i in range(len(crossings)):
            for j in range(i + 1, len(crossings)):

                a = crossings[i]
                b = crossings[j]

                if np.linalg.norm(a - b) > 1e-7:
                    segments.append((a, b))

    if not segments:
        raise ValueError("No waterline intersections")

    return segments


def hull_profile(segments, length):

    profile = []
    zmin=min(min(a[2],b[2]) for a,b in segments)
    zmax=max(max(a[2],b[2]) for a,b in segments)
    if zmax<=zmin:raise ValueError('Invalid waterline length')

    for fraction in np.linspace(
        0.02, 0.995, STATIONS
    ):

        z = zmin + (zmax-zmin)*fraction
        xs = []

        for a, b in segments:

            if not min(a[2], b[2]) <= z <= max(a[2], b[2]):
                continue

            dz = b[2] - a[2]

            if abs(dz) < 1e-7:
                xs.extend((a[0], b[0]))
                continue

            t = (z - a[2]) / dz

            xs.append(
                a[0] + t * (b[0] - a[0])
            )

        if xs:
            profile.append(
                (z, min(xs), max(xs))
            )

    if len(profile) < STATIONS * 0.95:
        raise ValueError(
            "Insufficient waterline coverage"
        )

    return np.asarray(profile)


def create_texture(path):

    width = 256
    height = 1024

    rng = np.random.default_rng(54)

    noise = rng.integers(
        0, 256,
        size=(height, width),
        dtype=np.uint8
    )

    noise = Image.fromarray(noise).filter(
        ImageFilter.GaussianBlur(2.0)
    )

    noise = np.asarray(noise, dtype=float) / 255.0

    u = np.linspace(0, 1, width)[None, :]
    v = np.linspace(0, 1, height)[:, None]

    # Stronger next to the hull,
    # feathered towards the outer edge.
    across = np.power(1.0 - u, 1.6)

    # Fade into the bow and stern.
    longitudinal = (
        np.minimum(v / 0.06, 1.0)
        * np.minimum((1.0 - v) / 0.04, 1.0)
    )

    irregularity = np.clip(
        (noise - 0.30) * 4.0,
        0.10,
        1.0
    )

    alpha = (
        MAX_OPACITY
        * across
        * longitudinal
        * irregularity
    )

    rgba = np.full(
        (height, width, 4),
        255,
        dtype=np.uint8
    )

    rgba[:, :, 3] = np.clip(
        alpha * 255,
        0, 255
    ).astype(np.uint8)

    Image.fromarray(rgba).save(path)


def build_geometry(profile, length):

    vertices = []
    indices = []
    strips = []

    beam = float(
        np.max(profile[:, 2] - profile[:, 1])
    )

    for side in (-1, 1):

        base = len(vertices)
        strip = []

        for z, port, starboard in profile:

            fraction = (z-profile[0,0])/(profile[-1,0]-profile[0,0])

            edge = port if side < 0 else starboard

            width = beam * (
                FOAM_START
                + (FOAM_END - FOAM_START)
                * fraction ** 1.4
            )

            inner = edge - side * HULL_OVERLAP
            outer = edge + side * width

            v = fraction

            vertices.append(
                (inner, 0.0, z, 0, 1, 0, 0, v)
            )

            vertices.append(
                (outer, 0.0, z, 0, 1, 0, 1, v)
            )

            strip.append(
                (z, inner, outer)
            )

        for i in range(len(profile) - 1):

            a = base + i * 2
            b = a + 1
            c = a + 2
            d = a + 3

            if side < 0:
                indices.extend(
                    (a, c, b, b, c, d)
                )
            else:
                indices.extend(
                    (a, b, c, b, d, c)
                )

        strips.append(strip)

    return vertices, indices, strips, beam


def write_obj(path, texture, vertices, indices):

    lines = [
        "I",
        "800",
        "OBJ",
        "",
        f"TEXTURE {texture.name}",
        "",
        f"POINT_COUNTS {len(vertices)} 0 0 {len(indices)}",
        ""
    ]

    for vertex in vertices:

        lines.append(
            "VT\t" + "\t".join(
                f"{value:.6f}"
                for value in vertex
            )
        )

    lines.append("")

    full = len(indices) // 10 * 10

    for i in range(0, full, 10):

        lines.append(
            "IDX10\t" + "\t".join(
                map(str, indices[i:i + 10])
            )
        )

    for index in indices[full:]:
        lines.append(f"IDX\t{index}")

    lines.extend([
        "",
        "ATTR_no_shadow",
        "ATTR_no_cull",
        "ATTR_no_blend 0.15",
        "ATTR_diffuse 1.0 1.0 1.0",
        f"TRIS 0 {len(indices)}",
        ""
    ])

    path.write_text("\n".join(lines))


def create_preview(path, profile, strips, length, name):

    image = Image.new(
        "RGB", (1100, 420), "#345b73"
    )

    draw = ImageDraw.Draw(image)

    scale = min(
        900 / length,
        270 / (
            np.max(profile[:, 2] - profile[:, 1])
            * 1.5
        )
    )

    def project(x, z):

        return (
            100 + z * scale,
            210 + x * scale
        )

    for strip in strips:

        inner = [
            project(x, z)
            for z, x, _ in strip
        ]

        outer = [
            project(x, z)
            for z, _, x in reversed(strip)
        ]

        draw.polygon(
            inner + outer,
            fill="#a3b9c5"
        )

    hull = [
        project(port, z)
        for z, port, _ in profile
    ]

    hull += [
        project(starboard, z)
        for z, _, starboard in reversed(profile)
    ]

    draw.polygon(
        hull,
        fill="#263747",
        outline="#d4e1e9"
    )

    draw.text(
        (20, 20),
        f"{name} - Hull-side foam geometry",
        fill="white"
    )

    draw.text(
        (20, 390),
        "Bow left | Stern right | Geometry preview only",
        fill="white"
    )

    image.save(path)


def generate(vessel, output_dir, force):

    model = ROOT / vessel["model"]
    length = float(vessel["length_m"])

    target = output_dir or model.parent
    target.mkdir(parents=True, exist_ok=True)

    obj = target / f"{model.stem}_side_wake.obj"
    texture = target / f"{model.stem}_side_wake.png"

    if obj.exists() and texture.exists() and not force:
        print("Skipped: existing side-wake resources")
        return

    vertices, triangles = read_obj(model)

    segments = waterline_segments(
        vertices, triangles
    )

    profile = hull_profile(
        segments, length
    )

    wake_vertices, indices, strips, beam = build_geometry(
        profile, length
    )

    create_texture(texture)

    write_obj(
        obj, texture,
        wake_vertices, indices
    )

    if output_dir:

        preview = target / (
            f"{model.stem}_side_wake_preview.png"
        )

        create_preview(
            preview,
            profile,
            strips,
            length,
            vessel["name"]
        )

    print(f"Waterline stations: {len(profile)}")
    print(f"Waterline beam:     {beam:.2f} m")
    print(f"Foam start width:   {beam * FOAM_START:.2f} m")
    print(f"Foam end width:     {beam * FOAM_END:.2f} m")
    print(f"Wake vertices:      {len(wake_vertices)}")
    print(f"Wake triangles:     {len(indices) // 3}")
    print(f"Generated: {obj.name}")
    print(f"Generated: {texture.name}")


def main():

    parser = argparse.ArgumentParser(
        description="Generate individual hull-side wakes"
    )

    parser.add_argument("--ship-id")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--output-dir", type=Path)

    args = parser.parse_args()

    with (ROOT / "ships.csv").open(
        encoding="utf-8-sig"
    ) as f:
        vessels = list(csv.DictReader(f))

    matched = 0
    failed = 0

    for vessel in vessels:

        if args.ship_id and (
            vessel["ship_id"] != args.ship_id
        ):
            continue

        matched += 1

        print()
        print(
            vessel["ship_id"],
            vessel["name"]
        )

        try:
            generate(
                vessel,
                args.output_dir,
                args.force
            )

        except Exception as error:

            failed += 1
            print(f"FAILED: {error}")

    print()
    print("===== GENERATION SUMMARY =====")
    print(f"Matched: {matched}")
    print(f"Failed:  {failed}")

    return 1 if failed or not matched else 0


if __name__ == "__main__":
    raise SystemExit(main())
