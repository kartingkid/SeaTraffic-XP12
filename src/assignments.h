/*
 * SeaTraffic - Individual vessel assignments
 * Stage 56A
 */

#ifndef SEATRAFFIC_ASSIGNMENTS_H
#define SEATRAFFIC_ASSIGNMENTS_H

#include <stddef.h>

#include "vessels.h"

#define ST_ASSIGNMENT_MAX 65536

/*
 * Read assignments for the active route database.
 * Missing configuration is supported.
 */
void assignments_init(const char *resource_path);

/* Release all assignment records. */
void assignments_cleanup(void);

/* Number of stored assignments. */
size_t assignments_count(void);

/*
 * Retrieve an assignment by index.
 * Returns zero for an invalid index.
 *
 * Returned strings remain valid until cleanup.
 */
int assignments_get(
    size_t index,
    const char **route_id,
    const char **ship_id,
    int *enabled
);

/*
 * Return nonzero if a route has explicit assignments,
 * including disabled or unavailable vessels.
 */
int assignments_has_route(const char *route_id);

/*
 * Number of enabled assignments whose vessel models
 * are available.
 */
size_t assignments_available_count(
    const char *route_id
);

/*
 * Retrieve an eligible vessel by index.
 *
 * Returns NULL if the index is outside the available
 * vessel pool.
 *
 * This interface also supports future multiple-vessel
 * and timetable scheduling.
 */
const st_vessel_t *assignments_available_get(
    const char *route_id,
    size_t index
);

/*
 * Select one eligible assigned vessel.
 *
 * Returns NULL when no assigned vessel is available.
 * The caller must distinguish automatic routes from
 * explicitly assigned routes.
 */
const st_vessel_t *assignments_select_model(
    const char *route_id
);

/*
 * Report model availability after the vessel catalogue
 * models have been loaded.
 */
void assignments_validate_models(void);

#endif
