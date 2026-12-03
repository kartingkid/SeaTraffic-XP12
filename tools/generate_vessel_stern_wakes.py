#!/usr/bin/env python3

"""
SeaTraffic v3.0
Individual vessel stern infill generator.

Coordinate system:
    X = transverse position
    Y = vertical position
    Z = distance aft from bow

Bow origin: Z = 0
Waterline: Y = 0

Generates:
    <model>_stern_wake.obj
    <model>_stern_wake.png
    <model>_stern_wake_preview.png
"""

import argparse
import csv
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parent.parent
RESOURCE_ROOT = ROOT / "SeaTraffic"

TRAIL_INTERVAL = 2.0
BLEND_OVERLAP = 15.0
HULL_OVERLAP = 1.0

START_WIDTH_FACTOR = 1.00
END_WIDTH_FACTOR = 1.60

MAX_OPACITY = 0.95

STATIONS = 64
TEXTURE_WIDTH = 512
TEXTURE_HEIGHT = 1024


def read_geometry(path):

    vertices = []
    indices = []
    batches = []

    for line in path.read_text().splitlines():

        fields = line.split()

        if not fields:
            continue

        if fields[0] == "VT":

            vertices.append(
                tuple(map(float, fields[1:4]))
            )

        elif fields[0] in ("IDX", "IDX10"):

            indices.extend(map(int, fields[1:]))

        elif fields[0] == "TRIS":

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
            raise ValueError("Invalid triangle batch")

        if start + count > len(indices):
            raise ValueError("Triangle batch out of range")

        batch = indices[start:start + count]

        if batch.min() < 0 or batch.max() >= len(vertices):
            raise ValueError("Invalid vertex index")

        triangles.extend(
            vertices[batch.reshape(-1, 3)]
        )

    return vertices, np.asarray(triangles)


def waterline_points(triangles):

    points = []
    tolerance = 1e-6

    for triangle in triangles:

        for i in range(3):

            a = triangle[i]
            b = triangle[(i + 1) % 3]

            if abs(a[1]) <= tolerance:
                points.append((a[0], a[2]))

            if abs(b[1]) <= tolerance:
                points.append((b[0], b[2]))

            if a[1] * b[1] < 0:

                fraction = -a[1] / (b[1] - a[1])
                point = a + fraction * (b - a)

                points.append((point[0], point[2]))

    if not points:
        raise ValueError("No waterline intersections")

    return np.unique(
        np.asarray(points, dtype=float),
        axis=0
    )


def stern_dimensions(points):

    bow_z = float(points[:, 1].min())
    stern_z = float(points[:, 1].max())

    length = stern_z - bow_z

    beam = float(
        points[:, 0].max() - points[:, 0].min()
    )

    if length <= 0 or beam <= 0:
        raise ValueError("Invalid waterline dimensions")

    # Use the aft 5% of the waterline to estimate
    # the effective stern width.
    aft = points[
        points[:, 1] >= stern_z - length * 0.05
    ]

    stern_beam = float(
        aft[:, 0].max() - aft[:, 0].min()
    )

    if stern_beam <= 0:
        raise ValueError("Unable to determine stern beam")

    return bow_z, stern_z, length, beam, stern_beam




def create_texture(path):
    """
    Stage 54F.4a.9.8

    Heavy blue and white stern turbulence.

    PNG bottom = vessel stern.
    PNG top = historical wake overlap.
    """

    width = TEXTURE_WIDTH
    height = TEXTURE_HEIGHT

    rng = np.random.default_rng(54)

    def noise_field(columns, rows):

        values = rng.random((rows, columns))

        image = Image.fromarray(
            (values * 255).astype(np.uint8)
        )

        image = image.resize(
            (width, height),
            Image.Resampling.BICUBIC
        )

        return np.asarray(
            image, dtype=np.float32
        ) / 255.0

    # Large, medium and fine turbulence structures.
    coarse = noise_field(9, 24)
    medium = noise_field(24, 65)
    fine = noise_field(80, 180)
    micro = noise_field(160, 360)

    turbulence = (
        0.40 * coarse
        + 0.32 * medium
        + 0.20 * fine
        + 0.08 * micro
    )

    x = np.linspace(
        -1.0, 1.0, width
    )[None, :]

    v = np.linspace(
        1.0, 0.0, height
    )[:, None]

    # Irregular propeller wash streams.
    centre1 = (
        -0.30
        + 0.13 * np.sin(v * 21.0)
        + 0.07 * np.sin(v * 49.0)
    )

    centre2 = (
        0.30
        + 0.13 * np.sin(v * 19.0 + 1.8)
        + 0.07 * np.sin(v * 43.0)
    )

    stream_width = 0.30 + 0.18 * v

    stream1 = np.exp(
        -((x - centre1) / stream_width) ** 2
    )

    stream2 = np.exp(
        -((x - centre2) / stream_width) ** 2
    )

    streams = np.maximum(stream1, stream2)

    # Heavy foam with progressively larger water openings.
    threshold = 0.25 + 0.13 * v

    foam = np.clip(
        (
            turbulence
            + 0.20 * streams
            - threshold
        ) * 4.5,
        0.0,
        1.0
    )

    # Broken, irregular lateral boundaries.
    edge_limit = (
        0.96
        + 0.08 * np.sin(v * 25.0)
        + 0.04 * np.sin(v * 57.0)
    )

    edge = np.clip(
        (edge_limit - np.abs(x)) / 0.18,
        0.0,
        1.0
    )

    # Preserve substantial turbulence into the overlap.
    longitudinal = 1.0 - 0.30 * v

    # Fragment the final edge.
    rear_breakup = np.clip(
        (1.0 - v + 0.18 * coarse) / 0.16,
        0.0,
        1.0
    )

    alpha = (
        foam
        * edge
        * longitudinal
        * rear_breakup
        * MAX_OPACITY
    )

    # Colour palette:
    # deeper aerated water through to fresh white foam.
    palette = np.array([
        [121, 180, 200],
        [180, 220, 232],
        [224, 244, 250],
        [255, 255, 255]
    ], dtype=np.float32)

    colour_strength = np.clip(
        0.55 * foam
        + 0.30 * medium
        + 0.15 * fine
        - 0.08 * v,
        0.0,
        1.0
    )

    colour_index = colour_strength * 3.0

    lower = np.floor(
        colour_index
    ).astype(np.int32)

    upper = np.minimum(lower + 1, 3)

    fraction = (
        colour_index - lower
    )[:, :, None]

    rgb = (
        palette[lower] * (1.0 - fraction)
        + palette[upper] * fraction
    )

    rgba = np.zeros(
        (height, width, 4),
        dtype=np.uint8
    )

    rgba[:, :, :3] = np.clip(
        rgb, 0, 255
    ).astype(np.uint8)

    rgba[:, :, 3] = np.clip(
        alpha * 255.0,
        0,
        255
    ).astype(np.uint8)

    Image.fromarray(
        rgba, mode="RGBA"
    ).save(path)




def create_mesh(stern_z, stern_beam, infill_length):

    vertices = []
    indices = []

    start_z = stern_z - HULL_OVERLAP
    end_z = stern_z + infill_length

    start_width = stern_beam * START_WIDTH_FACTOR
    end_width = stern_beam * END_WIDTH_FACTOR

    for i in range(STATIONS):

        fraction = i / (STATIONS - 1)

        z = start_z + (
            end_z - start_z
        ) * fraction

        width = start_width + (
            end_width - start_width
        ) * fraction

        half_width = width / 2.0

        vertices.append(
            (-half_width, 0, z, 0, 1, 0, 0, fraction)
        )

        vertices.append(
            (half_width, 0, z, 0, 1, 0, 1, fraction)
        )

    for i in range(STATIONS - 1):

        a = i * 2
        b = a + 1
        c = a + 2
        d = a + 3

        indices.extend(
            (a, c, b, b, c, d)
        )

    return vertices, indices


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


def create_preview(path, name, points, vertices):

    width = 1200
    height = 440

    image = Image.new(
        "RGB", (width, height), "#31566b"
    )

    draw = ImageDraw.Draw(image)

    zmin = float(points[:, 1].min())

    zmax = max(
        float(points[:, 1].max()),
        max(v[2] for v in vertices)
    )

    xmax = max(
        float(np.abs(points[:, 0]).max()),
        max(abs(v[0]) for v in vertices)
    )

    scale = min(
        (width - 140) / (zmax - zmin),
        (height - 150) / (2 * xmax)
    )

    def project(x, z):

        return (
            70 + (z - zmin) * scale,
            height / 2 - x * scale
        )

    # Draw infill footprint.
    left = [
        project(v[0], v[2])
        for v in vertices[::2]
    ]

    right = [
        project(v[0], v[2])
        for v in vertices[1::2]
    ]

    draw.polygon(
        left + right[::-1],
        fill="#e0e9ec"
    )

    # Approximate hull outline from waterline samples.
    stations = np.linspace(
        points[:, 1].min(),
        points[:, 1].max(),
        100
    )

    port = []
    starboard = []

    for z in stations:

        distances = np.abs(points[:, 1] - z)

        nearby = points[
            distances <= distances.min() + 0.25
        ]

        port.append(
            project(float(nearby[:, 0].min()), z)
        )

        starboard.append(
            project(float(nearby[:, 0].max()), z)
        )

    draw.polygon(
        port + starboard[::-1],
        fill="#243443",
        outline="#a4bdca"
    )

    draw.text(
        (20, 20),
        f"{name} - Individual stern infill",
        fill="white"
    )

    draw.text(
        (20, height - 45),
        "Bow left | Stern right | White area = infill",
        fill="white"
    )

    draw.text(
        (20, height - 25),
        "Geometry preview only",
        fill="white"
    )

    image.save(path)


def generate(row, output):

    model = RESOURCE_ROOT / row["model"]

    speed_knots = float(row["speed_knots"])

    if not math.isfinite(speed_knots) or speed_knots <= 0:
        raise ValueError("Invalid vessel speed")

    speed_mps = speed_knots * 0.514444

    _, triangles = read_geometry(model)

    points = waterline_points(triangles)

    bow_z, stern_z, length, beam, stern_beam = (
        stern_dimensions(points)
    )

    infill_length = 2.0 * (speed_mps * TRAIL_INTERVAL
        + BLEND_OVERLAP)

    output.mkdir(parents=True, exist_ok=True)

    obj = output / f"{model.stem}_stern_wake.obj"
    png = output / f"{model.stem}_stern_wake.png"

    preview = output / (
        f"{model.stem}_stern_wake_preview.png"
    )

    vertices, indices = create_mesh(
        stern_z,
        stern_beam,
        infill_length
    )

    create_texture(png)

    write_obj(
        obj, png, vertices, indices
    )

    create_preview(
        preview, row["name"], points, vertices
    )

    print()
    print(f"{row['ship_id']} {row['name']}")
    print(f"Bow waterline Z:    {bow_z:.2f} m")
    print(f"Stern waterline Z:  {stern_z:.2f} m")
    print(f"Waterline length:   {length:.2f} m")
    print(f"Waterline beam:     {beam:.2f} m")
    print(f"Effective stern:    {stern_beam:.2f} m")
    print(f"Cruise speed:       {speed_knots:.2f} kts")
    print(f"Infill length:      {infill_length:.2f} m")
    print(f"Infill start width: {stern_beam * START_WIDTH_FACTOR:.2f} m")
    print(f"Infill end width:   {stern_beam * END_WIDTH_FACTOR:.2f} m")
    print(f"Infill start Z:     {stern_z - HULL_OVERLAP:.2f} m")
    print(f"Infill end Z:       {stern_z + infill_length:.2f} m")
    print(f"Wake vertices:      {len(vertices)}")
    print(f"Wake triangles:     {len(indices) // 3}")
    print(f"Generated: {obj.name}")
    print(f"Generated: {png.name}")
    print(f"Generated: {preview.name}")


def main():

    parser = argparse.ArgumentParser()

    selection = parser.add_mutually_exclusive_group(
        required=True
    )

    selection.add_argument("--ship-id")

    selection.add_argument(
        "--all",
        action="store_true",
        help="Generate stern infills for all enabled vessels"
    )

    parser.add_argument(
        "--output",
        required=True,
        type=Path
    )

    args = parser.parse_args()

    with (RESOURCE_ROOT / "ships.csv").open(
        encoding="utf-8-sig",
        newline=""
    ) as file:

        rows = list(csv.DictReader(file))

    if args.all:

        matched = [
            row for row in rows
            if row["enabled"].strip() == "1"
            and row["wake_enabled"].strip() == "1"
        ]

    else:

        matched = [
            row for row in rows
            if row["ship_id"] == args.ship_id
        ]

        if len(matched) != 1:

            raise SystemExit(
                "STOP: Expected exactly one matching vessel."
            )

    if not matched:
        raise SystemExit("STOP: No matching vessels")

    generated = 0
    failed = 0

    for row in matched:

        try:

            generate(row, args.output)
            generated += 1

        except Exception as exc:

            failed += 1

            print(
                f"FAILED: {row['ship_id']} "
                f"{row['name']}: {exc}"
            )

    print()
    print("===== GENERATION SUMMARY =====")
    print(f"Matched:   {len(matched)}")
    print(f"Generated: {generated}")
    print(f"Failed:    {failed}")

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
