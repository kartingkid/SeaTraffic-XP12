#!/usr/bin/env python3

import math

from dataclasses import dataclass
from pathlib import Path


VERSION = "H2.3f.1"

LIGHT_NAMES = {
    "port": "Port navigation",
    "starboard": "Starboard navigation",
    "forward_masthead": "Forward masthead",
    "aft_masthead": "Aft masthead",
    "stern": "Stern navigation",
    "all_round_white": "All-round white",
}

CENTRED_LIGHTS = (
    "forward_masthead",
    "aft_masthead",
    "stern",
)


@dataclass(frozen=True)
class ValidationRules:

    mounting_allowance: float = 1.0
    centreline_tolerance: float = 0.01
    symmetry_tolerance: float = 0.05
    stern_fraction: float = 0.10
    waterline: float = 0.0


@dataclass(frozen=True)
class Finding:

    severity: str
    light: str
    code: str
    message: str


def read_bounds(filename):

    minimum = [math.inf] * 3
    maximum = [-math.inf] * 3

    count = 0

    with Path(filename).open(
        encoding="utf-8",
        errors="replace"
    ) as handle:

        for line in handle:

            parts = line.split()

            if not parts or parts[0] != "VT":
                continue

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

            for axis in range(3):

                minimum[axis] = min(
                    minimum[axis],
                    point[axis]
                )

                maximum[axis] = max(
                    maximum[axis],
                    point[axis]
                )

            count += 1

    if count == 0:

        raise ValueError(
            "No OBJ8 vertices found"
        )

    return tuple(minimum), tuple(maximum)


def validate_lighting(
    lights,
    bounds,
    mirror_navigation=False,
    keep_centred=False,
    rules=None,
    known_orientation=True
):

    if rules is None:
        rules = ValidationRules()

    findings = []

    minimum, maximum = bounds

    valid_positions = {}

    def add(severity, light, code, message):

        findings.append(
            Finding(
                severity,
                light,
                code,
                message
            )
        )

    if not isinstance(lights, dict):

        add(
            "ERROR",
            "configuration",
            "INVALID_STRUCTURE",
            "Lighting configuration is not a dictionary."
        )

        return findings

    for key in lights:

        if key not in LIGHT_NAMES:

            add(
                "ERROR",
                key,
                "UNKNOWN_LIGHT",
                "Unrecognised light type."
            )

    for key, name in LIGHT_NAMES.items():

        start = len(findings)

        if key not in lights:

            add(
                "ERROR",
                key,
                "MISSING_FIELD",
                f"{name}: configuration field missing."
            )

            continue

        position = lights[key]

        if position is None:

            if key == "all_round_white":

                add(
                    "OPTIONAL",
                    key,
                    "OPTIONAL_DISABLED",
                    "Optional all-round white light not enabled."
                )

            else:

                add(
                    "WARNING",
                    key,
                    "LIGHT_NOT_POSITIONED",
                    f"{name} has not been positioned."
                )

            continue

        if (
            not isinstance(position, (list, tuple))
            or len(position) != 3
            or not all(
                type(value) in (int, float)
                and math.isfinite(value)
                for value in position
            )
        ):

            add(
                "ERROR",
                key,
                "INVALID_COORDINATES",
                f"{name}: invalid numerical coordinates."
            )

            continue

        x, y, z = position

        valid_positions[key] = position

        outside = []

        for axis, label in enumerate("XYZ"):

            low = (
                minimum[axis]
                - rules.mounting_allowance
            )

            high = (
                maximum[axis]
                + rules.mounting_allowance
            )

            if not low <= position[axis] <= high:

                outside.append(label)

        if outside:

            add(
                "WARNING",
                key,
                "OUTSIDE_GEOMETRY",
                f"{name} exceeds vessel bounds "
                f"on axis {', '.join(outside)}."
            )

        if known_orientation:

            if y < rules.waterline:

                add(
                    "WARNING",
                    key,
                    "BELOW_WATERLINE",
                    f"{name} is below the nominal waterline."
                )

            if key == "port" and x >= 0:

                add(
                    "WARNING",
                    key,
                    "PORT_WRONG_SIDE",
                    "Port light is not on the port side."
                )

            if key == "starboard" and x <= 0:

                add(
                    "WARNING",
                    key,
                    "STARBOARD_WRONG_SIDE",
                    "Starboard light is not on the starboard side."
                )

            if (
                keep_centred
                and key in CENTRED_LIGHTS
                and abs(x) > rules.centreline_tolerance
            ):

                add(
                    "WARNING",
                    key,
                    "CENTRELINE_MISMATCH",
                    f"{name} is not centred "
                    "although centreline locking is enabled."
                )

            if key == "stern":

                length = maximum[2] - minimum[2]

                stern_start = (
                    maximum[2]
                    - length * rules.stern_fraction
                )

                if z < stern_start:

                    add(
                        "WARNING",
                        key,
                        "STERN_TOO_FAR_FORWARD",
                        "Stern light is outside the expected "
                        "rear positioning zone."
                    )

        if len(findings) == start:

            add(
                "VALID",
                key,
                "POSITION_VALID",
                f"{name} passes individual position checks."
            )

    if not known_orientation:

        add(
            "WARNING",
            "configuration",
            "UNKNOWN_ORIENTATION",
            "Vessel family orientation is unverified. "
            "Directional and waterline checks were skipped."
        )

        return findings

    port = valid_positions.get("port")
    starboard = valid_positions.get("starboard")

    if mirror_navigation:

        if port is None or starboard is None:

            add(
                "WARNING",
                "navigation_pair",
                "MIRROR_PAIR_INCOMPLETE",
                "Mirroring is enabled but the navigation "
                "light pair is incomplete."
            )

        else:

            differences = (
                abs(port[0] + starboard[0]),
                abs(port[1] - starboard[1]),
                abs(port[2] - starboard[2]),
            )

            if max(differences) > rules.symmetry_tolerance:

                add(
                    "WARNING",
                    "navigation_pair",
                    "MIRROR_MISMATCH",
                    "Navigation lights are not symmetrical "
                    "although mirroring is enabled."
                )

    forward = valid_positions.get(
        "forward_masthead"
    )

    aft = valid_positions.get(
        "aft_masthead"
    )

    if forward is not None and aft is not None:

        if forward[2] >= aft[2]:

            add(
                "WARNING",
                "masthead_pair",
                "MASTHEAD_ORDER",
                "Forward masthead is not ahead "
                "of the aft masthead."
            )

        if aft[1] <= forward[1]:

            add(
                "WARNING",
                "masthead_pair",
                "MASTHEAD_HEIGHT",
                "Aft masthead is not higher "
                "than the forward masthead."
            )

    return findings


def summarise(findings):

    return {
        severity: sum(
            item.severity == severity
            for item in findings
        )
        for severity in (
            "VALID",
            "OPTIONAL",
            "WARNING",
            "ERROR",
        )
    }
