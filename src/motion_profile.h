#ifndef ST_MOTION_PROFILE_H
#define ST_MOTION_PROFILE_H

/*
 * SeaTraffic SeaTraffic v3.0 - kartingkid
 *
 * Independent journey motion calculations.
 *
 * Units:
 *   Distance: metres
 *   Speed: metres per second
 *   Acceleration: metres per second squared
 *   Time: seconds
 *
 * A zero acceleration or deceleration rate means
 * an instantaneous transition for that phase.
 */

typedef struct st_motion_profile
{
    int valid;

    double distance_m;
    double cruise_speed_mps;
    double peak_speed_mps;

    double acceleration_mps2;
    double deceleration_mps2;

    double acceleration_distance_m;
    double cruise_distance_m;
    double deceleration_distance_m;

    double acceleration_time_sec;
    double cruise_time_sec;
    double deceleration_time_sec;

    double total_time_sec;

} st_motion_profile_t;


/*
 * Initialise a complete terminal-to-terminal profile.
 *
 * Returns 1 on success, 0 on invalid input.
 */

int st_motion_profile_init(
    st_motion_profile_t *profile,
    double distance_m,
    double cruise_speed_mps,
    double acceleration_mps2,
    double deceleration_mps2
);


/* Distance travelled at elapsed journey time. */

double st_motion_distance_at_time(
    const st_motion_profile_t *profile,
    double elapsed_sec
);


/* Instantaneous speed at elapsed journey time. */

double st_motion_speed_at_time(
    const st_motion_profile_t *profile,
    double elapsed_sec
);


/* Elapsed journey time at a specified distance. */

double st_motion_time_at_distance(
    const st_motion_profile_t *profile,
    double distance_m
);

#endif
