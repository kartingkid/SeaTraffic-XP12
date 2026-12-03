#ifndef ST_ROUTE_TERMINALS_H
#define ST_ROUTE_TERMINALS_H

#include <stddef.h>

#define ST_ROUTE_TERMINALS_MAX 65536U
#define ST_TERMINAL_NAME_SIZE 128
#define ST_TERMINAL_WAIT_MAX 86400U

/*
 * Terminal waypoint indexes are zero-based internally.
 * The external CSV format uses one-based indexes.
 */
typedef struct st_route_terminal
{
    char route_id[9];

    unsigned int waypoint_index;

    char terminal_name[ST_TERMINAL_NAME_SIZE];

    int has_wait;

    unsigned int wait_sec;

    int has_berth_heading;
    unsigned int berth_heading_deg;
    unsigned int align_sec;
    double berth_forward_m;
    double berth_starboard_m;

} st_route_terminal_t;


void route_terminals_init(
    const char *resource_path
);

void route_terminals_cleanup(void);

size_t route_terminals_count(void);

const st_route_terminal_t *route_terminals_get(
    size_t index
);

size_t route_terminals_count_for_route(
    const char *route_id
);

const st_route_terminal_t *route_terminals_get_for_route(
    const char *route_id,
    size_t index
);

const st_route_terminal_t *route_terminals_find(
    const char *route_id,
    unsigned int waypoint_index
);

#endif
