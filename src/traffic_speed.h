#ifndef ST_TRAFFIC_SPEED_H
#define ST_TRAFFIC_SPEED_H

#include "collision_avoidance.h"
#include "motion_profile.h"

/* Runtime-independent K4 foundation; SI units throughout. A controlled
 * speed is a cap on nominal motion, not a replacement for route geometry. */
typedef struct {
    double speed_mps, target_mps, acceleration_mps2, deceleration_mps2;
} st_k4_motion_t;

typedef struct {
    double speed_mps, distance_m;
} st_k4_motion_result_t;

/* Exact integration including partial intervals after reaching the target.
 * Explicit zero rates retain the existing motion-profile semantics. */
int st_k4_motion_project(const st_k4_motion_t *m,double seconds,st_k4_motion_result_t *out);

/* Advance a speed-limited cruise clock by distance/nominal speed. The
 * accumulated delay is nonnegative and is never silently paid back. */
int st_k4_clock_step(st_k4_motion_t *m,double cruise_mps,double seconds,
                     double *advanced_sec,double *delay_increment_sec);

/* Step on the original motion profile by actual integrated distance.
 * Do not advance beyond its nominal acceleration/deceleration envelope. */
int st_k4_profile_step(const st_motion_profile_t *profile,double elapsed,
    st_k4_motion_t *m,double dt,double *advance);

typedef struct {
    int valid, allowed, skipped_valid, skipped_current;
    double departure_utc, delay_sec, skipped_utc;
} st_k4_trip_t;
typedef struct {
    double departure_utc, phase_sec, delay_sec;
    int visible, retained_previous, skipped_departure;
} st_k4_trip_result_t;

/* Preserve the actual delayed journey until completion, even if the nominal
 * fleet slot is due another departure in the meantime. Skip overlapping
 * departures, rather than wrapping/teleporting onto a subsequent journey.
 * A deliberate simulator clock discontinuity resets the schedule anchor. */
int st_k4_trip_step(st_k4_trip_t *trip,double utc,double nominal_departure,
    double nominal_phase,int nominal_allowed,double cycle_sec,
    double delay_increment,int clock_reset,st_k4_trip_result_t *out);

typedef int (*st_k4_preview_fn)(const void *context,double cap_mps,double seconds,
                              st_ca_vessel_t *pose);
/* Compare route preview poses over short continuous swept hull intervals.
 * Return 1 clear, 0 conflict, -1 invalid preview. This is sampled simulation
 * geometry and does not claim an all-conditions safety guarantee. */
int st_k4_preview_clear(st_k4_preview_fn af,const void *a,double acap,
                        st_k4_preview_fn bf,const void *b,double bcap,
                        double horizon,double step,double *entry_sec);

/* Candidate checker can include any number of conflicting/third-vessel
 * paths. Test smaller caps but never assume clearance is monotonic. */
/* Deterministic simulated-vessel yielding choice. 1/2 identifies the
 * vessel to speed-limit, 0 means unresolved or belongs to K3. */
int st_k4_yield_choice(const st_ca_vessel_t *a,unsigned aid,int eligible_a,int protected_a,
                        const st_ca_vessel_t *b,unsigned bid,int eligible_b,int protected_b,
                        int same_route_opposing,const st_ca_prediction_t *conflict);

typedef int (*st_k4_cap_check_fn)(const void *context,double cap_mps);
int st_k4_choose_cap(double cruise_mps,st_k4_cap_check_fn check,
                     const void *context,double *selected);
#endif
