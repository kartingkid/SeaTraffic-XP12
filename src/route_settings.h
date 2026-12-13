#ifndef ST_ROUTE_SETTINGS_H
#define ST_ROUTE_SETTINGS_H

#include <stddef.h>

#define ST_ROUTE_SETTINGS_MAX 65536U

/*
 * Stage 56B:
 * Independent route operating parameter overrides.
 *
 * Blank configuration values inherit existing defaults.
 */

typedef enum
{
    ST_ROUTE_WAKE_INHERIT = -1,
    ST_ROUTE_WAKE_AUTO = 0,
    ST_ROUTE_WAKE_SMALL,
    ST_ROUTE_WAKE_MEDIUM,
    ST_ROUTE_WAKE_LARGE

} st_route_wake_size_t;


typedef enum
{
    ST_ROUTE_MODE_INHERIT = 0,
    ST_ROUTE_MODE_SHUTTLE,
    ST_ROUTE_MODE_CIRCULAR

} st_route_mode_t;


typedef struct st_route_settings
{
    char route_id[9];

    /* -1 = inherit, 0 = disabled, 1 = enabled */
    int enabled;

    /* Explicit cruising speed override */
    int has_speed;
    double speed_knots;

    /* -1 = inherit, 0 = disabled, 1 = enabled */
    int wake_enabled;

    st_route_wake_size_t wake_size;

    /* Stage 57A: optional journey acceleration. */
    int has_acceleration;
    double acceleration_mps2;

    /* Stage 57A: optional journey deceleration. */
    int has_deceleration;
    double deceleration_mps2;

    /* Stage 57: optional route operating mode. */
    st_route_mode_t route_mode;

    int vessel_count; /* scheduled fleet; default 1 */
    int schedule_mode; /* 0 continuous, 1 scheduled */
    int departure_interval_min;
    int operating_start, operating_end; /* minutes, -1 unrestricted */
    int season_start, season_end; /* MMDD, 0 unrestricted */
} st_route_settings_t;


/* Configuration lifecycle */

void route_settings_init(
    const char *resource_path
);

void route_settings_cleanup(void);


/* Configuration access */

size_t route_settings_count(void);

const st_route_settings_t *route_settings_get(
    size_t index
);

const st_route_settings_t *route_settings_find(
    const char *route_id
);

#endif
