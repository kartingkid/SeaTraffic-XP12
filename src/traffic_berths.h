#ifndef ST_TRAFFIC_BERTHS_H
#define ST_TRAFFIC_BERTHS_H

#include <stddef.h>
#include "traffic_speed.h"

#define ST_K5_MAX_REQUESTS 256

/* Physical berth footprint. The anchor is the original terminal waypoint;
 * the centre is the actual final hull centre after berth offsets/clearance.
 * Two routes with the same berth are not independent resources. A pair of
 * intentionally distinct, explicitly offset berths may share an anchor. */
typedef struct {
    double anchor_lat, anchor_lon;
    double centre_lat, centre_lon;
    double heading_deg, length_m, beam_m;
    int explicitly_offset;
} st_k5_berth_t;

/* 1 = conflict, 0 = distinct footprints, -1 = invalid input. */
int st_k5_berths_conflict(const st_k5_berth_t *a,const st_k5_berth_t *b);
/* Distinguish actual oriented hull overlap from a protected resource overlap.
 * No added safety margin; geometric diagnostic, not proof of model collision. */
int st_k5_hulls_overlap(const st_ca_vessel_t *a,const st_ca_vessel_t *b);
/* Approach distance scales down for short crossings. Physical hull clearance
 * is always checked separately; these distances are not hull dimensions. */
double st_k5_approach_distance(double hull_length,double leg_distance);
double st_k5_departure_distance(double hull_length,double leg_distance);

/* All times use the continuous simulated-time axis, not wall-clock time.
 * request_sec is persistent while queued; do not replace on rescans.
 * occupied is true from admission through actual departure clearance.
 * clear_estimate_sec is a forecast only; INFINITY means not known. */
typedef struct {
    unsigned vessel_id;
    st_k5_berth_t berth;
    double request_sec, earliest_entry_sec, service_sec;
    int occupied;
    double clear_estimate_sec;
} st_k5_request_t;

typedef enum {
    ST_K5_OWNER=1,
    ST_K5_OWNER_CONFLICT,
    ST_K5_READY,
    ST_K5_QUEUED,
    ST_K5_DEFERRED
} st_k5_status_t;

typedef struct {
    unsigned vessel_id, blocking_vessel;
    st_k5_status_t status;
    double entry_sec, release_sec;
    int may_enter;
} st_k5_reservation_t;

/* Deterministic FIFO admission by persistent request time, then ETA,
 * then vessel identity. Actual owner(s) take precedence over forecasts.
 * Output follows input order. No allocation and no persistent pointer.
 * Never grants entry while a conflicting physical owner remains. */
int st_k5_plan(double now,const st_k5_request_t *requests,size_t count,
               st_k5_reservation_t *reservations);

/* Estimate time after departure to travel the clearance distance.
 * Caller separately verifies physical clearance; time is not permission. */
double st_k5_departure_clearance_sec(double clearance_m,double cruise_mps,
                                     double acceleration_mps2);

typedef enum {
    ST_K5_CAP_INVALID=-1,
    ST_K5_CAP_UNCHANGED=0,
    ST_K5_CAP_LIMIT=1,
    ST_K5_CAP_HOLD=2,
    ST_K5_CAP_TOO_LATE=3,
    ST_K5_CAP_NEEDS_SAFE_HOLD=4
} st_k5_cap_result_t;

/* Propose, not commit, the highest speed cap which keeps the vessel before
 * the admission gate for the required time, using the original motion
 * profile and actual speed. A full stop is considered only if the caller
 * already verified a safe hold (including the outgoing approach corridor).
 * A spatial and traffic-trajectory check is still required before action. */
st_k5_cap_result_t st_k5_gate_cap(const st_motion_profile_t *profile,
    double elapsed,double actual_mps,double gate_distance_m,double wait_sec,
    double minimum_mps,int verified_hold,double *cap_mps);

#endif
