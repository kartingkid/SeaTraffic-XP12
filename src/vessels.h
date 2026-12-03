/*
 * SeaTraffic - Individual vessel configuration
 * Stage 54A
 */

#ifndef SEATRAFFIC_VESSELS_H
#define SEATRAFFIC_VESSELS_H

#include <stddef.h>

#define ST_VESSEL_MAX 4096

typedef enum
{
    ST_WAKE_AUTO,
    ST_WAKE_SMALL,
    ST_WAKE_MEDIUM,
    ST_WAKE_LARGE
} st_wake_size_t;

typedef struct st_vessel
{
    char ship_id[64];
    char name[128];
    char model[512];

    ship_kind_t category;

    double length_m;
    double beam_m;
    double speed_knots;
    double speed_mps;

    st_wake_size_t wake_size;

    int wake_enabled;
    int enabled;

    XPLMObjectRef object_ref;

    /* Stage 54F.4a: individual hull-side foam. */
    XPLMObjectRef side_wake_ref;

    /* Stage 54F.4a.9: individual stern infill. */
    XPLMObjectRef stern_wake_ref;

    /* Stage 54F.4a.10: individual bow foam. */
    XPLMObjectRef bow_wake_ref;

    /*
     * Stage 54F.4b:
     * Individual outward-spreading ripple wakes.
     *
     * Side index:
     *     0 = port
     *     1 = starboard
     *
     * Fade index:
     *     0 = fresh
     *     1 = spreading
     *     2 = dissipating
     */
    XPLMObjectRef ripple_wake_ref[2][3];

    /* Stage 54E.7g: cached individual map icon. */
    int map_icon_available;
    char map_icon_path[4096];

} st_vessel_t;

void vessels_init(const char *resource_path);
void vessels_cleanup(void);
void vessels_load_models(
    const char *relative_path,
    const char *absolute_path
);
void vessels_unload_models(void);
size_t vessels_loaded_count(void);
st_vessel_t *vessels_select_model(ship_kind_t category);

size_t vessels_count(void);

const st_vessel_t *vessels_get(size_t index);
const st_vessel_t *vessels_find(const char *ship_id);

#endif
