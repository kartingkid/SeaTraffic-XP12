#ifndef ST_VESSEL_SMOKE_H
#define ST_VESSEL_SMOKE_H
struct active_route_t;
void st_smoke_begin(const char *path);
void st_smoke_update(const struct active_route_t *a, float speed, float distance);
void st_smoke_end(void);
void st_smoke_shutdown(void);
#endif
