#include <math.h>
#include <string.h>

#include "motion_profile.h"


int st_motion_profile_init(
    st_motion_profile_t *p,
    double distance_m,
    double cruise_speed_mps,
    double acceleration_mps2,
    double deceleration_mps2
)
{
    double inverse_rates;
    double peak;
    double peak_squared;

    if (!p)
        return 0;

    memset(p, 0, sizeof(*p));

    if (!isfinite(distance_m) ||
        !isfinite(cruise_speed_mps) ||
        !isfinite(acceleration_mps2) ||
        !isfinite(deceleration_mps2) ||
        distance_m <= 0.0 ||
        cruise_speed_mps <= 0.0 ||
        acceleration_mps2 < 0.0 ||
        deceleration_mps2 < 0.0)
    {
        return 0;
    }

    p->distance_m = distance_m;
    p->cruise_speed_mps = cruise_speed_mps;

    p->acceleration_mps2 = acceleration_mps2;
    p->deceleration_mps2 = deceleration_mps2;

    /*
     * A missing rate represents an instantaneous
     * speed transition, requiring no time or distance.
     */

    inverse_rates = 0.0;

    if (acceleration_mps2 > 0.0)
        inverse_rates += 1.0 / acceleration_mps2;

    if (deceleration_mps2 > 0.0)
        inverse_rates += 1.0 / deceleration_mps2;

    peak = cruise_speed_mps;

    /*
     * Short journeys may not have enough distance
     * to reach the configured cruising speed.
     */

    if (inverse_rates > 0.0)
    {
        double reachable_speed =
            sqrt((2.0 * distance_m) / inverse_rates);

        if (reachable_speed < peak)
            peak = reachable_speed;
    }

    if (!isfinite(peak) || peak <= 0.0)
        return 0;

    p->peak_speed_mps = peak;

    peak_squared = peak * peak;

    if (acceleration_mps2 > 0.0)
    {
        p->acceleration_distance_m =
            peak_squared / (2.0 * acceleration_mps2);

        p->acceleration_time_sec =
            peak / acceleration_mps2;
    }

    if (deceleration_mps2 > 0.0)
    {
        p->deceleration_distance_m =
            peak_squared / (2.0 * deceleration_mps2);

        p->deceleration_time_sec =
            peak / deceleration_mps2;
    }

    p->cruise_distance_m = fmax(
        0.0,
        distance_m -
        p->acceleration_distance_m -
        p->deceleration_distance_m
    );

    p->cruise_time_sec =
        p->cruise_distance_m / peak;

    p->total_time_sec =
        p->acceleration_time_sec +
        p->cruise_time_sec +
        p->deceleration_time_sec;

    if (!isfinite(p->total_time_sec) ||
        p->total_time_sec <= 0.0)
    {
        return 0;
    }

    p->valid = 1;

    return 1;
}


double st_motion_distance_at_time(
    const st_motion_profile_t *p,
    double elapsed_sec
)
{
    double t;
    double distance;

    if (!p || !p->valid || !isfinite(elapsed_sec))
        return 0.0;

    if (elapsed_sec <= 0.0)
        return 0.0;

    if (elapsed_sec >= p->total_time_sec)
        return p->distance_m;

    t = elapsed_sec;

    /*
     * Acceleration phase:
     * distance = 0.5 * acceleration * time squared
     */

    if (t < p->acceleration_time_sec)
    {
        distance =
            0.5 * p->acceleration_mps2 * t * t;
    }
    else
    {
        t -= p->acceleration_time_sec;

        /*
         * Constant-speed phase.
         */

        if (t < p->cruise_time_sec)
        {
            distance =
                p->acceleration_distance_m +
                p->peak_speed_mps * t;
        }
        else
        {
            /*
             * Deceleration phase.
             *
             * Calculate backwards from the terminal
             * to improve accuracy near arrival.
             */

            double remaining_time =
                p->total_time_sec - elapsed_sec;

            distance =
                p->distance_m -
                0.5 * p->deceleration_mps2 *
                remaining_time * remaining_time;
        }
    }

    return fmin(
        p->distance_m,
        fmax(0.0, distance)
    );
}


double st_motion_speed_at_time(
    const st_motion_profile_t *p,
    double elapsed_sec
)
{
    double speed;

    if (!p || !p->valid || !isfinite(elapsed_sec))
        return 0.0;

    if (elapsed_sec < 0.0 ||
        elapsed_sec >= p->total_time_sec)
    {
        return 0.0;
    }

    if (elapsed_sec < p->acceleration_time_sec)
    {
        speed =
            p->acceleration_mps2 * elapsed_sec;
    }
    else if (
        elapsed_sec <
        p->acceleration_time_sec +
        p->cruise_time_sec)
    {
        speed = p->peak_speed_mps;
    }
    else
    {
        speed =
            p->deceleration_mps2 *
            (p->total_time_sec - elapsed_sec);
    }

    return fmin(
        p->peak_speed_mps,
        fmax(0.0, speed)
    );
}


double st_motion_time_at_distance(
    const st_motion_profile_t *p,
    double distance_m
)
{
    double time_sec;

    if (!p || !p->valid || !isfinite(distance_m))
        return 0.0;

    if (distance_m <= 0.0)
        return 0.0;

    if (distance_m >= p->distance_m)
        return p->total_time_sec;

    /*
     * Inverse acceleration calculation.
     */

    if (p->acceleration_mps2 > 0.0 &&
        distance_m < p->acceleration_distance_m)
    {
        time_sec = sqrt(
            2.0 * distance_m /
            p->acceleration_mps2
        );
    }
    else if (
        p->deceleration_mps2 == 0.0 ||
        distance_m <=
        p->acceleration_distance_m +
        p->cruise_distance_m)
    {
        /*
         * Inverse constant-speed calculation.
         */

        time_sec =
            p->acceleration_time_sec +
            (distance_m -
             p->acceleration_distance_m) /
            p->peak_speed_mps;
    }
    else
    {
        /*
         * Inverse deceleration calculation.
         */

        double remaining_distance =
            p->distance_m - distance_m;

        time_sec =
            p->total_time_sec -
            sqrt(
                2.0 * remaining_distance /
                p->deceleration_mps2
            );
    }

    return fmin(
        p->total_time_sec,
        fmax(0.0, time_sec)
    );
}
