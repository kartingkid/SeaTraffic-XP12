#ifndef ST_ROUTE_SCHEDULE_H
#define ST_ROUTE_SCHEDULE_H
#include "route_settings.h"
/* UTC day index is zero-based; caller supplies leap-year flag. */
int st_schedule_parse(st_route_settings_t *, const char *, const char *, const char *, const char *, const char *, const char *, const char *);
int st_schedule_day_allowed(const st_route_settings_t *, int day, int leap);
/* Returns effective interval in seconds, never shorter than requested. */
double st_schedule_interval(const st_route_settings_t *, double cycle_seconds);
/* Latest departure for fleet slot, on unrestricted continuous UTC timeline.
 * Returns 1 on success. Caller handles daily/seasonal departure restrictions. */
int st_schedule_slot(const st_route_settings_t *, double cycle_seconds, double utc_seconds, int slot, double *departure, double *elapsed);
int st_schedule_hour_allowed(const st_route_settings_t *, int minute);
int st_schedule_departure_allowed(const st_route_settings_t *, double departure);
#endif
