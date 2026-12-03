#ifndef ST_JOURNEY_LEG_H
#define ST_JOURNEY_LEG_H

#include <stddef.h>

#include "motion_profile.h"

/*
 * Independent terminal-to-terminal journey leg.
 *
 * Positions are cumulative distances along
 * the complete route, measured in metres.
 *
 * Forward and reverse legs use the same
 * motion profile implementation.
 */

typedef struct st_journey_leg
{
    int valid;
    int direction;

    double start_m;
    double end_m;
    double length_m;

    st_motion_profile_t profile;

    /* Nonzero only for an explicitly wrapped leg. */
    double wrap_length_m;

} st_journey_leg_t;


/*
 * Initialise a leg between two explicit
 * cumulative route positions.
 */

int st_journey_leg_init(
    st_journey_leg_t *leg,
    double start_m,
    double end_m,
    double route_length_m,
    double cruise_speed_mps,
    double acceleration_mps2,
    double deceleration_mps2
);


/* Explicit boundary-crossing leg; direction must be +1 or -1. */
int st_journey_leg_init_wrapped(
    st_journey_leg_t *leg, double start_m, double end_m,
    double route_length_m, int direction, double cruise_speed_mps,
    double acceleration_mps2, double deceleration_mps2
);

/* Absolute cumulative route position. */

double st_journey_leg_position(
    const st_journey_leg_t *leg,
    double elapsed_sec
);


/* Instantaneous speed, always nonnegative. */

double st_journey_leg_speed(
    const st_journey_leg_t *leg,
    double elapsed_sec
);


/* Elapsed time at an absolute route position. */

double st_journey_leg_time_at_position(
    const st_journey_leg_t *leg,
    double position_m
);


/*
 * Locate a position within a cumulative
 * waypoint distance array.
 *
 * Returns segment indexes in travel order
 * and offset measured from segment_start.
 *
 * Duplicate consecutive waypoint distances
 * are skipped.
 */

int st_journey_leg_locate(
    const double *distances,
    size_t count,
    double position_m,
    int direction,
    size_t *segment_start,
    size_t *segment_end,
    double *offset_m
);

#endif
