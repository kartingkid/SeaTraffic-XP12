/*
 * SeaTraffic
 *
 * (c) Jonathan Harris 2012
 *
 */

#ifdef _MSC_VER
#  define _USE_MATH_DEFINES
#  define _CRT_SECURE_NO_DEPRECATE
#  define inline __forceinline
#else
#  include <sys/time.h>
#endif

#include <assert.h>
#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <time.h>
#include <sys/types.h>

#ifndef XPLM302
#define XPLM302 1
#endif
#ifndef XPLM300
#define XPLM300 1
#endif
#ifndef XPLM200
#define XPLM200 1
#endif
#ifndef XPLM210
#define XPLM210 1
#endif

#include "XPLMDataAccess.h"
#include "XPLMDisplay.h"
#include "XPLMGraphics.h"
#include "XPLMMenus.h"
#include "XPLMPlugin.h"
#include "XPLMScenery.h"
#include "XPLMUtilities.h"
#include "XPUIGraphics.h"
#include "XPLMInstance.h"   // nst0022
#include "XPLMProcessing.h" // nst0022
#include "XPLMMap.h"        // nst0022 2.1

#if APL
#  include <OpenGL/gl.h>
#  include <OpenGL/glu.h>
#else
#  include <GL/gl.h>
#  include <GL/glu.h>
#endif

#ifdef _MSC_VER
#  define PATH_MAX MAX_PATH
#endif

/* Version of assert that suppresses "variable ... set but not used" if the variable only exists for the purpose of the asserted expression */
#ifdef	NDEBUG
#  undef assert
#  define assert(expr)	((void)(expr))
#endif

/* constants */
#define DRAW_DISTANCE 20000.f	/* can see things a long way on water [m] */
#define DRAW_REFLECT  16000.f
#define DRAW_WAKE     12000.f
#define RENDERING_SCALE 16	/* multiplied by number of objects setting to give maximum number of active routes */
#define ACTIVE_DEFAULT  (2*RENDERING_SCALE)	/* for v9 */
#define ACTIVE_MAX      (4*RENDERING_SCALE)	/* "mega tons" */
#define TILE_RANGE 1		/* How many tiles away from plane's tile to render boats */
#define OBJ_VARIANT_MAX 8	/* How many physical objects to use for each virtual object in X-Plane's library */
#define HDG_HOLD_TIME 10.0f	/* Only update headings and altitudes periodically [s] */
#define LINGER_TIME 300.0f	/* How long should ships hang around at the dock at the end of their route [s] */
#define SHIP_SPACING 8		/* Try to space ships out by this many times their semilen */
#define RADIUS 6378145.f	/* from sim/physics/earth_radius_m [m] */
#define WAKE_MINSPEED 5		/* Only draw wakes for ships going this fast [m/s] */
#define WAKE_MED 20		/* Draw medium wake for ships this large (semilen) [m] */
#define WAKE_BIG 40		/* Draw large  wake for ships this large (semilen) [m] */
#define LIBRARY_PREFIX "marginal/seatraffic/"	/* library names */
#define LIBRARY_TOKEN_MAX 16 	/* token size */

#ifdef DEBUG
#  define DO_ACTIVE_LIST
#endif

/* types */

/* Kinds of ships we recognise */
typedef enum	/* use -fshort-enums with gcc */
{
    leisure, tourist, cruise, ped_sml, ped_med, veh_sml, veh_med, veh_big, cargo, tanker, fishing, military, tug, service,
    ship_kind_count
} ship_kind_t;

typedef struct  // nst0022 2.1
{
  ship_kind_t   kind;
  char        * name;
}
  icon_library_t;

static const icon_library_t default_icon_library[] =    // nst0022 2.1
{
  {leisure,	"Resources/plugins/SeaTraffic/icon_power.png"  },
  {tourist,	"Resources/plugins/SeaTraffic/icon_tour.png"   },
  {cruise,	"Resources/plugins/SeaTraffic/icon_cruise.png" },
  {ped_sml,	"Resources/plugins/SeaTraffic/icon_ped_sml.png"},
  {ped_med,	"Resources/plugins/SeaTraffic/icon_ped_med.png"},
  {veh_sml,	"Resources/plugins/SeaTraffic/icon_veh_sml.png"},
  {veh_med,	"Resources/plugins/SeaTraffic/icon_veh_med.png"},
  {veh_big,	"Resources/plugins/SeaTraffic/icon_veh_big.png"},
  {cargo,	  "Resources/plugins/SeaTraffic/icon_cargo.png"  },
  {tanker,	"Resources/plugins/SeaTraffic/icon_tanker.png" },
    /* New catalogue kinds use existing safe generic icons when no individual icon exists. */
    {fishing, "Resources/plugins/SeaTraffic/icon_power.png"},
    {military,"Resources/plugins/SeaTraffic/icon_power.png"},
    {tug,     "Resources/plugins/SeaTraffic/icon_power.png"},
    {service, "Resources/plugins/SeaTraffic/icon_power.png"},
};


/* Description of a kind of ship */
typedef struct
{
    unsigned int speed;				/* [m/s] */
    float semilen;				/* [m] */
    char token[LIBRARY_TOKEN_MAX];		/* token in routes.txt */
} ship_t;

/* Models of a kind of ship */
typedef struct
{
    int obj_n;					/* Number of physical .objs */
    char **names;				/* Physical .obj names for sorting */
    XPLMObjectRef *refs;			/* Physical .obj handles */
} ship_models_t;

/* Geolocation, used for route paths */
typedef struct
{
    float lat, lon;	/* we don't need double precision so save some memory */
} loc_t;

/* Current location */
typedef struct
{
    double lat, lon;	/* we do want double precision to prevent jerkiness */
} dloc_t;

/* X-Plane 1x1degree tile number */
typedef struct
{
    int south, west;
} tile_t;

/*
 * Stage 55.1:
 * Permanent route identifier: RT + six digits + NUL.
 */
#define ST_ROUTE_ID_SIZE 9
#define ST_ROUTE_ID_MAX 999999U
#define ST_ROUTE_ID_EXHAUSTED 1000000U

/*
 * Stage 55.1d.2:
 * Permanent route database identity.
 */
#define ST_DATABASE_ID_SIZE 37
#define ST_DATABASE_NAME_SIZE 256

/* A route from routes.txt */
typedef struct
{
    loc_t *path;
    char *name;            // nst0022 2.1 activated
    ship_kind_t ship_kind;
    unsigned short pathlen;

    /* Empty for legacy routes without an identifier. */
    char route_id[ST_ROUTE_ID_SIZE];

} route_t;

/* List of routes */
typedef struct route_list_t
{
    struct route_list_t *next;
    route_t *route;
} route_list_t;

/* An active route */
/* Individual custom vessel definition. */
struct st_vessel;
struct st_route_settings;

#include "motion_profile.h"
#include "journey_leg.h"

#include "traffic_passing.h"
#include "traffic_speed.h"
#include "traffic_berths.h"

typedef struct active_route_t
{
    struct active_route_t *next;

    /* Stage 54E.1: unique identity for this active vessel. */
    unsigned int runtime_id;
    const ship_t *ship;		/* Ship description */
    const struct st_vessel *vessel; /* Individual vessel, or NULL for legacy */

    /* Stage 56B: immutable route overrides, or NULL. */
    const struct st_route_settings *settings;

    /* Stage 57A: independent journey motion state. */
    double *journey_distances_m;
    double journey_length_m;
    double journey_clearance_m;
    int schedule_slot;
    int schedule_hidden;
    int schedule_clock_valid;
    double schedule_last_utc, schedule_last_now;
    double schedule_cycle;
    double journey_start_time;
    double journey_speed_mps;
    st_motion_profile_t journey_profile;

    /* Stage 57A.6f: multi-terminal journey state. */
    st_journey_leg_t journey_leg;
    int journey_multi_terminal;
    int journey_circular;
    int journey_waiting;
    int journey_terminal_node;

    /* Stage 57A.7b: per-vessel visual heading state. */
    int heading_initialised;
    float heading_target;
    float heading_displayed;
    double heading_update_time;

    /* K4 persistent speed cap, physical speed and scheduled trip delay. */
    st_k4_trip_t k4_trip;
    double k4_cap, k4_speed, k4_last_now, k4_last_utc;
    unsigned k4_peer;
    int k4_active, k4_releasing;
    /* K5 berth requests and hidden scheduled-origin admissions. */
    int k5_control, k5_request_valid, k5_request_node, k5_owner;
    int k5_spawn_pending, k5_log_state;
    double k5_ticket, k5_spawn_ticket, k5_spawn_retry;
    unsigned k5_log_peer, k5_spawn_peer;
    double k5_log_time;
    /* Verified extension of an already stationary berth wait (short leg). */
    double k5_hold_until, k5_hold_due, k5_hold_log_time;
    unsigned k5_hold_peer;
    int k5_held;
    double k5_order_until; /* verified staged departure: do not release early */
    unsigned k5_order_peer;
    /* Macro K3 reversible actual pose / committed starboard profile. */
    st_pass_plan_t k3_plan;
    dloc_t k3_nominal_loc;
    XPLMDrawInfo_t k3_nominal_drawinfo;
    double k3_adjusted_speed_mps, k3_retry_time, k3_min_range, k3_min_hull_gap;
    /* Pair-specific clearance fallback, cleared on clock/route reset. */
    unsigned k3_narrow_peer;
    double k3_narrow_until;
    int k3_applied, k3_state, k3_peer_missing;
    int k6_left_tracking; /* diagnostic only, reset on each committed pass */
    /* Measured NOMINAL position history, independent of presented offsets. */
    route_t *k3_sample_route;
    double k3_sample_lat, k3_sample_lon, k3_sample_time, k3_sample_speed;
    double k3_sample_east, k3_sample_north;
    int k3_sample_valid, k3_sample_ready, k3_sample_direction;

    route_t *route;		/* The route it's on */
    int direction;		/* Traversing path 1=forwards, -1=reverse */
    int last_node;		/* The last node visited on that route */
    int new_node;		/* Flag indicating that state needs updating after hitting a new node */
    float last_hdg;		/* The heading we set off from last_node */
    float last_time, next_time;	/* Time we left last_node, expected time to hit the next node */
    XPLMObjectRef *object_ref;	/* X-Plane object */
    const char *object_name;	/* X-Plane object name for sorting */
    dloc_t loc;			/* Ship's current location */
    double altmsl;		/* Altitude */
    XPLMProbeRef ref_probe;	/* Terrain probe */
    XPLMDrawInfo_t drawinfo;	/* Where to draw the ship */
    XPLMInstanceRef * instance_ref_ship; // nst0022 new field
    XPLMInstanceRef * instance_ref_wake; // nst0022 2.2 new field
    int               set_pos_once_wake; // nst0022 new field
} active_route_t;

/* globals */
extern const ship_t ships[ship_kind_count];


/* prototypes */
int readroutes(char *mypath, char *err);
void routes_cleanup(void);

/* Stage 55.1: lookup by permanent route identifier. */
route_t *routes_find_by_id(const char *route_id);

/* Route database metadata. */
const char *routes_database_id(void);
const char *routes_database_name(void);
int routes_database_identified(void);

/*
 * Zero means no allocation counter was supplied.
 * ST_ROUTE_ID_EXHAUSTED means no IDs remain.
 */
unsigned int routes_next_route_id(void);
route_list_t *getroutesbytile(int south, int west);

route_list_t *route_list_add(route_list_t **route_list, route_t *route);
route_list_t *route_list_get_byroute(route_list_t *route_list, route_t *route);
route_t *route_list_pop(route_list_t **route_list, int n);
int route_list_length(route_list_t *route_list);
void route_list_free(route_list_t **route_list);

active_route_t *active_route_add(active_route_t **active_routes);
active_route_t *active_route_get(active_route_t *active_routes, int n);
active_route_t *active_route_get_byroute(active_route_t *active_routes, route_t *route);
int active_route_free_slot(active_route_t *, route_t *, int);
void active_route_pop(active_route_t **active_routes, int n);
int active_route_length(active_route_t *active_routes);
//void active_route_sort(active_route_t **active_routes, int active_n); // nst0022 2.3

int models_init(char *respath);
void models_cleanup(void);
ship_models_t *models_for_tile(int south, int west);
XPLMObjectRef loadobject(const char *path);
