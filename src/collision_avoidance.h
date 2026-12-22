#ifndef ST_COLLISION_AVOIDANCE_H
#define ST_COLLISION_AVOIDANCE_H

/* Macro K2: observation only. No X-Plane or route-engine dependency.
 * All distances in metres, speeds in m/s, times in seconds.
 * Geography is a local tangent-plane approximation; headings clockwise
 * from north. Predictions assume constant velocity and hull orientation. */
typedef struct {
    double lat, lon, east_mps, north_mps;
    double heading_deg, length_m, beam_m;
    double deceleration_mps2;
} st_ca_vessel_t;

typedef enum {
    ST_CA_NONE = 0, ST_CA_HEAD_ON, ST_CA_CROSSING,
    ST_CA_FOLLOWING, ST_CA_STATIONARY, ST_CA_OTHER
} st_ca_kind_t;

typedef struct {
    st_ca_kind_t kind;
    double range_m, cpa_m, tcpa_sec;
    double entry_sec, exit_sec, horizon_sec;
    int envelope_overlap;
    /* For crossings only: 1 = first vessel, 2 = second, 0 = ambiguous.
     * Diagnostic simplified classification, not permission to manoeuvre. */
    int give_way;
} st_ca_prediction_t;

/* Returns 1 for a predicted safety-envelope conflict, 0 otherwise.
 * Invalid or unsupported inputs return 0 and clear the output. */
int st_ca_predict(const st_ca_vessel_t *a, const st_ca_vessel_t *b,
                  st_ca_prediction_t *out);

/* Same envelope calculation, limited to a caller-supplied future interval.
 * max_sec<0 preserves the original adaptive K2 horizon. */
int st_ca_predict_window(const st_ca_vessel_t *a, const st_ca_vessel_t *b,
                         double max_sec, st_ca_prediction_t *out);

/* Local east/north displacement; rejects unsupported polar coordinates. */
int st_ca_displacement(double lat1, double lon1, double lat2, double lon2,
                       double *east, double *north);

/* Reconstruct velocity from successive observed positions; reject a
 * discontinuity rather than interpreting a position jump as motion. */
int st_ca_velocity(double lat1, double lon1, double lat2, double lon2,
                   double dt, double expected_max_mps,
                   double *east_mps, double *north_mps);

/* Bounded acceleration foundation for later active-control stages.
 * Not invoked by K2's runtime observer. */
double st_ca_step_speed(double actual, double target, double acceleration,
                        double deceleration, double dt);

const char *st_ca_kind_name(st_ca_kind_t kind);
#endif
