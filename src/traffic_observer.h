#ifndef ST_TRAFFIC_OBSERVER_H
#define ST_TRAFFIC_OBSERVER_H

#include <stddef.h>
#include <stdint.h>
#include "collision_avoidance.h"

#define ST_CA_MAX_VESSELS 256

typedef struct {
    unsigned id;
    uintptr_t route_key; /* Used only for equality, never dereferenced. */
    char route_id[9];
    st_ca_vessel_t vessel;
    double reported_speed_mps;
    int estimated_beam;
    int berth_waiting;
} st_ca_sample_t;

typedef void (*st_ca_log_fn)(const char *message);

/* Single flight-loop observer. No writes to the original live vessel data. */
int st_ca_observer_due(double now);
void st_ca_observer_reset(void);
void st_ca_observer_update(double now, double utc,
    const st_ca_sample_t *samples, size_t count, st_ca_log_fn log);
#endif
