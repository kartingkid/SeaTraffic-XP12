#!/usr/bin/env python3

"""
SeaTraffic individual vessel icon generator.

Renders X-Plane OBJ8 vessel models and their textures
into transparent PNG map icons.

Dependencies:
    numpy
    Pillow
"""

import argparse
import csv
from pathlib import Path

import numpy as np
from PIL import Image


WIDTH = 320
HEIGHT = 240
SUPERSAMPLE = 3

AZIMUTH = 55.0
ELEVATION = 23.0
PADDING = 16

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESOURCE_ROOT = PROJECT_ROOT / "SeaTraffic"


def normalise(vector):
    vector = np.asarray(vector, dtype=np.float64)
    length = np.linalg.norm(vector)

    if length < 1e-12:
        raise ValueError("Cannot normalise zero-length vector")

    return vector / length


def load_obj(path):
    vertices = []
    indices = []
    batches = []
    texture_name = None
    point_counts = None

    supported = {
        "I", "A", "800", "OBJ",
        "TEXTURE", "POINT_COUNTS",
        "VT", "IDX", "IDX10", "TRIS",
        "ATTR_shiny_rat"
    }

    for line_number, line in enumerate(
        path.read_text(encoding="utf-8-sig").splitlines(),
        start=1
    ):
        line = line.split("#", 1)[0].strip()

        if not line:
            continue

        fields = line.split()
        command = fields[0]

        if command not in supported:
            raise ValueError(
                f"{path.name}:{line_number}: "
                f"Unsupported OBJ command {command}"
            )

        if command == "TEXTURE":
            texture_name = line.split(None, 1)[1]

        elif command == "POINT_COUNTS":
            point_counts = tuple(map(int, fields[1:]))

        elif command == "VT":
            values = list(map(float, fields[1:]))

            if len(values) != 8:
                raise ValueError("Invalid VT record")

            vertices.append(values)

        elif command in ("IDX", "IDX10"):
            values = list(map(int, fields[1:]))

            expected = 1 if command == "IDX" else 10

            if len(values) != expected:
                raise ValueError("Invalid index record")

            indices.extend(values)

        elif command == "TRIS":
            start, count = map(int, fields[1:3])
            batches.append((start, count))

    if not vertices or not indices or not batches:
        raise ValueError(f"No renderable geometry: {path}")

    if not texture_name:
        raise ValueError(f"No texture declared: {path}")

    vertices = np.asarray(vertices, dtype=np.float64)
    indices = np.asarray(indices, dtype=np.int64)

    if not np.all(np.isfinite(vertices)):
        raise ValueError("Non-finite vertex data")

    if indices.min() < 0 or indices.max() >= len(vertices):
        raise ValueError("Vertex index outside geometry")

    if point_counts is not None:
        if len(point_counts) != 4:
            raise ValueError("Invalid POINT_COUNTS")

        if point_counts[0] != len(vertices):
            raise ValueError("Vertex count mismatch")

        if point_counts[3] != len(indices):
            raise ValueError("Index count mismatch")

    triangles = []

    for start, count in batches:
        if (
            start < 0
            or count <= 0
            or count % 3
            or start + count > len(indices)
        ):
            raise ValueError("Invalid TRIS range")

        triangles.append(
            indices[start:start + count].reshape(-1, 3)
        )

    triangles = np.concatenate(triangles, axis=0)

    texture_path = path.parent / texture_name

    with Image.open(texture_path) as image:
        texture = np.asarray(
            image.convert("RGBA"),
            dtype=np.float32
        ) / 255.0

    return vertices, triangles, texture


def project_vertices(positions, azimuth, elevation):
    az = np.radians(azimuth)
    el = np.radians(elevation)

    # X-Plane OBJ8 coordinates:
    # X = lateral, Y = vertical, Z = longitudinal.
    # The catalogue models have their bow towards -Z.

    camera = normalise([
        np.sin(az) * np.cos(el),
        np.sin(el),
        -np.cos(az) * np.cos(el)
    ])

    right = normalise(
        np.cross([0.0, 1.0, 0.0], camera)
    )

    up = normalise(np.cross(camera, right))

    x = positions @ right
    y = positions @ up
    depth = positions @ camera

    return x, y, depth, camera


def sample_texture(texture, u, v):
    height, width = texture.shape[:2]

    # OBJ8 UV origin is bottom-left.
    tx = np.clip(u, 0.0, 1.0) * (width - 1)
    ty = (1.0 - np.clip(v, 0.0, 1.0)) * (height - 1)

    x0 = np.floor(tx).astype(np.int32)
    y0 = np.floor(ty).astype(np.int32)

    x1 = np.minimum(x0 + 1, width - 1)
    y1 = np.minimum(y0 + 1, height - 1)

    fx = (tx - x0)[..., None]
    fy = (ty - y0)[..., None]

    top = (
        texture[y0, x0] * (1.0 - fx)
        + texture[y0, x1] * fx
    )

    bottom = (
        texture[y1, x0] * (1.0 - fx)
        + texture[y1, x1] * fx
    )

    return top * (1.0 - fy) + bottom * fy


def render_icon(vertices, triangles, texture,
                azimuth=AZIMUTH, elevation=ELEVATION):

    width = WIDTH * SUPERSAMPLE
    height = HEIGHT * SUPERSAMPLE
    padding = PADDING * SUPERSAMPLE

    positions = vertices[:, :3]
    normals = vertices[:, 3:6]
    uv = vertices[:, 6:8]

    x, y, depth, camera = project_vertices(
        positions, azimuth, elevation
    )

    span_x = max(float(np.ptp(x)), 1e-9)
    span_y = max(float(np.ptp(y)), 1e-9)

    scale = min(
        (width - 2 * padding) / span_x,
        (height - 2 * padding) / span_y
    )

    centre_x = (x.min() + x.max()) / 2.0
    centre_y = (y.min() + y.max()) / 2.0

    screen = np.column_stack((
        (x - centre_x) * scale + width / 2.0,
        -(y - centre_y) * scale + height / 2.0
    ))

    canvas = np.zeros(
        (height, width, 4),
        dtype=np.uint8
    )

    zbuffer = np.full(
        (height, width),
        -np.inf,
        dtype=np.float64
    )

    light = normalise(
        camera * 0.55 + np.array([0.0, 1.0, 0.0])
    )

    for triangle in triangles:

        p = screen[triangle]
        z = depth[triangle]
        n = normals[triangle]
        t = uv[triangle]

        x0 = max(0, int(np.floor(p[:, 0].min())))
        x1 = min(width - 1, int(np.ceil(p[:, 0].max())))

        y0 = max(0, int(np.floor(p[:, 1].min())))
        y1 = min(height - 1, int(np.ceil(p[:, 1].max())))

        if x0 > x1 or y0 > y1:
            continue

        ax, ay = p[0]
        bx, by = p[1]
        cx, cy = p[2]

        denominator = (
            (by - cy) * (ax - cx)
            + (cx - bx) * (ay - cy)
        )

        if abs(denominator) < 1e-10:
            continue

        yy, xx = np.mgrid[
            y0:y1 + 1,
            x0:x1 + 1
        ]

        px = xx + 0.5
        py = yy + 0.5

        w0 = (
            (by - cy) * (px - cx)
            + (cx - bx) * (py - cy)
        ) / denominator

        w1 = (
            (cy - ay) * (px - cx)
            + (ax - cx) * (py - cy)
        ) / denominator

        w2 = 1.0 - w0 - w1

        inside = (
            (w0 >= -1e-7)
            & (w1 >= -1e-7)
            & (w2 >= -1e-7)
        )

        fragment_depth = (
            w0 * z[0]
            + w1 * z[1]
            + w2 * z[2]
        )

        depth_region = zbuffer[
            y0:y1 + 1,
            x0:x1 + 1
        ]

        visible = inside & (
            fragment_depth > depth_region
        )

        if not np.any(visible):
            continue

        rows, cols = np.where(visible)

        weights = np.column_stack((
            w0[visible],
            w1[visible],
            w2[visible]
        ))

        fragment_uv = weights @ t
        fragment_normals = weights @ n

        lengths = np.linalg.norm(
            fragment_normals,
            axis=1,
            keepdims=True
        )

        fragment_normals /= np.maximum(
            lengths, 1e-12
        )

        diffuse = np.clip(
            fragment_normals @ light,
            0.0,
            1.0
        )

        # Ambient lighting preserves darker hull details.
        brightness = 0.65 + 0.35 * diffuse

        colours = sample_texture(
            texture,
            fragment_uv[:, 0],
            fragment_uv[:, 1]
        )

        # Alpha-cutout handling for transparent texels.
        opaque = colours[:, 3] >= 0.5

        if not np.any(opaque):
            continue

        rows = rows[opaque]
        cols = cols[opaque]

        colours = colours[opaque]
        brightness = brightness[opaque]

        colours[:, :3] *= brightness[:, None]
        colours[:, 3] = 1.0

        rgba = np.clip(
            colours * 255.0 + 0.5,
            0,
            255
        ).astype(np.uint8)

        canvas[y0 + rows, x0 + cols] = rgba

        depth_region[rows, cols] = (
            fragment_depth[rows, cols]
        )

    image = Image.fromarray(canvas)

    image = image.resize(
        (WIDTH, HEIGHT),
        Image.Resampling.LANCZOS
    )

    if image.getchannel("A").getbbox() is None:
        raise ValueError("Rendered icon is completely transparent")

    return image


def generate_icon(model, output, azimuth, elevation):

    vertices, triangles, texture = load_obj(model)

    image = render_icon(
        vertices,
        triangles,
        texture,
        azimuth,
        elevation
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary = output.with_suffix(".tmp")

    image.save(temporary, format="PNG")
    temporary.replace(output)

    print(
        f"Generated: {output.name} | "
        f"{len(vertices)} vertices | "
        f"{len(triangles)} triangles | "
        f"{WIDTH}x{HEIGHT} RGBA"
    )


def main():

    parser = argparse.ArgumentParser(
        description="Generate SeaTraffic vessel map icons"
    )

    parser.add_argument(
        "--ship-id",
        help="Generate only the specified catalogue vessel"
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace existing individual icons"
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Optional separate preview output directory"
    )

    parser.add_argument(
        "--azimuth",
        type=float,
        default=AZIMUTH
    )

    parser.add_argument(
        "--elevation",
        type=float,
        default=ELEVATION
    )

    args = parser.parse_args()

    catalogue = RESOURCE_ROOT / "ships.csv"

    generated = 0
    skipped = 0
    failed = 0
    matched = 0

    with catalogue.open(
        encoding="utf-8-sig",
        newline=""
    ) as handle:

        reader = csv.DictReader(handle)

        for vessel in reader:

            ship_id = vessel["ship_id"].strip()

            if args.ship_id and ship_id != args.ship_id:
                continue

            matched += 1

            if vessel["enabled"].strip() != "1":
                print(f"Skipped disabled vessel: {ship_id}")
                skipped += 1
                continue

            model = RESOURCE_ROOT / vessel["model"].strip()

            output = model.with_name(
                model.stem + "_icon.png"
            )

            if args.output_dir:
                output = args.output_dir / output.name

            if output.exists() and not args.force:
                print(f"Skipped existing: {output.name}")
                skipped += 1
                continue

            print(
                f"\n{ship_id}: "
                f"{vessel['name']}"
            )

            try:
                generate_icon(
                    model,
                    output,
                    args.azimuth,
                    args.elevation
                )

                generated += 1

            except Exception as error:
                print(f"ERROR: {error}")
                failed += 1

    print("\n===== GENERATION SUMMARY =====")
    print(f"Matched:   {matched}")
    print(f"Generated: {generated}")
    print(f"Skipped:   {skipped}")
    print(f"Failed:    {failed}")

    if matched == 0:
        raise SystemExit("No matching catalogue vessel")

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
