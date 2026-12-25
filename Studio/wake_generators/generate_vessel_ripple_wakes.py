#!/usr/bin/env python3

"""
SeaTraffic v3.0
Individual outward-spreading ripple wake generator.

Stage 54F.4b.2

Generates independent port and starboard ripple objects
with three stages of dissipation.

Objects use a local ripple origin, NOT the vessel origin.

The C plugin will subsequently control:
    - world-space placement
    - outward propagation
    - generation interval
    - lifetime
    - dissipation stage
"""

import argparse
import csv
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .generate_vessel_side_wakes import (
    read_obj,
    waterline_segments,
    write_obj,
)

ROOT = Path(__file__).resolve().parents[1] / "SeaTraffic"


# ============================================================
# Adjustable ripple parameters
# ============================================================

RIPPLE_INTERVAL = 2.0
RIPPLE_LIFETIME = 24.0
PROPAGATION_SPEED = 1.5

RIPPLE_LENGTH_FACTOR = 1.00
RIPPLE_WIDTH_FACTOR = 0.10
REARWARD_FACTOR = 0.65
CURVATURE_FACTOR = 0.30

STATIONS = 48

TEXTURE_WIDTH = 128
TEXTURE_HEIGHT = 512

FADE_STAGES = (
    {
        "opacity": 0.90,
        "width": 1.00,
        "length": 1.00,
        "colour": (240, 250, 255),
    },
    {
        "opacity": 0.65,
        "width": 1.15,
        "length": 1.15,
        "colour": (190, 224, 237),
    },
    {
        "opacity": 0.40,
        "width": 1.30,
        "length": 1.30,
        "colour": (145, 190, 211),
    },
)


# ============================================================
# Actual vessel waterline dimensions
# ============================================================

def vessel_dimensions(model):

    vertices, triangles = read_obj(model)

    segments = waterline_segments(
        vertices,
        triangles
    )

    points = np.asarray([
        point
        for segment in segments
        for point in segment
    ], dtype=float)

    if points.ndim != 2 or points.shape[1] != 3:
        raise ValueError("Invalid waterline geometry")

    if not np.isfinite(points).all():
        raise ValueError("Non-finite waterline coordinates")

    bow_z = float(points[:, 2].min())
    stern_z = float(points[:, 2].max())

    length = stern_z - bow_z

    beam = float(
        points[:, 0].max()
        - points[:, 0].min()
    )

    if length <= 0 or beam <= 0:
        raise ValueError("Invalid vessel dimensions")

    return bow_z, stern_z, length, beam


# ============================================================
# Curved ripple geometry
# ============================================================

def build_geometry(beam, side, stage):

    settings = FADE_STAGES[stage]

    length = (
        beam
        * RIPPLE_LENGTH_FACTOR
        * settings["length"]
    )

    width = (
        beam
        * RIPPLE_WIDTH_FACTOR
        * settings["width"]
    )

    vertices = []
    indices = []

    for i in range(STATIONS):

        t = i / (STATIONS - 1)

        # Ripple extends outwards and rearwards.
        # X = lateral direction.
        # Z = rearward direction.

        x = side * length * t

        z = length * (
            REARWARD_FACTOR * t
            + CURVATURE_FACTOR * t * t
        )

        dx = side * length

        dz = length * (
            REARWARD_FACTOR
            + 2.0 * CURVATURE_FACTOR * t
        )

        magnitude = np.hypot(dx, dz)

        nx = -dz / magnitude
        nz = dx / magnitude

        # Narrow the crest towards both ends.

        taper = (
            0.20
            + 0.80 * np.sin(np.pi * t) ** 0.65
        )

        half_width = width * taper / 2.0

        for edge, u in ((-1, 0.0), (1, 1.0)):

            vertices.append((
                x + edge * nx * half_width,
                0.0,
                z + edge * nz * half_width,
                0.0, 1.0, 0.0,
                u, t
            ))

    for i in range(STATIONS - 1):

        a = i * 2
        b = a + 1
        c = a + 2
        d = a + 3

        indices.extend((
            a, b, c,
            b, d, c
        ))

    return vertices, indices


# ============================================================
# Ripple crest texture
# ============================================================

def create_texture(path, stage):

    settings = FADE_STAGES[stage]

    width = TEXTURE_WIDTH
    height = TEXTURE_HEIGHT

    rng = np.random.default_rng(54)

    noise = rng.random((48, 12))

    noise_image = Image.fromarray(
        (noise * 255).astype(np.uint8)
    )

    noise_image = noise_image.resize(
        (width, height),
        Image.Resampling.BICUBIC
    )

    noise = (
        np.asarray(noise_image, dtype=float)
        / 255.0
    )

    u = np.linspace(
        0.0, 1.0, width
    )[None, :]

    v = np.linspace(
        0.0, 1.0, height
    )[:, None]

    # Irregular crest centre.

    centre = (
        0.50
        + 0.06 * np.sin(v * 31.0)
        + 0.025 * np.sin(v * 79.0)
    )

    distance = u - centre

    # Main narrow crest.

    crest = np.exp(
        -(distance / 0.30) ** 2
    )

    # Taper both ends.

    longitudinal = (
        np.sin(np.pi * v) ** 0.65
    )

    turbulence = (
        0.45 + 0.55 * noise
    )

    alpha = (
        settings["opacity"]
        * crest
        * longitudinal
        * turbulence
    )

    # Subtle blue/white variation.

    base_colour = np.array(
        settings["colour"],
        dtype=float
    )

    white = np.array(
        [255, 255, 255],
        dtype=float
    )

    brightness = (
        noise * 0.35
        * (1.0 - stage * 0.20)
    )

    rgb = (
        base_colour
        + brightness[:, :, None]
        * (white - base_colour)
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
# Validate resources
# ============================================================

def validate(vertices, indices, texture):

    data = np.asarray(vertices, dtype=float)

    if data.shape != (STATIONS * 2, 8):
        raise ValueError("Invalid vertex structure")

    if not np.isfinite(data).all():
        raise ValueError("Non-finite geometry")

    if not np.allclose(data[:, 1], 0.0):
        raise ValueError("Invalid waterline height")

    if len(indices) != (STATIONS - 1) * 6:
        raise ValueError("Invalid index count")

    if min(indices) < 0 or max(indices) >= len(vertices):
        raise ValueError("Invalid vertex indices")

    if data[:, 6:8].min() < 0:
        raise ValueError("Invalid UV coordinates")

    if data[:, 6:8].max() > 1:
        raise ValueError("Invalid UV coordinates")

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

    if coverage <= 0:
        raise ValueError(
            "Ripple invisible at alpha cutoff"
        )

    return coverage, int(alpha.max())


# ============================================================
# Combined ripple geometry preview
# ============================================================

def create_preview(path, name, beam, length, speed):

    image = Image.new(
        "RGB",
        (1400, 800),
        "#30536b"
    )

    draw = ImageDraw.Draw(image)

    travel = speed * RIPPLE_LIFETIME

    max_outward = (
        beam / 2
        + beam * RIPPLE_LENGTH_FACTOR * 1.30
        + PROPAGATION_SPEED * RIPPLE_LIFETIME
    )

    max_z = max(
        length,
        travel + beam
    )

    scale = min(
        1150 / max_z,
        320 / max_outward
    )

    def project(x, z):

        return (
            100 + z * scale,
            400 + x * scale
        )

    # Simplified vessel outline.
    # This is a movement preview, not a hull mesh render.

    hull = [
        project(0, 0),
        project(-beam * 0.35, length * 0.07),
        project(-beam / 2, length * 0.20),
        project(-beam / 2, length * 0.95),
        project(-beam * 0.40, length),
        project(beam * 0.40, length),
        project(beam / 2, length * 0.95),
        project(beam / 2, length * 0.20),
        project(beam * 0.35, length * 0.07),
    ]

    # Simulate previously generated ripple pairs
    # relative to the vessel's current position.

    for age in np.arange(
        0,
        RIPPLE_LIFETIME,
        RIPPLE_INTERVAL
    ):

        stage = min(
            2,
            int(age / 8.0)
        )

        rearward = (
            length * 0.10
            + speed * age
        )

        outward = (
            beam * 0.35
            + PROPAGATION_SPEED * age
        )

        colour = FADE_STAGES[stage]["colour"]

        for side in (-1, 1):

            vertices, indices = build_geometry(
                beam,
                side,
                stage
            )

            for i in range(0, len(indices), 3):

                polygon = []

                for index in indices[i:i + 3]:

                    vertex = vertices[index]

                    polygon.append(project(
                        vertex[0] + side * outward,
                        vertex[2] + rearward
                    ))

                draw.polygon(
                    polygon,
                    fill=colour
                )

    draw.polygon(
        hull,
        fill="#263747",
        outline="#d4e1e9"
    )

    draw.text(
        (20, 20),
        f"{name} - Outward-spreading ripple wake",
        fill="white"
    )

    draw.text(
        (20, 45),
        f"Waterline beam: {beam:.2f} m",
        fill="white"
    )

    draw.text(
        (20, 65),
        f"Vessel speed: {speed * 1.94384449:.2f} knots",
        fill="white"
    )

    draw.text(
        (20, 85),
        "Bow left | Stern right",
        fill="white"
    )

    draw.text(
        (20, 735),
        "Ripple interval: 2 seconds | Lifetime: 24 seconds",
        fill="white"
    )

    draw.text(
        (20, 755),
        "Outward propagation: 1.5 metres per second",
        fill="white"
    )

    draw.text(
        (20, 775),
        "Geometry and movement preview - texture not rendered",
        fill="white"
    )

    image.save(path)


# ============================================================
# Generate individual vessel resources
# ============================================================

def generate(vessel, output):

    model = ROOT / vessel["model"]

    bow_z, stern_z, length, beam = vessel_dimensions(
        model
    )

    speed = (
        float(vessel["speed_knots"])
        * 0.514444
    )

    output.mkdir(
        parents=True,
        exist_ok=True
    )

    print(f"Bow waterline Z:    {bow_z:.2f} m")
    print(f"Stern waterline Z:  {stern_z:.2f} m")
    print(f"Waterline length:   {length:.2f} m")
    print(f"Waterline beam:     {beam:.2f} m")
    print(f"Vessel speed:       {speed:.2f} m/s")
    print(f"Ripple length:      {beam * RIPPLE_LENGTH_FACTOR:.2f} m")
    print(f"Ripple width:       {beam * RIPPLE_WIDTH_FACTOR:.2f} m")
    print(f"Ripple spacing:     {speed * RIPPLE_INTERVAL:.2f} m")
    print(f"Maximum spread:     {PROPAGATION_SPEED * RIPPLE_LIFETIME:.2f} m")

    for stage in range(len(FADE_STAGES)):

        texture = output / (
            f"{model.stem}_ripple_{stage}.png"
        )

        create_texture(texture, stage)

        for side, label in (
            (-1, "port"),
            (1, "starboard")
        ):

            vertices, indices = build_geometry(
                beam,
                side,
                stage
            )

            coverage, maximum = validate(
                vertices,
                indices,
                texture
            )

            obj = output / (
                f"{model.stem}_ripple_{label}_{stage}.obj"
            )

            write_obj(
                obj,
                texture,
                vertices,
                indices
            )

            print(
                f"PASS | {label:9} | "
                f"Stage {stage} | "
                f"Vertices {len(vertices)} | "
                f"Triangles {len(indices)//3} | "
                f"Coverage {coverage:.1f}% | "
                f"Alpha max {maximum}"
            )

    preview = output / (
        f"{model.stem}_ripple_preview.png"
    )

    create_preview(
        preview,
        vessel["name"],
        beam,
        length,
        speed
    )

    print(f"Generated: {preview.name}")


# ============================================================
# Command line interface
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="Generate individual vessel ripple wakes"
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

        vessels = list(csv.DictReader(file))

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

            generate(vessel, args.output)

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
