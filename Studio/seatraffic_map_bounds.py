"""Safe map display boundaries for SeaTraffic Studio.

Only map display coordinates are constrained.
Stored route geometry is never modified.
"""

import math

MERCATOR_LIMIT = 85.05112878


def padded_bounds(s, w, n, e, minimum=0.02, fraction=0.08):
    """Return valid top-left and bottom-right map coordinates."""

    s, w, n, e = map(float, (s, w, n, e))

    if not all(math.isfinite(v) for v in (s, w, n, e)):
        raise ValueError("Non-finite map boundary")

    if s > n or w > e:
        raise ValueError("Incorrect map boundary order")

    lat_pad = max(minimum, (n - s) * fraction)
    lon_pad = max(minimum, (e - w) * fraction)

    north = min(MERCATOR_LIMIT, max(-MERCATOR_LIMIT, n + lat_pad))
    south = min(MERCATOR_LIMIT, max(-MERCATOR_LIMIT, s - lat_pad))

    west = min(180.0, max(-180.0, w - lon_pad))
    east = min(180.0, max(-180.0, e + lon_pad))

    # Ensure a non-zero display extent at projection limits.
    if north <= south:
        if north >= MERCATOR_LIMIT:
            south = north - minimum
        else:
            north = south + minimum

    if east <= west:
        if east >= 180.0:
            west = east - minimum
        else:
            east = west + minimum

    return (north, west), (south, east)


def fit_route_bounds(
    widget, s, w, n, e, minimum=0.02, fraction=0.08
):
    """Fit a map widget using safe geographical boundaries."""

    top_left, bottom_right = padded_bounds(
        s, w, n, e, minimum, fraction
    )

    widget.fit_bounding_box(top_left, bottom_right)
