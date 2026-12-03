#!/usr/bin/env python3

"""
SeaTraffic v3.0
Individual vessel bow foam generator.

Stage 54F.4a.10.2

Uses actual OBJ8 waterline geometry.
Preserves the original bow-based coordinate system.

Dependencies:
    numpy
    Pillow
    generate_vessel_side_wakes.py
"""

import argparse
import csv
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from generate_vessel_side_wakes import (
    read_obj,
    waterline_segments,
    hull_profile,
    write_obj,
)


ROOT = Path(__file__).resolve().parents[1] / "SeaTraffic"

# ============================================================
# Adjustable bow foam parameters
# ============================================================

BOW_LENGTH_FACTOR = 0.20
FORWARD_FACTOR = 0.40
LATERAL_FACTOR = 0.30
HULL_OVERLAP = 1.0

MAX_OPACITY = 1.00

STATIONS = 81
CAP_STATIONS = 24

TEXTURE_WIDTH = 512
TEXTURE_HEIGHT = 512


# ============================================================
# Extract actual bow waterline
# ============================================================

def waterline_at_z(segments, z):

    xs = []

    for a, b in segments:

        if not min(a[2], b[2]) - 1e-7 <= z <= \
                max(a[2], b[2]) + 1e-7:
            continue

        dz = b[2] - a[2]

        if abs(dz) < 1e-7:

            xs.extend((a[0], b[0]))
            continue

        t = np.clip(
            (z - a[2]) / dz,
            0.0,
            1.0
        )

        xs.append(
            a[0] + t * (b[0] - a[0])
        )

    if not xs:
        return None

    return float(min(xs)), float(max(xs))


def extract_bow_profile(segments):

    points = np.asarray([
        point
        for segment in segments
        for point in segment
    ])

    bow_z = float(np.min(points[:, 2]))
    stern_z = float(np.max(points[:, 2]))

    waterline_length = stern_z - bow_z

    beam = float(
        np.max(points[:, 0])
        - np.min(points[:, 0])
    )

    if waterline_length <= 0 or beam <= 0:
        raise ValueError("Invalid waterline dimensions")

    bow_length = (
        waterline_length * BOW_LENGTH_FACTOR
    )

    end_z = bow_z + bow_length

    profile = []

    for z in np.linspace(
        bow_z, end_z, STATIONS
    ):

        edges = waterline_at_z(segments, z)

        if edges is None:
            raise ValueError(
                f"Missing bow waterline at Z={z:.3f}"
            )

        port, starboard = edges

        profile.append(
            (float(z), port, starboard)
        )

    return (
        np.asarray(profile),
        bow_z,
        stern_z,
        beam,
        bow_length
    )


# ============================================================
# Build bow foam geometry
# ============================================================

def build_geometry(profile, beam, bow_length):

    vertices = []
    indices = []
    strips = []

    bow_z = float(profile[0, 0])

    forward = beam * FORWARD_FACTOR
    lateral = beam * LATERAL_FACTOR

    bow_port = float(profile[0, 1])
    bow_starboard = float(profile[0, 2])

    bow_centre = (
        bow_port + bow_starboard
    ) / 2.0

    bow_half_width = (
        bow_starboard - bow_port
    ) / 2.0

    # --------------------------------------------------------
    # Rounded foam cap ahead of the actual waterline.
    # --------------------------------------------------------

    cap_base = len(vertices)

    for i, angle in enumerate(
        np.linspace(
            -np.pi / 2,
            np.pi / 2,
            CAP_STATIONS + 1
        )
    ):

        x = (
            bow_centre
            + (bow_half_width + lateral)
            * np.sin(angle)
        )

        z = (
            bow_z
            - forward * np.cos(angle)
        )

        inner_x = (
            bow_centre
            + bow_half_width * np.sin(angle)
        )

        inner_z = bow_z + HULL_OVERLAP

        v = 0.10 + 0.80 * (
            i / CAP_STATIONS
        )

        vertices.append(
            (
                inner_x, 0.0, inner_z,
                0, 1, 0,
                0.0, v
            )
        )

        vertices.append(
            (
                x, 0.0, z,
                0, 1, 0,
                1.0, v
            )
        )

    for i in range(CAP_STATIONS):

        a = cap_base + i * 2
        b = a + 1
        c = a + 2
        d = a + 3

        indices.extend(
            (a, b, c, b, d, c)
        )

    # --------------------------------------------------------
    # Port and starboard hull-following bow foam.
    # --------------------------------------------------------

    for side in (-1, 1):

        base = len(vertices)
        strip = []

        for z, port, starboard in profile:

            fraction = (
                (z - bow_z) / bow_length
            )

            edge = (
                port if side < 0 else starboard
            )

            # Maximum width at the bow.
            # Reduce progressively towards side foam.

            width = lateral * (
                0.10
                + 0.90 * (1.0 - fraction) ** 1.3
            )

            inner = edge - side * HULL_OVERLAP
            outer = edge + side * width

            # PNG top corresponds to the aft end.
            # Retain full intensity near the bow.

            v = 0.10 + 0.90 * fraction

            vertices.append(
                (
                    inner, 0.0, z,
                    0, 1, 0,
                    0.0, v
                )
            )

            vertices.append(
                (
                    outer, 0.0, z,
                    0, 1, 0,
                    1.0, v
                )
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

    return vertices, indices, strips


# ============================================================
# White and pale blue turbulence texture
# ============================================================

def create_texture(path):

    width = TEXTURE_WIDTH
    height = TEXTURE_HEIGHT

    rng = np.random.default_rng(54)

    def noise_field(columns, rows):

        values = rng.random(
            (rows, columns)
        )

        image = Image.fromarray(
            (values * 255).astype(np.uint8)
        )

        image = image.resize(
            (width, height),
            Image.Resampling.BICUBIC
        )

        return (
            np.asarray(image, dtype=float)
            / 255.0
        )

    coarse = noise_field(12, 18)
    medium = noise_field(36, 52)
    fine = noise_field(100, 150)

    turbulence = (
        0.45 * coarse
        + 0.35 * medium
        + 0.20 * fine
    )

    u = np.linspace(
        0.0, 1.0, width
    )[None, :]

    v = np.linspace(
        1.0, 0.0, height
    )[:, None]

    # Strong foam adjacent to the hull.

    across = (
        1.0 - u
    ) ** 0.30

    # Irregular outer foam edge.

    edge_limit = (
        0.94
        + 0.06 * np.sin(v * 27.0)
        + 0.04 * np.sin(v * 61.0)
    )

    edge = np.clip(
        (edge_limit - u) / 0.16,
        0.0,
        1.0
    )

    # Fade towards the existing hull-side foam.

    longitudinal = np.clip(
        (1.0 - v) / 0.25,
        0.0,
        1.0
    )

    foam = np.clip(
        (turbulence - 0.18) * 5.5,
        0.0,
        1.0
    )

    alpha = (
        MAX_OPACITY
        * across
        * edge
        * longitudinal
        * foam
    )

    # Predominantly white, with subtle pale blue
    # variations in the turbulent water.

    colour_strength = np.clip(
        0.65 * foam + 0.35 * medium,
        0.0,
        1.0
    )

    pale_blue = np.array(
        [195, 230, 241],
        dtype=float
    )

    white = np.array(
        [255, 255, 255],
        dtype=float
    )

    rgb = (
        pale_blue
        + colour_strength[:, :, None]
        * (white - pale_blue)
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
        0, 255
    ).astype(np.uint8)

    Image.fromarray(rgba).save(path)


# ============================================================
# Geometry preview
# ============================================================

def create_preview(
    path,
    profile,
    full_profile,
    vertices,
    indices,
    beam,
    name
):

    image = Image.new(
        "RGB",
        (1200, 520),
        "#345b73"
    )

    draw = ImageDraw.Draw(image)

    zmin = min(v[2] for v in vertices)
    zmax = float(full_profile[-1, 0])

    scale = min(
        1000.0 / (zmax - zmin),
        350.0 / (beam * 1.5)
    )

    def project(x, z):

        return (
            100 + (z - zmin) * scale,
            260 + x * scale
        )

    # Draw the actual generated mesh.

    for i in range(0, len(indices), 3):

        polygon = []

        for index in indices[i:i + 3]:

            vertex = vertices[index]

            polygon.append(
                project(vertex[0], vertex[2])
            )

        draw.polygon(
            polygon,
            fill="#e0edf2"
        )

    # Draw the vessel hull over the foam.

    hull = [
        project(port, z)
        for z, port, _ in full_profile
    ]

    hull += [
        project(starboard, z)
        for z, _, starboard
        in reversed(full_profile)
    ]

    draw.polygon(
        hull,
        fill="#263747",
        outline="#d4e1e9"
    )

    draw.text(
        (20, 20),
        f"{name} - Individual bow foam",
        fill="white"
    )

    draw.text(
        (20, 45),
        f"Waterline beam: {beam:.2f} m",
        fill="white"
    )

    draw.text(
        (20, 65),
        "Bow left | Stern right",
        fill="white"
    )

    draw.text(
        (20, 480),
        "Geometry preview only - texture not rendered",
        fill="white"
    )

    image.save(path)


# ============================================================
# Validate generated resources
# ============================================================

def validate(vertices, indices, texture):

    data = np.asarray(
        vertices,
        dtype=float
    )

    if data.ndim != 2 or data.shape[1] != 8:
        raise ValueError("Invalid vertex structure")

    if not np.isfinite(data).all():
        raise ValueError("Non-finite vertex coordinates")

    if not indices or len(indices) % 3:
        raise ValueError("Invalid triangle indices")

    if min(indices) < 0:
        raise ValueError("Negative vertex index")

    if max(indices) >= len(vertices):
        raise ValueError("Vertex index out of range")

    if not np.allclose(data[:, 1], 0.0):
        raise ValueError("Wake is not on waterline")

    if np.min(data[:, 6:8]) < 0.0:
        raise ValueError("Invalid texture coordinates")

    if np.max(data[:, 6:8]) > 1.0:
        raise ValueError("Invalid texture coordinates")

    with Image.open(texture) as image:

        image.load()

        if image.mode != "RGBA":
            raise ValueError("Invalid texture mode")

        if image.size != (
            TEXTURE_WIDTH,
            TEXTURE_HEIGHT
        ):
            raise ValueError("Invalid texture size")

        alpha = np.asarray(
            image.getchannel("A")
        )

    coverage = (
        (alpha >= 39).mean() * 100.0
    )

    if not 15.0 <= coverage <= 90.0:
        raise ValueError(
            f"Unexpected foam coverage: {coverage:.1f}%"
        )

    return coverage


# ============================================================
# Generate individual vessel resources
# ============================================================

def generate(vessel, output):

    model = ROOT / vessel["model"]

    output.mkdir(
        parents=True,
        exist_ok=True
    )

    vertices, triangles = read_obj(model)

    segments = waterline_segments(
        vertices,
        triangles
    )

    (
        profile,
        bow_z,
        stern_z,
        beam,
        bow_length
    ) = extract_bow_profile(segments)

    full_profile = hull_profile(
        segments,
        float(vessel["length_m"])
    )

    # Include the exact bow profile in the preview.
    # The original side profile begins at 2% length.

    full_profile = np.vstack((
        profile,
        full_profile[
            full_profile[:, 0] > profile[-1, 0]
        ],
        np.array([[
            stern_z,
            *waterline_at_z(segments, stern_z)
        ]])
    ))

    wake_vertices, indices, strips = build_geometry(
        profile,
        beam,
        bow_length
    )

    obj = output / (
        f"{model.stem}_bow_wake.obj"
    )

    texture = output / (
        f"{model.stem}_bow_wake.png"
    )

    preview = output / (
        f"{model.stem}_bow_wake_preview.png"
    )

    create_texture(texture)

    coverage = validate(
        wake_vertices,
        indices,
        texture
    )

    write_obj(
        obj,
        texture,
        wake_vertices,
        indices
    )

    create_preview(
        preview,
        profile,
        full_profile,
        wake_vertices,
        indices,
        beam,
        vessel["name"]
    )

    print(f"Bow waterline Z:    {bow_z:.2f} m")
    print(f"Stern waterline Z:  {stern_z:.2f} m")
    print(f"Waterline length:   {stern_z-bow_z:.2f} m")
    print(f"Waterline beam:     {beam:.2f} m")
    print(f"Bow foam length:    {bow_length:.2f} m")
    print(f"Forward extension:  {beam*FORWARD_FACTOR:.2f} m")
    print(f"Lateral extension:  {beam*LATERAL_FACTOR:.2f} m")
    print(f"Wake start Z:       {min(v[2] for v in wake_vertices):.2f} m")
    print(f"Wake end Z:         {max(v[2] for v in wake_vertices):.2f} m")
    print(f"Wake vertices:      {len(wake_vertices)}")
    print(f"Wake triangles:     {len(indices)//3}")
    print(f"Foam coverage:      {coverage:.1f}%")

    print(f"Generated: {obj.name}")
    print(f"Generated: {texture.name}")
    print(f"Generated: {preview.name}")


# ============================================================
# Command line interface
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="Generate individual vessel bow foam"
    )

    selection = parser.add_mutually_exclusive_group(
        required=True
    )

    selection.add_argument("--ship-id")

    selection.add_argument(
        "--all",
        action="store_true"
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True
    )

    args = parser.parse_args()

    with (ROOT / "ships.csv").open(
        encoding="utf-8-sig",
        newline=""
    ) as file:

        vessels = list(
            csv.DictReader(file)
        )

    matched = 0
    generated = 0
    failed = 0

    for vessel in vessels:

        if args.ship_id and (
            vessel["ship_id"] != args.ship_id
        ):
            continue

        if vessel["enabled"].strip() != "1":
            continue

        if vessel["wake_enabled"].strip() != "1":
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
                args.output
            )

            generated += 1

        except Exception as error:

            failed += 1
            print(f"FAILED: {error}")

    print()
    print("===== GENERATION SUMMARY =====")
    print(f"Matched:   {matched}")
    print(f"Generated: {generated}")
    print(f"Failed:    {failed}")

    return 1 if failed or not matched else 0


if __name__ == "__main__":
    raise SystemExit(main())
