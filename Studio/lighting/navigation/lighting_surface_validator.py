#!/usr/bin/env python3

import math

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from lighting_validator import (
    Finding,
    LIGHT_NAMES,
)


VERSION = "H2.3f.2"


@dataclass(frozen=True)
class SurfaceRules:

    close_distance: float = 0.5
    mounting_distance: float = 1.0
    detached_distance: float = 2.0


def subtract(a, b):

    return (
        a[0] - b[0],
        a[1] - b[1],
        a[2] - b[2],
    )


def add(a, b):

    return (
        a[0] + b[0],
        a[1] + b[1],
        a[2] + b[2],
    )


def multiply(a, value):

    return (
        a[0] * value,
        a[1] * value,
        a[2] * value,
    )


def dot(a, b):

    return (
        a[0] * b[0]
        + a[1] * b[1]
        + a[2] * b[2]
    )


def cross(a, b):

    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def distance_squared(a, b):

    delta = subtract(a, b)

    return dot(delta, delta)


def closest_segment(point, a, b):

    ab = subtract(b, a)

    length_squared = dot(ab, ab)

    if length_squared == 0.0:
        return a

    t = dot(
        subtract(point, a),
        ab
    ) / length_squared

    t = max(0.0, min(1.0, t))

    return add(a, multiply(ab, t))


def closest_triangle(point, a, b, c):

    ab = subtract(b, a)
    ac = subtract(c, a)

    normal = cross(ab, ac)

    normal_squared = dot(
        normal,
        normal
    )

    # Project onto the triangle plane.
    # If the projection lies inside the face,
    # it is the closest point on that triangle.

    if normal_squared > 1e-24:

        ap = subtract(point, a)

        scale = (
            dot(ap, normal)
            / normal_squared
        )

        projected = subtract(
            point,
            multiply(normal, scale)
        )

        v = subtract(projected, a)

        d00 = dot(ab, ab)
        d01 = dot(ab, ac)
        d11 = dot(ac, ac)
        d20 = dot(v, ab)
        d21 = dot(v, ac)

        denominator = (
            d00 * d11
            - d01 * d01
        )

        if denominator > 1e-24:

            u = (
                d11 * d20
                - d01 * d21
            ) / denominator

            w = (
                d00 * d21
                - d01 * d20
            ) / denominator

            if (
                u >= 0.0
                and w >= 0.0
                and u + w <= 1.0
            ):

                return projected

    # Outside the face, or degenerate triangle:
    # the closest point must lie on an edge.

    candidates = (
        closest_segment(point, a, b),
        closest_segment(point, b, c),
        closest_segment(point, c, a),
    )

    return min(
        candidates,
        key=lambda candidate: distance_squared(
            point,
            candidate
        )
    )


class VesselSurface:

    def __init__(self, filename):

        self.filename = Path(filename)

        vertices = []
        indices = []
        draws = []

        with self.filename.open(
            encoding="utf-8"
        ) as handle:

            for line in handle:

                parts = line.split(
                    "#", 1
                )[0].split()

                if not parts:
                    continue

                command = parts[0]

                if command == "VT":

                    if len(parts) < 4:

                        raise ValueError(
                            "Invalid OBJ8 vertex"
                        )

                    point = tuple(
                        float(value)
                        for value in parts[1:4]
                    )

                    if not all(
                        math.isfinite(value)
                        for value in point
                    ):

                        raise ValueError(
                            "Non-finite OBJ8 vertex"
                        )

                    vertices.append(point)

                elif command in ("IDX", "IDX10"):

                    indices.extend(
                        int(value)
                        for value in parts[1:]
                    )

                elif command == "TRIS":

                    draws.append(
                        (
                            int(parts[1]),
                            int(parts[2])
                        )
                    )

                elif command.startswith("ANIM"):

                    raise ValueError(
                        "Animated geometry is not supported "
                        "by this static surface validator"
                    )

        self.triangles = []

        for offset, count in draws:

            if (
                offset < 0
                or count < 0
                or count % 3
                or offset + count > len(indices)
            ):

                raise ValueError(
                    "Invalid OBJ8 TRIS range"
                )

            for index in range(
                offset,
                offset + count,
                3
            ):

                triangle_indices = indices[
                    index:index + 3
                ]

                if any(
                    value < 0
                    or value >= len(vertices)
                    for value in triangle_indices
                ):

                    raise ValueError(
                        "Invalid triangle vertex index"
                    )

                triangle = tuple(
                    vertices[value]
                    for value in triangle_indices
                )

                self.triangles.append(triangle)

        if not self.triangles:

            raise ValueError(
                "No drawn vessel triangles found"
            )

        self.triangles = tuple(
            self.triangles
        )

    @lru_cache(maxsize=2048)
    def nearest(self, point):

        best_distance = math.inf
        best_point = None

        for a, b, c in self.triangles:

            candidate = closest_triangle(
                point,
                a,
                b,
                c
            )

            squared = distance_squared(
                point,
                candidate
            )

            if squared < best_distance:

                best_distance = squared
                best_point = candidate

            if best_distance == 0.0:
                break

        return (
            math.sqrt(best_distance),
            best_point
        )


def surface_result(distance, rules=None):

    if rules is None:
        rules = SurfaceRules()

    if distance <= rules.close_distance:

        return (
            "VALID",
            "SURFACE_CLOSE",
            "close to vessel surface"
        )

    if distance <= rules.mounting_distance:

        return (
            "VALID",
            "SURFACE_ALLOWANCE",
            "within mounting allowance"
        )

    if distance <= rules.detached_distance:

        return (
            "WARNING",
            "SURFACE_REVIEW",
            "check mounting position"
        )

    return (
        "WARNING",
        "SURFACE_DETACHED",
        "light detached from vessel surface"
    )


def combine_surface_findings(
    base_findings,
    lights,
    surface,
    rules=None
):

    results = list(base_findings)

    for key, name in LIGHT_NAMES.items():

        position = lights.get(key)

        if (
            position is None
            or not isinstance(position, (list, tuple))
            or len(position) != 3
            or not all(
                type(value) in (int, float)
                and math.isfinite(value)
                for value in position
            )
        ):

            continue

        distance, nearest = surface.nearest(
            tuple(position)
        )

        severity, code, description = (
            surface_result(distance, rules)
        )

        # Replace the original individual VALID
        # finding rather than counting a light twice.

        results = [
            item
            for item in results
            if not (
                item.light == key
                and item.code == "POSITION_VALID"
            )
        ]

        existing_problem = any(
            item.light == key
            and item.severity in (
                "ERROR",
                "WARNING"
            )
            for item in results
        )

        if (
            severity == "VALID"
            and existing_problem
        ):

            continue

        results.append(
            Finding(
                severity,
                key,
                code,
                f"{name}: {distance:.3f} m from "
                f"nearest vessel surface; "
                f"{description}."
            )
        )

    return results
