#ifndef ST_TRAFFIC_PASSING_H
#define ST_TRAFFIC_PASSING_H
#include "collision_avoidance.h"

/* Macro K3: position-based starboard excursion, independent of timetable
 * clock. All progress values are equivalent seconds of nominal travel at
 * the speed recorded at engagement; no route coordinates are rewritten. */
typedef struct {
    unsigned peer;
    double lat, lon, heading, speed, target, ramp, release;
    /* Shared-route mode: phase is based on canonical along-route distance. */
    int route_follow, direction;
    double route_start_m;
} st_pass_plan_t;
typedef enum {
    ST_PASS_NO=0, ST_PASS_EARLY, ST_PASS_LATE, ST_PASS_READY
} st_pass_result_t;

st_pass_result_t st_pass_make(const st_ca_vessel_t *a,const st_ca_vessel_t *b,
    st_ca_prediction_t *prediction,st_pass_plan_t *pa,st_pass_plan_t *pb);
double st_pass_phase(const st_pass_plan_t *p,double lat,double lon);
double st_pass_offset(const st_pass_plan_t *p,double phase,double *rate);
int st_pass_translate(double lat,double lon,double east,double north,
                      double *out_lat,double *out_lon);
/* Apply offset and tangent to a nominal position and velocity. */
int st_pass_apply(const st_ca_vessel_t *nominal,const st_pass_plan_t *p,
                  double phase,st_ca_vessel_t *actual);
/* Predict constant nominal course/speed and planned displacement. */
int st_pass_future(const st_ca_vessel_t *nominal,const st_pass_plan_t *p,
                   double phase,double seconds,st_ca_vessel_t *actual);
/* Continuous swept hull test on short piecewise-linear trajectory slices.
 * Optional second plan represents a previously committed manoeuvre. */
int st_pass_trajectories_clear(const st_ca_vessel_t *a,const st_pass_plan_t *pa,
    double phase_a,const st_ca_vessel_t *b,const st_pass_plan_t *pb,
    double phase_b,double seconds,double *minimum_centre_m);
#endif
