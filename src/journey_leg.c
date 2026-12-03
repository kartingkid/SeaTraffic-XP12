#include <math.h>
#include <string.h>

#include "journey_leg.h"


int st_journey_leg_init(
    st_journey_leg_t *leg,
    double start_m,
    double end_m,
    double route_length_m,
    double cruise_speed_mps,
    double acceleration_mps2,
    double deceleration_mps2
)
{
    if (!leg)
        return 0;

    memset(leg, 0, sizeof(*leg));

    if (!isfinite(start_m) ||
        !isfinite(end_m) ||
        !isfinite(route_length_m) ||
        route_length_m <= 0.0 ||
        start_m < 0.0 ||
        end_m < 0.0 ||
        start_m > route_length_m ||
        end_m > route_length_m ||
        start_m == end_m)
    {
        return 0;
    }

    double length = fabs(end_m - start_m);

    if (!st_motion_profile_init(
            &leg->profile,
            length,
            cruise_speed_mps,
            acceleration_mps2,
            deceleration_mps2))
    {
        return 0;
    }

    leg->start_m = start_m;
    leg->end_m = end_m;
    leg->length_m = length;

    leg->direction =
        end_m > start_m ? 1 : -1;

    leg->valid = 1;

    return 1;
}


int st_journey_leg_init_wrapped(
    st_journey_leg_t *leg, double start_m, double end_m,
    double route_length_m, int direction, double cruise_speed_mps,
    double acceleration_mps2, double deceleration_mps2
)
{
    if (!leg) return 0;
    memset(leg, 0, sizeof(*leg));
    if (!isfinite(route_length_m) || route_length_m <= 0.0 ||
        !isfinite(start_m) || !isfinite(end_m) ||
        start_m < 0.0 || end_m < 0.0 ||
        start_m > route_length_m || end_m > route_length_m ||
        (direction != 1 && direction != -1)) return 0;
    /* Only accept genuine crossings, not ambiguous full laps. */
    if ((direction == 1 && start_m <= end_m) ||
        (direction == -1 && start_m >= end_m)) return 0;
    double length = direction == 1 ?
        (route_length_m - start_m) + end_m :
        start_m + (route_length_m - end_m);
    if (!isfinite(length) || length <= 0.0 ||
        !st_motion_profile_init(&leg->profile, length, cruise_speed_mps,
                                acceleration_mps2, deceleration_mps2)) return 0;
    leg->start_m = start_m;
    leg->end_m = end_m;
    leg->length_m = length;
    leg->direction = direction;
    leg->wrap_length_m = route_length_m;
    leg->valid = 1;
    return 1;
}


double st_journey_leg_position(
    const st_journey_leg_t *leg,
    double elapsed_sec
)
{
    if (!leg || !leg->valid)
        return 0.0;

    if (!isfinite(elapsed_sec) ||
        elapsed_sec <= 0.0)
    {
        return leg->start_m;
    }

    if (elapsed_sec >=
        leg->profile.total_time_sec)
    {
        return leg->end_m;
    }

    double travelled =
        st_motion_distance_at_time(
            &leg->profile,
            elapsed_sec
        );

    double position =
        leg->start_m +
        leg->direction * travelled;

    if (leg->wrap_length_m > 0.0) {
        double total = leg->wrap_length_m;
        if (position >= total) position -= total;
        if (position < 0.0) position += total;
        return position;
    }

    double lower =
        fmin(leg->start_m, leg->end_m);

    double upper =
        fmax(leg->start_m, leg->end_m);

    return fmax(lower, fmin(upper, position));
}


double st_journey_leg_speed(
    const st_journey_leg_t *leg,
    double elapsed_sec
)
{
    if (!leg || !leg->valid)
        return 0.0;

    return st_motion_speed_at_time(
        &leg->profile,
        elapsed_sec
    );
}


double st_journey_leg_time_at_position(
    const st_journey_leg_t *leg,
    double position_m
)
{
    if (!leg || !leg->valid ||
        !isfinite(position_m))
    {
        return 0.0;
    }

    double travelled =
        leg->direction *
        (position_m - leg->start_m);

    if (leg->wrap_length_m > 0.0) {
        /* Outside-leg positions have no unique inverse; clamp as before. */
        if (position_m == leg->start_m) return 0.0;
        if (position_m == leg->end_m) return leg->profile.total_time_sec;
        if (position_m < 0.0 || position_m > leg->wrap_length_m) return 0.0;
        if (travelled < 0.0) travelled += leg->wrap_length_m;
    }

    travelled = fmax(
        0.0,
        fmin(leg->length_m, travelled)
    );

    return st_motion_time_at_distance(
        &leg->profile,
        travelled
    );
}


int st_journey_leg_locate(
    const double *distances,
    size_t count,
    double position_m,
    int direction,
    size_t *segment_start,
    size_t *segment_end,
    double *offset_m
)
{
    if (!distances ||
        count < 2 ||
        !segment_start ||
        !segment_end ||
        !offset_m ||
        !isfinite(position_m) ||
        (direction != 1 && direction != -1))
    {
        return 0;
    }

    if (!isfinite(distances[0]) ||
        distances[0] != 0.0)
    {
        return 0;
    }

    /*
     * Validate cumulative route geometry.
     * Repeated distances are permitted.
     */

    for (size_t i = 1; i < count; i++)
    {
        if (!isfinite(distances[i]) ||
            distances[i] < distances[i - 1])
        {
            return 0;
        }
    }

    double total = distances[count - 1];

    if (total <= 0.0)
        return 0;

    position_m = fmax(
        0.0,
        fmin(total, position_m)
    );

    size_t lo = 0;
    size_t hi = count - 1;

    /*
     * Forward movement selects the segment
     * after an exact intermediate waypoint.
     *
     * Reverse movement selects the segment
     * before an exact intermediate waypoint.
     */

    while (hi - lo > 1)
    {
        size_t mid = lo + (hi - lo) / 2;

        if (distances[mid] < position_m ||
            (direction == 1 &&
             distances[mid] == position_m))
        {
            lo = mid;
        }
        else
        {
            hi = mid;
        }
    }

    /*
     * Skip zero-length segments at repeated
     * start or end waypoints.
     */

    while (distances[hi] <= distances[lo])
    {
        if (hi + 1 < count)
        {
            hi++;
        }
        else if (lo > 0)
        {
            lo--;
        }
        else
        {
            return 0;
        }
    }

    double length =
        distances[hi] - distances[lo];

    if (direction == 1)
    {
        *segment_start = lo;
        *segment_end = hi;

        *offset_m =
            position_m - distances[lo];
    }
    else
    {
        *segment_start = hi;
        *segment_end = lo;

        *offset_m =
            distances[hi] - position_m;
    }

    *offset_m = fmax(
        0.0,
        fmin(length, *offset_m)
    );

    return 1;
}
