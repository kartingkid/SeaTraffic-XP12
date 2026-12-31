#include <sys/stat.h>
/*
 * SeaTraffic
 *
 * (c) Jonathan Harris 2012
 *
 */

#include "seatraffic.h"
#include "vessels.h"
#include "vessel_smoke.h"
#include "assignments.h"
#include "route_settings.h"
#include "route_schedule.h"
static XPLMDataRef ref_schedule_time, ref_schedule_day;
#include "route_terminals.h"
#include "traffic_observer.h"

#if IBM
#  include <windows.h>
BOOL APIENTRY DllMain(HANDLE hModule, DWORD ul_reason, LPVOID lpReserved)
{ return TRUE; }
#elif APL
#  include <CoreFoundation/CFString.h>
#  include <CoreFoundation/CFURL.h>
#endif

// globals nst0022 2.1

XPLMMapLayerID g_layer = NULL;

#define MAX_COORDS (360 * 180)

float   s_cached_x_coords  [MAX_COORDS];      // the map x coordinates, at which we will draw our icons
float   s_cached_y_coords  [MAX_COORDS];      // the map y coordinates, at which we will draw our icons
float   s_cached_lon_coords[MAX_COORDS];      // the real latitudes, that correspond to our cached map (x, y) coordinates
float   s_cached_lat_coords[MAX_COORDS];      // the real latitudes, that correspond to our cached map (x, y) coordinates
float   s_icon_width                    = 0;  // fallback icon width in map units
int     s_num_cached_coords             = 0;

static XPLMMenuCheck check1;
static XPLMMenuCheck check2;
static XPLMMenuCheck check3;
static XPLMMenuCheck check1_old;
static XPLMMenuCheck check2_old;
static XPLMMenuCheck check3_old;

/* Globals */

typedef enum // nst0022 2.1
{
  menu_index_item1,
  menu_index_item2,
  menu_index_item3,
  menu_index_wakes,
  menu_index_smoke,
  menu_index_collision_diagnostics
}
  menu_index_t;

static int st_show_wakes = 1;
static int st_show_smoke = 1;
/* Detailed collision observation is opt-in; active avoidance always runs. */
static int st_collision_diagnostics = 0;
static char mypath[PATH_MAX], *relpath;

/* Macro L5.10: one shared 4 x 4 icon atlas for all fifteen ship kinds. */
#define ST_MAP_SHEET_REL "map_icons/vessel_types.png"
#define ST_MAP_SHEET_COLS 4
#define ST_MAP_SHEET_ROWS 4
#define ST_MAP_CELL_PX 64
static int st_map_sheet_available;
static char st_map_sheet_path[PATH_MAX];

/* Keep the generated sheet, ship_kind_t and this index calculation aligned. */
typedef char st_map_sheet_kind_order_check[
    (leisure == 0 && tourist == 1 && cruise == 2 && ped_sml == 3 &&
     ped_med == 4 && veh_sml == 5 && veh_med == 6 && veh_big == 7 &&
     cargo == 8 && tanker == 9 && fishing == 10 && military == 11 &&
     tug == 12 && service == 13 && sail == 14 && ship_kind_count == 15) ? 1 : -1];

const char * drefs[] = {NULL}; // nst0022

/* Ship types. Order must match ship_kind_t enum */
const ship_t ships[ship_kind_count] =
{
    /* speed [m/s], semilen [m], token */
    {  2,  8, "leisure" },	/*  ~4   knots */
    {  3, 15, "tourist" },	/*  ~6   knots */
    { 12, 80, "cruise"  },	/* ~23.5 knots */
    { 11, 11, "ped/sml" },	/* ~21.5 knots */
    { 16, 21, "ped/med" },	/* ~31   knots */
    {  5, 11, "veh/sml" },	/*  ~9.5 knots */
    {  6, 30, "veh/med" },	/* ~11.5 knots */
    { 10, 76, "veh/big" },	/* ~19.5 knots */
    {  8, 95, "cargo"   },	/* ~15.5 knots */
    {  8,125, "tanker"  },	/* ~15.5 knots */
    /* Explicit catalogue dimensions/speed still override these defaults. */
    {  5, 15, "fishing" },  /* ~9.7 knots */
    { 10, 65, "military"},  /* ~19.4 knots */
    {  5, 15, "tug"     },  /* ~9.7 knots */
    {  6, 20, "service" },  /* ~11.7 knots */
    {  4, 15, "sail"    },  /* ~7.8 knots; catalogue dimensions/speed override */
};


static XPLMDataRef ref_view_x, ref_view_y, ref_view_z, ref_view_h;
//static XPLMDataRef ref_plane_lat, ref_plane_lon, ref_night, ref_monotonic, ref_renopt=0, ref_rentype;  // nst0022 2.3
  static XPLMDataRef ref_plane_lat, ref_plane_lon, ref_night, ref_monotonic,               ref_rentype;  // nst0022 2.3

/* Stage 6B.1: allow slow ferries to produce wakes; do not alter ship speeds. */
#define ST_WAKE_MIN_SPEED_MPS 1.0f
//static float last_frame=0;		/* last time we recalculated */
static int done_init=0, need_recalc=1;
static int plugin_enabled=0;
static int flightloop_registered=0;
static int map_hook_registered=0;
static int ships_suspended=0;
static float ships_suspended_at=0.0f;
static tile_t current_tile={0,0};
static int active_n=0;
#define ST_TELEMETRY_MAX 256
static int active_max = ACTIVE_DEFAULT;
static float st_draw_distance = DRAW_DISTANCE;
static int st_tracking_km = 0;
static loc_t st_tracking_origin;
static float st_next_coverage_refresh;
#include "visibility_settings.h"

static void st_load_visibility(void)
{
    char path[PATH_MAX];
    int draw = 20, tracking = 0;
    snprintf(path, sizeof(path), "%s/visibility.conf", relpath);
    FILE *f = fopen(path, "r");
    if (f) {
        if (!st_visibility_read(f, &draw, &tracking))
            XPLMDebugString("SeaTraffic: Invalid visibility.conf; using defaults\n");
        fclose(f);
    }
    st_draw_distance = draw * 1000.f;
    st_tracking_km = tracking;
    active_max = tracking ? ST_TELEMETRY_MAX : ACTIVE_DEFAULT;
    snprintf(path, sizeof(path), "SeaTraffic: Visibility %d km; tracking %d km; capacity %d\n", draw, tracking, active_max);
    XPLMDebugString(path);
}
static active_route_t *active_routes = NULL;

/*
 * Stage 54E.1
 * Runtime IDs are independent of telemetry array order.
 * IDs remain unchanged for the lifetime of an active vessel.
 */

static unsigned int st_next_runtime_id = 1;

static unsigned int st_allocate_runtime_id(void)
{
    unsigned int id;
    active_route_t *a;
    int used;

    do {
        id = st_next_runtime_id++;

        /*
         * Keep IDs exactly representable in float telemetry.
         */
        if (st_next_runtime_id > 16000000U)
            st_next_runtime_id = 1;

        used = 0;

        for (a = active_routes; a; a = a->next) {
            if (a->runtime_id == id) {
                used = 1;
                break;
            }
        }

    } while (used);

    return id;
}

/* Stage 5: read-only ship telemetry for Little Xpconnect. */
static XPLMDataRef st_telemetry_refs[8] = {NULL};
static const char *st_telemetry_names[8] = {
    "seatraffic/ships/latitude", "seatraffic/ships/longitude",
    "seatraffic/ships/heading_deg", "seatraffic/ships/speed_mps",
    "seatraffic/ships/ship_kind",
    "seatraffic/ships/runtime_id",
    "seatraffic/ships/length_m", "seatraffic/ships/beam_m"
};

/*
 * Stage 54C.2
 * Individual vessel characteristics.
 *
 * Custom vessels use ships.csv.
 * Legacy vessels retain category defaults.
 */

static inline float st_vessel_speed_mps(
    const active_route_t *a)
{
    if (!a)
        return 0.0f;

    /*
     * Stage 56B.4:
     *
     * Effective cruising speed priority:
     *
     * 1. Explicit route speed override.
     * 2. Individual vessel catalogue speed.
     * 3. Legacy vessel category speed.
     *
     * One knot = 1852 metres per hour.
     */

    if (a->settings && a->settings->has_speed)
    {
        return (float)(
            a->settings->speed_knots *
            (1852.0 / 3600.0)
        );
    }

    if (a->vessel)
        return (float)a->vessel->speed_mps;

    return a->ship ? (float)a->ship->speed : 0.0f;
}



/*
 * Stage 57A.5:
 *
 * Actual vessel speed, independent of the
 * configured cruising speed.
 *
 * Configured motion profiles supply the current
 * instantaneous speed.
 *
 * Legacy vessels retain their effective cruising
 * speed while travelling, but report zero while
 * waiting at a terminal.
 */
static inline float st_vessel_nominal_speed_mps(
    const active_route_t *a)
{
    if (!a || !a->ship ||
        !a->route || !a->route->path ||
        a->route->pathlen < 2)
    {
        return 0.0f;
    }

    if (a->direction != 1 &&
        a->direction != -1)
    {
        return 0.0f;
    }

    if (a->last_node < 0 ||
        a->last_node >= a->route->pathlen)
    {
        return 0.0f;
    }

    /*
     * Explicit multi-terminal movement state.
     * Intermediate terminals do not use the
     * legacy outward-pointing endpoint convention.
     */
    if (a->journey_multi_terminal)
    {
        if (a->journey_waiting)
            return 0.0f;

        double speed = a->journey_speed_mps;

        if (!isfinite(speed) || speed < 0.0)
            return 0.0f;

        return (float)speed;
    }

    /* Stationary vessel at either terminal. */

    if ((a->last_node == 0 &&
         a->direction == -1) ||
        (a->last_node == a->route->pathlen - 1 &&
         a->direction == 1))
    {
        return 0.0f;
    }

    if (a->journey_profile.valid)
    {
        double speed = a->journey_speed_mps;

        if (!isfinite(speed) || speed < 0.0)
            return 0.0f;

        return (float)speed;
    }

    /* Preserve legacy travelling speed. */

    float speed = st_vessel_speed_mps(a);

    if (!isfinite(speed) || speed < 0.0f)
        return 0.0f;

    return speed;
}


/* K3 applies position-based passing after the nominal route calculation.
 * Rendering, wakes, smoke and LittleNavmap read the adjusted speed. */
static inline float st_vessel_actual_speed_mps(const active_route_t *a)
{
    if(a&&a->k3_applied)return (float)a->k3_adjusted_speed_mps;
    return st_vessel_nominal_speed_mps(a);
}

static inline float st_vessel_semilen_m(
    const active_route_t *a)
{
    if (!a)
        return 0.0f;

    if (a->vessel)
        return (float)(a->vessel->length_m * 0.5);

    return a->ship ? a->ship->semilen : 0.0f;
}

static float distanceto(loc_t a, loc_t b);
static int st_k6_geo_in_tracking(double lat,double lon)
{
    loc_t pos = {(float)lat, (float)lon};
    return !st_tracking_km || (isfinite(lat)&&isfinite(lon)&&fabs(lat)<=90&&fabs(lon)<=180&&
        isfinite(st_tracking_origin.lat)&&isfinite(st_tracking_origin.lon)&&
        distanceto(st_tracking_origin,pos) <= st_tracking_km*1000.f);
}
static int st_track_visible(const active_route_t *a)
{
    return st_k6_geo_in_tracking(a->loc.lat,a->loc.lon);
}
static int st_telemetry_count(void *refcon)
{
    (void)refcon;
    if (!plugin_enabled || !done_init || ships_suspended) return 0;
    
    int n=0;
    for (active_route_t *a=active_routes; a && n<ST_TELEMETRY_MAX; a=a->next)
        if (!a->schedule_hidden && st_track_visible(a)) ++n;
    return n;
}
static int st_telemetry_array(void *refcon, float *values, int offset, int max)
{
    int field = (int)(intptr_t)refcon;
    int count = st_telemetry_count(NULL), index = 0, written = 0;
    active_route_t *a;
    if (!values) return count;
    if (offset < 0 || max <= 0 || offset >= count) return 0;
    for (a = active_routes; a && index < count && written < max; a = a->next)
    {
        if (a->schedule_hidden || !st_track_visible(a)) continue;
        if (index++ < offset) continue;
        switch (field)
        {
            case 0: values[written] = (float)a->loc.lat; break;
            case 1: values[written] = (float)a->loc.lon; break;
            case 2: values[written] = a->drawinfo.heading; break;
            case 3: values[written] = st_vessel_actual_speed_mps(a); break;
            case 4: values[written] = (float)(a->route ? a->route->ship_kind + 1 : 0); break;
            case 5: values[written] = (float)a->runtime_id; break;
            case 6: {
                float length = 2.f * st_vessel_semilen_m(a);
                values[written] = isfinite(length) && length > 0.f ? length : 0.f;
                break;
            }
            case 7: {
                float beam = a->vessel ? (float)a->vessel->beam_m : 0.f;
                values[written] = isfinite(beam) && beam > 0.f ? beam : 0.f;
                break;
            }
            default: values[written] = 0.f; break;
        }
        ++written;
    }
    return written;
}

/*
 * Stage 54E.2
 * Textual vessel identity telemetry.
 *
 * Record format:
 * runtime_id TAB catalogue_id TAB vessel_name TAB route_name LF
 *
 * Runtime IDs allow records to be matched independently
 * of their position in the numeric telemetry arrays.
 */

#define ST_IDENTITY_BUFFER_SIZE (ST_TELEMETRY_MAX * 1024)

static XPLMDataRef st_telemetry_identity_ref = NULL;

static char st_identity_buffer[ST_IDENTITY_BUFFER_SIZE];


static void st_identity_clean(
    char *dest,
    size_t size,
    const char *source)
{
    size_t i = 0;

    if (!size)
        return;

    if (!source)
        source = "";

    while (*source && i + 1 < size) {

        unsigned char ch = (unsigned char)*source++;

        if (ch < 32 || ch == 127)
            ch = ' ';

        dest[i++] = (char)ch;
    }

    dest[i] = '\0';
}


static int st_telemetry_identity(
    void *refcon,
    void *out_values,
    int offset,
    int max)
{
    active_route_t *a;
    int count;
    int index = 0;
    int used = 0;

    (void)refcon;

    count = st_telemetry_count(NULL);

    for (a = active_routes;
         a && index < count;
         a = a->next) {
        if (a->schedule_hidden || !st_track_visible(a)) continue;
        ++index;

        char catalogue[64];
        char name[128];
        char route[768];

        int remaining;
        int written;

        st_identity_clean(
            catalogue,
            sizeof(catalogue),
            a->vessel ? a->vessel->ship_id : "LEGACY"
        );

        st_identity_clean(
            name,
            sizeof(name),
            a->vessel ? a->vessel->name : "Legacy vessel"
        );

        st_identity_clean(
            route,
            sizeof(route),
            a->route && a->route->name
                ? a->route->name : "Unnamed"
        );

        remaining = ST_IDENTITY_BUFFER_SIZE - used;

        if (remaining <= 1)
            break;

        written = snprintf(
            st_identity_buffer + used,
            (size_t)remaining,
            "%u\t%s\t%s\t%s\n",
            a->runtime_id,
            catalogue,
            name,
            route
        );

        if (written < 0 || written >= remaining)
            break;

        used += written;
    }

    if (!out_values)
        return used;

    if (offset < 0 || max <= 0 || offset >= used)
        return 0;

    if (max > used - offset)
        max = used - offset;

    memcpy(
        out_values,
        st_identity_buffer + offset,
        (size_t)max
    );

    return max;
}

static void st_register_telemetry(void)
{
    int i;
    for (i = 0; i < 8; ++i)
        if (!st_telemetry_refs[i])
            st_telemetry_refs[i] = XPLMRegisterDataAccessor(
                st_telemetry_names[i], xplmType_FloatArray, 0,
                NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                st_telemetry_array, NULL, NULL, NULL,
                (void *)(intptr_t)i, NULL);
    if (!st_telemetry_identity_ref)
        st_telemetry_identity_ref = XPLMRegisterDataAccessor(
            "seatraffic/ships/identity",
            xplmType_Data,
            0,
            NULL, NULL,
            NULL, NULL,
            NULL, NULL,
            NULL, NULL,
            NULL, NULL,
            st_telemetry_identity, NULL,
            NULL, NULL
        );

    if (st_telemetry_identity_ref)
        XPLMDebugString(
            "SeaTraffic: Stage 54E.2 ship telemetry registered "
            "(8 numeric + 1 identity datarefs)\n"
        );
    else
        XPLMDebugString(
            "SeaTraffic: WARNING: Identity dataref registration failed\n"
        );
}
static void st_unregister_telemetry(void)
{
    int i;

    if (st_telemetry_identity_ref) {
        XPLMUnregisterDataAccessor(
            st_telemetry_identity_ref
        );

        st_telemetry_identity_ref = NULL;
    }
    for (i = 0; i < 8; ++i)
        if (st_telemetry_refs[i])
        {
            XPLMUnregisterDataAccessor(st_telemetry_refs[i]);
            st_telemetry_refs[i] = NULL;
        }
}

static XPLMMenuID my_menu_id; // nst0022 2.1
static int my_menu_index = -1; /* Index in X-Plane Plugins menu */
#ifdef DO_ACTIVE_LIST
static XPLMWindowID windowId = NULL;
static int drawtime, drawmax;		/* clock time taken in last main loop [us] */
# if IBM
static __int64 ticks_per_sec;
# endif
#endif

// prototypes nst0022 2.1

static void toggle_menu_item(   menu_index_t          menu_index_itemx,
                                XPLMMenuCheck       * check);
static void get_prefs();
static void put_prefs();

void create_our_map_layer(      const char          * mapIdentifier,
                                void                * refcon);

static void prep_cache(         XPLMMapLayerID        layerID,
                                const float         * inTotalMapBoundsLeftTopRightBottom,
                                XPLMMapProjectionID   projectionID,
                                void                * inRefcon);

static void draw_markings(      XPLMMapLayerID        layerID,
                                const float         * inMapBoundsLeftTopRightBottom,
                                float                 zoomRatio,
                                float                 mapUnitsPerUserInterfaceUnit,
                                XPLMMapStyle          mapStyle,
                                XPLMMapProjectionID   projectionID,
                                void                * inRefcon);

static void draw_marking_icons( XPLMMapLayerID        layerID,
                                const float         * inMapBoundsLeftTopRightBottom,
                                float                 zoomRatio,
                                float                 mapUnitsPerUserInterfaceUnit,
                                XPLMMapStyle          mapStyle,
                                XPLMMapProjectionID   projectionID,
                                void                * inRefcon);

static void draw_marking_labels(XPLMMapLayerID        layerID,
                                const float         * inMapBoundsLeftTopRightBottom,
                                float                 zoomRatio,
                                float                 mapUnitsPerUserInterfaceUnit,
                                XPLMMapStyle          mapStyle,
                                XPLMMapProjectionID   projectionID,
                                void                * inRefcon);

static void will_be_deleted(    XPLMMapLayerID        layerID,
                                void                * inRefcon);

static float distanceto(loc_t a, loc_t b);
static inline int st_local_tile(tile_t tile, loc_t loc)
{
    return ((abs(tile.south - (int) floorf(loc.lat)) <= TILE_RANGE) &&
            (abs(tile.west  - (int) floorf(loc.lon)) <= TILE_RANGE));
}


static inline int inrange(tile_t tile, loc_t loc)
{
    if (!st_tracking_km) return st_local_tile(tile, loc);
    return distanceto(st_tracking_origin, loc) <= st_tracking_km * 1000.f;
}

static int st_route_in_coverage(route_t *r, int local)
{
    if (!r || !r->path) return 0;
    for (int k=0; k<r->pathlen; ++k)
        if (local ? st_local_tile(current_tile, r->path[k]) && inrange(current_tile, r->path[k]) : inrange(current_tile, r->path[k])) return 1;
    return 0;
}

static inline int indrawrange(float xdist, float ydist)
{
    return (xdist*xdist + ydist*ydist <= st_draw_distance*st_draw_distance);
}

//static inline int inreflectrange(float xdist, float ydist)
//{
//    return (xdist*xdist + ydist*ydist <= DRAW_REFLECT*DRAW_REFLECT);
//}

static inline int inwakerange(float xdist, float ydist)
{
    float limit = fminf(DRAW_WAKE, st_draw_distance);
    return (xdist*xdist + ydist*ydist <= limit*limit);
}



/* Stage 6B.9: shorter, less-overlapping world-fixed wake patches. */
#define ST_TRAIL_ROUTES 256
#define ST_TRAIL_PATCHES 28
#define ST_TRAIL_INTERVAL 2.0f
#define ST_TRAIL_LIFETIME 16.0f
#define ST_TRAIL_LIFETIME_BIG 48.0f
#define ST_TRAIL_LIFETIME_MED 24.0f
#define ST_TRAIL_MIN_SPEED (2.0f * 1852.0f / 3600.0f)
#define ST_BOW_MIN_SPEED (5.0f * 1852.0f / 3600.0f)

static int st_side_speed_ready(const active_route_t *a, float speed)
{
    float cruise = st_vessel_speed_mps(a);
    return cruise > 0.0f && speed >= ST_TRAIL_MIN_SPEED &&
           speed >= 0.98f * cruise;
}

/*
 * Stage 54F.4b:
 * Independent outward-spreading ripple wakes.
 */
/* Start moving ripple pairs before full cruising speed.  Attached hull-side
 * foam retains its accepted 98% gate.  The common two-knot minimum, wake
 * enable, rendering range, berth state and global instance limit remain
 * unchanged. Use the effective route/catalogue cruising speed. */
#define ST_RIPPLE_START_FRACTION 0.75f

static int st_ripple_speed_ready(const active_route_t *a, float speed)
{
    float cruise = st_vessel_speed_mps(a);
    return isfinite(cruise) && isfinite(speed) && cruise > 0.0f &&
           speed >= ST_TRAIL_MIN_SPEED &&
           speed >= ST_RIPPLE_START_FRACTION * cruise;
}

/* Macro L5.16: carry the lateral ripple trail to the stern wake tail.
 * Keep the global instance budget; space emissions further apart on
 * long wakes instead of overwriting live pairs at a fixed interval. */
#define ST_RIPPLE_PAIRS          28
#define ST_RIPPLE_INTERVAL       2.0f
#define ST_RIPPLE_MIN_LIFETIME  24.0f
#define ST_RIPPLE_MAX_LIFETIME  96.0f
#define ST_RIPPLE_PROPAGATION    1.5f
#define ST_RIPPLE_HEIGHT         0.120f
#define ST_RIPPLE_MAX_INSTANCES  512
#define ST_RIPPLE_ORIGIN_LENGTH  0.10f
#define ST_RIPPLE_ORIGIN_BEAM    0.35f

typedef struct {
    XPLMInstanceRef instance[2];

    double latitude[2];
    double longitude[2];
    double altitude[2];

    float heading;
    float born;
    float lifetime;  /* Fixed at emission; old waves do not follow the ship. */

    int fade;
    int active;

} st_ripple_pair_t;

static unsigned int st_ripple_instance_count = 0;

typedef struct {
    XPLMInstanceRef instance;
    XPLMDrawInfo_t pos;
    float born;
    int fade;
    int active;
} st_wake_patch_t;
typedef struct {
    active_route_t *owner;
    float last_spawn;
    int next_patch;
    XPLMInstanceRef bow_instance;
    XPLMInstanceRef side_instance;
    XPLMInstanceRef stern_instance;

    float last_ripple_spawn;
    int next_ripple;

    st_ripple_pair_t ripples[ST_RIPPLE_PAIRS];
    st_wake_patch_t patches[ST_TRAIL_PATCHES];
} st_wake_trail_t;
static st_wake_trail_t st_trails[ST_TRAIL_ROUTES];
static XPLMObjectRef st_patch_objects[3][3] = {{NULL}};
static XPLMObjectRef st_bow_objects[3] = {NULL};
static XPLMObjectRef st_side_objects[3] = {NULL};

/*
 * Stage 54D.1
 * Individual vessel wake configuration.
 */

/* Macro N4.3: the actual vessel category takes precedence over the route.
 * A sailing vessel has hull-driven wake, not a powered propeller wash. */
static int st_sailing_wake(const active_route_t *a)
{
    if (!a)
        return 0;
    if (a->vessel && (int)a->vessel->category >= 0 &&
        a->vessel->category < ship_kind_count)
        return a->vessel->category == sail;
    return a->route && a->route->ship_kind == sail;
}

static int st_vessel_wake_enabled(const active_route_t *a)
{
    if (!a)
        return 0;

    /*
     * Stage 56B.5:
     * Explicit route wake enable/disable takes priority.
     */

    if (a->settings && a->settings->wake_enabled != -1)
        return a->settings->wake_enabled != 0;

    /* Legacy vessels retain their existing wakes. */
    if (!a->vessel)
        return 1;

    return a->vessel->wake_enabled != 0;
}


/*
 * Stage 54F.2
 * Dimension-aware wake geometry.
 *
 * Individual vessel models use a bow-based origin:
 *     bow   = local Z 0
 *     stern = local Z vessel length
 *
 * Legacy vessels retain their original positioning.
 */

static inline float st_wake_length_m(
    const active_route_t *a)
{
    float length = 2.0f * st_vessel_semilen_m(a);

    return isfinite(length) && length > 0.0f
        ? length : 0.0f;
}


static inline float st_wake_beam_m(
    const active_route_t *a)
{
    if (a && a->vessel) {
        float beam = (float)a->vessel->beam_m;

        if (isfinite(beam) && beam > 0.0f)
            return beam;
    }

    /*
     * Legacy vessel beam is not available.
     * Zero indicates that legacy geometry must be used.
     */
    return 0.0f;
}


static inline float st_wake_stern_offset_m(
    const active_route_t *a)
{
    if (a && a->vessel)
        return st_wake_length_m(a);

    /* Preserve the original legacy stern offset. */
    return st_vessel_semilen_m(a) * 0.93f;
}


static int st_wake_kind(const active_route_t *a)
{
    /*
     * Stage 56B.5:
     * Route wake size overrides the catalogue setting.
     *
     * Explicit AUTO uses vessel dimensions rather than
     * inheriting an explicit catalogue wake category.
     */

    if (a && a->settings) {
        switch (a->settings->wake_size) {

            case ST_ROUTE_WAKE_SMALL:
                return 0;

            case ST_ROUTE_WAKE_MEDIUM:
                return 1;

            case ST_ROUTE_WAKE_LARGE:
                return 2;

            case ST_ROUTE_WAKE_AUTO:
                return st_vessel_semilen_m(a) >= WAKE_BIG ? 2 :
                       st_vessel_semilen_m(a) >= WAKE_MED ? 1 : 0;

            case ST_ROUTE_WAKE_INHERIT:
            default:
                break;
        }
    }

    if (a && a->vessel) {
        switch (a->vessel->wake_size) {

            case ST_WAKE_SMALL:
                return 0;

            case ST_WAKE_MEDIUM:
                return 1;

            case ST_WAKE_LARGE:
                return 2;

            case ST_WAKE_AUTO:
            default:
                break;
        }
    }

    /* Automatic selection from effective half-length. */
    return st_vessel_semilen_m(a) >= WAKE_BIG ? 2 :
           st_vessel_semilen_m(a) >= WAKE_MED ? 1 : 0;
}

/* Same age limit for the shared stern patches and ripple reach calculation.
 * These choices already include route/catalogue wake size overrides. */
static float st_trail_lifetime(int kind)
{
    return kind == 2 ? ST_TRAIL_LIFETIME_BIG :
           kind == 1 ? ST_TRAIL_LIFETIME_MED :
                       ST_TRAIL_LIFETIME;
}

/* On a steady course, a stern patch begins about 90 percent of the
 * vessel length behind the ripple origin. Allow the time needed to
 * travel that distance, plus one patch interval for the tail overlap.
 * Small ships retain at least their original 24-second trail.
 * Bound very long or unusually slow vessels for predictable resource use.
 * These are age-based wake reach estimates, not a rigid ship-relative mesh. */
static float st_ripple_lifetime_for(float length, float speed, int kind)
{
    if (!isfinite(length) || length <= 0.0f ||
        !isfinite(speed) || speed < ST_TRAIL_MIN_SPEED)
        return ST_RIPPLE_MIN_LIFETIME;

    float lifetime = st_trail_lifetime(kind) +
        (length * (1.0f - ST_RIPPLE_ORIGIN_LENGTH)) / speed +
        ST_TRAIL_INTERVAL;
    return fminf(ST_RIPPLE_MAX_LIFETIME,
                 fmaxf(ST_RIPPLE_MIN_LIFETIME, lifetime));
}

static float st_ripple_interval_for(float lifetime)
{
    /* Reserve one slot for the emission/expiry boundary. */
    return fmaxf(ST_RIPPLE_INTERVAL,
                 lifetime / (ST_RIPPLE_PAIRS - 1));
}

/* Sailing ripples start at the existing softer intermediate stage, fade to
 * the final stage, expire sooner and are emitted less often.  No new textures
 * or changes to the other fourteen categories' wake profile are needed. */
static float st_profile_ripple_lifetime(const active_route_t *a, float lifetime)
{
    return st_sailing_wake(a) ? fminf(lifetime, 24.0f) : lifetime;
}

static float st_profile_ripple_interval(const active_route_t *a, float lifetime)
{
    float interval = st_ripple_interval_for(lifetime);
    return st_sailing_wake(a) ? fmaxf(interval, 4.0f) : interval;
}

static int st_profile_ripple_fade(const active_route_t *a, float age, float lifetime)
{
    if (st_sailing_wake(a))
        return age < lifetime * 0.5f ? 1 : 2;
    return age < lifetime / 3.0f ? 0 :
           age < lifetime * (2.0f / 3.0f) ? 1 : 2;
}

/*
 * Stage 54F.4b:
 * Ripple instance management.
 */

static int st_ripple_resources_ready(
    const active_route_t *a)
{
    if (!a || !a->vessel ||
        !st_vessel_wake_enabled(a))
        return 0;

    for (int side = 0; side < 2; side++)
    {
        for (int fade = 0; fade < 3; fade++)
        {
            if (!a->vessel->ripple_wake_ref[side][fade])
                return 0;
        }
    }

    return 1;
}


static void st_ripple_destroy_instances(
    st_ripple_pair_t *p)
{
    for (int side = 0; side < 2; side++)
    {
        if (p->instance[side])
        {
            XPLMDestroyInstance(p->instance[side]);

            p->instance[side] = NULL;

            if (st_ripple_instance_count > 0)
                st_ripple_instance_count--;
        }
    }
}


static void st_ripple_destroy(
    st_ripple_pair_t *p)
{
    st_ripple_destroy_instances(p);

    memset(p, 0, sizeof(*p));
}


static void st_ripples_clear(
    st_wake_trail_t *t)
{
    for (int i = 0; i < ST_RIPPLE_PAIRS; i++)
        st_ripple_destroy(&t->ripples[i]);

    t->next_ripple = 0;
    t->last_ripple_spawn = -1000.0f;
}


/*
 * Create a complete port/starboard pair.
 * Do not retain incomplete pairs.
 */

static int st_ripple_create_instances(
    st_ripple_pair_t *p,
    const active_route_t *a,
    int fade)
{
    if (!st_ripple_resources_ready(a) ||
        fade < 0 || fade > 2)
        return 0;

    if (st_ripple_instance_count + 2 >
        ST_RIPPLE_MAX_INSTANCES)
        return 0;

    for (int side = 0; side < 2; side++)
    {
        p->instance[side] = XPLMCreateInstance(
            a->vessel->ripple_wake_ref[side][fade],
            drefs
        );

        if (!p->instance[side])
        {
            st_ripple_destroy_instances(p);
            return 0;
        }

        st_ripple_instance_count++;
    }

    p->fade = fade;

    return 1;
}


/*
 * Reconstruct the original ripple positions from
 * geographical coordinates.
 *
 * Apply outward movement using the heading saved
 * when the ripple pair was generated.
 */

static int st_ripple_position(
    st_ripple_pair_t *p,
    float age)
{
    float angle;
    float spread;
    float dummy = 0.0f;

    if (!isfinite(age) ||
        age < 0.0f ||
        !isfinite(p->lifetime) ||
        age >= p->lifetime ||
        !isfinite(p->heading))
        return 0;

    angle = p->heading *
        (float)(M_PI / 180.0);

    spread = age * ST_RIPPLE_PROPAGATION;

    for (int side = 0; side < 2; side++)
    {
        double x, y, z;

        /*
         * X-Plane model coordinates:
         * negative X = port
         * positive X = starboard
         */

        float lateral = side == 0
            ? -spread
            : spread;

        XPLMDrawInfo_t pos = {0};

        if (!p->instance[side])
            return 0;

        XPLMWorldToLocal(
            p->latitude[side],
            p->longitude[side],
            p->altitude[side],
            &x, &y, &z
        );

        if (!isfinite(x) ||
            !isfinite(y) ||
            !isfinite(z))
            return 0;

        pos.structSize = sizeof(pos);

        pos.x = (float)x +
            cosf(angle) * lateral;

        pos.z = (float)z +
            sinf(angle) * lateral;

        pos.y = (float)y +
            ST_RIPPLE_HEIGHT;

        pos.heading = p->heading;
        pos.pitch = 0.0f;
        pos.roll = 0.0f;

        XPLMInstanceSetPosition(
            p->instance[side],
            &pos,
            &dummy
        );
    }

    return 1;
}


/*
 * Update existing ripples independently of
 * the current position and heading of the vessel.
 */

static void st_ripples_update(
    st_wake_trail_t *t,
    float now)
{
    if (!st_ripple_resources_ready(t->owner))
    {
        st_ripples_clear(t);
        return;
    }

    for (int i = 0; i < ST_RIPPLE_PAIRS; i++)
    {
        st_ripple_pair_t *p = &t->ripples[i];

        if (!p->active)
            continue;

        float age = now - p->born;

        if (!isfinite(age) ||
            age < 0.0f ||
            !isfinite(p->lifetime) ||
            age >= p->lifetime)
        {
            st_ripple_destroy(p);
            continue;
        }

        /* Stretch the existing three fade stages with the wake reach. */
        int fade = st_profile_ripple_fade(t->owner, age, p->lifetime);

        if (fade != p->fade)
        {
            st_ripple_destroy_instances(p);

            if (!st_ripple_create_instances(
                    p, t->owner, fade))
            {
                st_ripple_destroy(p);
                continue;
            }
        }

        if (!st_ripple_position(p, age))
            st_ripple_destroy(p);
    }
}


/*
 * Generate a new ripple pair near the forward
 * hull section.
 *
 * Save its geographical position and heading.
 * Subsequent vessel movement does not alter
 * the original ripple position.
 */

static void st_ripple_spawn(
    st_wake_trail_t *t,
    active_route_t *a,
    float now,
    float speed)
{
    float length;
    float beam;
    float angle;
    float rear;
    float half_width;
    float lifetime;

    st_ripple_pair_t *p;

    if (!st_ripple_resources_ready(a))
        return;

    if (!isfinite(now) || !st_ripple_speed_ready(a, speed))
        return;

    length = st_wake_length_m(a);
    beam = st_wake_beam_m(a);

    if (length <= 0.0f || beam <= 0.0f)
        return;

    lifetime = st_profile_ripple_lifetime(a,
        st_ripple_lifetime_for(length, speed, st_wake_kind(a)));

    if (now < t->last_ripple_spawn)
        t->last_ripple_spawn = -1000.0f;

    if (now - t->last_ripple_spawn <
        st_profile_ripple_interval(a, lifetime))
        return;

    t->last_ripple_spawn = now;

    if (!isfinite(a->drawinfo.x) ||
        !isfinite(a->drawinfo.y) ||
        !isfinite(a->drawinfo.z) ||
        !isfinite(a->drawinfo.heading))
        return;

    angle = a->drawinfo.heading *
        (float)(M_PI / 180.0);

    rear = length *
        ST_RIPPLE_ORIGIN_LENGTH;

    half_width = beam *
        ST_RIPPLE_ORIGIN_BEAM;

    /* Prefer a free slot (e.g. after a change in speed). Only recycle
     * the oldest pair when this vessel's entire ring really is full. */
    int slot = t->next_ripple;
    int oldest = slot;
    for (int i = 0; i < ST_RIPPLE_PAIRS; ++i)
    {
        int index = (t->next_ripple + i) % ST_RIPPLE_PAIRS;
        if (!t->ripples[index].active)
        {
            slot = index;
            break;
        }
        if (t->ripples[index].born < t->ripples[oldest].born)
            oldest = index;
        if (i == ST_RIPPLE_PAIRS - 1)
            slot = oldest;
    }
    p = &t->ripples[slot];

    /* Do not evict a live pair just because another ship is using the
     * global instance budget. A full local ring can recycle its own pair. */
    if (!p->active &&
        st_ripple_instance_count + 2 > ST_RIPPLE_MAX_INSTANCES)
        return;

    st_ripple_destroy(p);
    t->next_ripple = (slot + 1) % ST_RIPPLE_PAIRS;

    p->heading = a->drawinfo.heading;
    p->born = now;
    p->lifetime = lifetime;

    for (int side = 0; side < 2; side++)
    {
        float lateral = side == 0
            ? -half_width
            : half_width;

        double x =
            a->drawinfo.x -
            sinf(angle) * rear +
            cosf(angle) * lateral;

        double z =
            a->drawinfo.z +
            cosf(angle) * rear +
            sinf(angle) * lateral;

        XPLMLocalToWorld(
            x,
            a->drawinfo.y,
            z,
            &p->latitude[side],
            &p->longitude[side],
            &p->altitude[side]
        );

        if (!isfinite(p->latitude[side]) ||
            !isfinite(p->longitude[side]) ||
            !isfinite(p->altitude[side]))
        {
            st_ripple_destroy(p);
            return;
        }
    }

    if (!st_ripple_create_instances(p, a,
            st_profile_ripple_fade(a, 0.0f, lifetime)))
    {
        st_ripple_destroy(p);
        return;
    }

    p->active = 1;

    if (!st_ripple_position(p, 0.0f))
        st_ripple_destroy(p);
}


static void st_patch_destroy(st_wake_patch_t *p)
{
    if (p->instance) XPLMDestroyInstance(p->instance);
    memset(p, 0, sizeof(*p));
}
static void st_trail_clear(st_wake_trail_t *t)
{
    int j;

    st_ripples_clear(t);
    for (j=0; j<ST_TRAIL_PATCHES; ++j) st_patch_destroy(&t->patches[j]);
    if (t->bow_instance) XPLMDestroyInstance(t->bow_instance);
    if (t->side_instance) XPLMDestroyInstance(t->side_instance);
    if (t->stern_instance) XPLMDestroyInstance(t->stern_instance);
    memset(t, 0, sizeof(*t));
}
static void st_trails_clear_all(void)
{
    int i;
    for (i=0; i<ST_TRAIL_ROUTES; ++i) st_trail_clear(&st_trails[i]);
}
static void st_trails_sync(void)
{
    int i;
    for (i=0; i<ST_TRAIL_ROUTES; ++i) {
        active_route_t *a;
        if (!st_trails[i].owner) continue;
        for (a=active_routes; a && a!=st_trails[i].owner; a=a->next) { }
        if (!a) st_trail_clear(&st_trails[i]);
    }
}
static st_wake_trail_t *st_trail_for(active_route_t *a)
{
    int i;
    st_wake_trail_t *empty=NULL;
    for (i=0; i<ST_TRAIL_ROUTES; ++i) {
        if (st_trails[i].owner==a) return &st_trails[i];
        if (!st_trails[i].owner && !empty) empty=&st_trails[i];
    }
    if (empty) {
        empty->owner = a;
        empty->last_spawn = -1000.0f;
        empty->last_ripple_spawn = -1000.0f;
    }
    return empty;
}
static void st_wake_trails_update(float now, float view_x, float view_z)
{
    active_route_t *a;
    int i,j;
    float dummy=0.0f;
    st_trails_sync();
    for (i=0; i<ST_TRAIL_ROUTES; ++i) {
        st_wake_trail_t *t=&st_trails[i];
        if (!t->owner) continue;

        if (!st_vessel_wake_enabled(t->owner)) {
            st_trail_clear(t);
            continue;
        }

        /*
         * Stage 57A.5b:
         *
         * Attached wakes depend on instantaneous
         * vessel speed and rendering eligibility.
         *
         * Historical patches and ripple pairs
         * remain independent and fade normally.
         */
        float speed = st_vessel_actual_speed_mps(t->owner);
        int attached_wake_eligible = speed >= ST_TRAIL_MIN_SPEED &&
            inwakerange(t->owner->drawinfo.x-view_x,
                        t->owner->drawinfo.z-view_z);

        if (t->bow_instance &&
            (!attached_wake_eligible || speed < ST_BOW_MIN_SPEED)) {
            XPLMDestroyInstance(t->bow_instance);
            t->bow_instance = NULL;
        }
        if (t->side_instance &&
            (!attached_wake_eligible || !st_side_speed_ready(t->owner, speed))) {
            XPLMDestroyInstance(t->side_instance);
            t->side_instance = NULL;
        }
        if (t->stern_instance && !attached_wake_eligible) {
            XPLMDestroyInstance(t->stern_instance);
            t->stern_instance = NULL;
        }

        /*
         * Preserve the individual stern resource
         * eligibility check.
         */
        if (t->stern_instance &&
            (!t->owner->vessel ||
             !t->owner->vessel->stern_wake_ref))
        {
            XPLMDestroyInstance(t->stern_instance);
            t->stern_instance = NULL;
        }

        /*
         * Independent ripples continue spreading
         * until their own lifetime expires.
         */
        st_ripples_update(t, now);

        for (j=0; j<ST_TRAIL_PATCHES; ++j) {
            st_wake_patch_t *p=&t->patches[j];
            float age;
            int fade, kind;
            float lifetime, fade1, fade2;
            if (!p->active) continue;
            /* Do not retain powered stern patches for sailing vessels. */
            if (st_sailing_wake(t->owner)) { st_patch_destroy(p); continue; }
            age=now-p->born;
            kind=st_wake_kind(t->owner);
            lifetime=st_trail_lifetime(kind);
            fade1=(kind==2) ? 15.0f :
      (kind==1) ? 7.5f : 5.0f;
            fade2=(kind==2) ? 33.0f :
      (kind==1) ? 16.5f : 11.0f;
            if (age<0.0f || age>=lifetime) { st_patch_destroy(p); continue; }
            fade=age<fade1 ? 0 : age<fade2 ? 1 : 2;
            if (fade!=p->fade) {
                if (p->instance) XPLMDestroyInstance(p->instance);
                p->instance=st_patch_objects[kind][fade] ?
                    XPLMCreateInstance(st_patch_objects[kind][fade], drefs) : NULL;
                p->fade=fade;
            }
            if (p->instance) XPLMInstanceSetPosition(p->instance, &p->pos, &dummy);
        }
    }
    for (a=active_routes; a; a=a->next) {
        st_wake_trail_t *t;
        st_wake_patch_t *p;
        int lingering;
        float hdg, rear;
        if (a->schedule_hidden || !a->ship || !a->route || !a->route->path) continue;

        if (!st_vessel_wake_enabled(a)) continue;

        /*
         * Stage 57A.5b:
         * Do not generate new wakes below the
         * minimum instantaneous vessel speed.
         *
         * Existing attached wakes have already
         * been cleaned in the maintenance loop.
         */
        float speed = st_vessel_actual_speed_mps(a);
        if (speed < ST_TRAIL_MIN_SPEED)
            continue;
        if (!inwakerange(a->drawinfo.x-view_x, a->drawinfo.z-view_z)) continue;
        lingering = !a->journey_multi_terminal &&
            ((a->last_node==0 && a->direction==-1) ||
             (a->last_node==a->route->pathlen-1 && a->direction==1));
        t=st_trail_for(a);
        if (!t) continue;
        /* Bow wash follows the bow, and disappears at the dock. */
        if (lingering) {
            if (t->bow_instance) {
                XPLMDestroyInstance(t->bow_instance);
                t->bow_instance=NULL;
            }
            if (t->side_instance) {
                XPLMDestroyInstance(t->side_instance);
                t->side_instance=NULL;
            }

            if (t->stern_instance) {
                XPLMDestroyInstance(t->stern_instance);
                t->stern_instance=NULL;
            }

            continue;
        }
        /*
         * Stage 54F.4a.10:
         * Prefer individual hull-following bow foam.
         * Preserve category wakes as the fallback.
         */
        if (speed >= ST_BOW_MIN_SPEED && !t->bow_instance)
        {
            XPLMObjectRef bow_object =
                st_bow_objects[st_wake_kind(a)];

            if (a->vessel && a->vessel->bow_wake_ref)
                bow_object = a->vessel->bow_wake_ref;

            if (bow_object)
                t->bow_instance =
                    XPLMCreateInstance(bow_object, drefs);
        }
        if (t->bow_instance) {
            XPLMDrawInfo_t bow=a->drawinfo;
            float angle=bow.heading*(float)(M_PI/180.0);
            /* Stage 6B.17B.2: diagnostic bow placement adjustment.
             * Keep the wake OBJ origin inside the forward hull rather than
             * at the extreme bow; lift slightly to reduce water occlusion.
             * No changes to the stern patches, side wakes or ship motion. */
            /*
             * Stage 54F.3:
             * Individual models already have a bow-based origin.
             * Legacy vessels retain their original bow offset.
             */
            float forward = a->vessel
                ? 0.0f
                : st_vessel_semilen_m(a)*0.15f;
            bow.x+=sinf(angle)*forward;
            bow.z-=cosf(angle)*forward;
            bow.y+=0.10f;
            XPLMInstanceSetPosition(t->bow_instance,&bow,&dummy);
        }
        /*
         * Stage 54F.4a:
         * Prefer individual hull-following side foam.
         * Preserve category wakes as the fallback.
         */

        int side_ready = st_side_speed_ready(a, speed);
        if (side_ready && !t->side_instance)
        {
            XPLMObjectRef side_object =
                st_side_objects[st_wake_kind(a)];

            if (a->vessel && a->vessel->side_wake_ref)
                side_object = a->vessel->side_wake_ref;

            if (side_object)
                t->side_instance =
                    XPLMCreateInstance(side_object, drefs);
        }
        if (t->side_instance) {
            XPLMDrawInfo_t sides=a->drawinfo;
            /*
             * Stage 54F.4a.6:
             * Raise individual hull-side foam slightly
             * to test water-surface occlusion.
             * Preserve legacy and fallback wake height.
             */
            sides.y += (a->vessel &&
                        a->vessel->side_wake_ref)
                       ? 0.100f
                       : 0.045f;
            XPLMInstanceSetPosition(t->side_instance,&sides,&dummy);
        }
        /*
         * Stage 54F.4a.9:
         * Individual stern infill follows the vessel.
         *
         * The OBJ uses the original bow-based origin
         * and already contains the stern Z coordinates.
         *
         * No legacy centre or stern offset is required.
         */
        if (a->vessel && a->vessel->stern_wake_ref)
        {
            if (!t->stern_instance)
                t->stern_instance = XPLMCreateInstance(
                    a->vessel->stern_wake_ref,
                    drefs
                );

            if (t->stern_instance)
            {
                XPLMDrawInfo_t stern = a->drawinfo;

                stern.structSize = sizeof(XPLMDrawInfo_t);
                stern.y += 0.100f;

                XPLMInstanceSetPosition(
                    t->stern_instance,
                    &stern,
                    &dummy
                );
            }
        }

        /*
         * Generate outward-spreading ripple pairs.
         * This is independent of stern patch timing.
         */
        if (st_ripple_speed_ready(a, speed))
            st_ripple_spawn(t, a, now, speed);

        /* Keep the individual, hull-following stern infill above.  Sailing
         * vessels do not emit the broad shared motor/propeller wash. */
        if (st_sailing_wake(a)) continue;

        if (now-t->last_spawn<ST_TRAIL_INTERVAL) continue;
        p=&t->patches[t->next_patch];
        st_patch_destroy(p);
        t->next_patch=(t->next_patch+1)%ST_TRAIL_PATCHES;
        t->last_spawn=now;
        p->active=1;
        p->born=now;
        p->fade=0;
        p->pos=a->drawinfo;
        p->pos.structSize=sizeof(XPLMDrawInfo_t);
        hdg=a->drawinfo.heading*(float)(M_PI/180.0);
        rear=st_wake_stern_offset_m(a);
        p->pos.x-=sinf(hdg)*rear;
        p->pos.z+=cosf(hdg)*rear;
        p->pos.y+=0.04f;
        p->instance=st_patch_objects[st_wake_kind(a)][0] ?
            XPLMCreateInstance(st_patch_objects[st_wake_kind(a)][0],drefs) : NULL;
        if (p->instance) XPLMInstanceSetPosition(p->instance,&p->pos,&dummy);
    }
}
static void st_patch_objects_load(void)
{
    int k,f;
    char path[PATH_MAX];
    for (k=0;k<3;++k) for(f=0;f<3;++f) {
        snprintf(path,sizeof(path),"%sst_wake_%d_%d.obj",relpath,k,f);
        st_patch_objects[k][f]=loadobject(path);
    }
    for (k=0;k<3;++k) {
        snprintf(path,sizeof(path),"%sst_wake_bow_%d.obj",relpath,k);
        st_bow_objects[k]=loadobject(path);
        snprintf(path,sizeof(path),"%sst_wake_side_%d.obj",relpath,k);
        st_side_objects[k]=loadobject(path);
    }
}
static void st_patch_objects_unload(void)
{
    int k,f;
    st_trails_clear_all();
    for (k=0;k<3;++k) for(f=0;f<3;++f) {
        if (st_patch_objects[k][f]) XPLMUnloadObject(st_patch_objects[k][f]);
        st_patch_objects[k][f]=NULL;
    }
    for (k=0;k<3;++k) {
        if (st_bow_objects[k]) XPLMUnloadObject(st_bow_objects[k]);
        st_bow_objects[k]=NULL;
        if (st_side_objects[k]) XPLMUnloadObject(st_side_objects[k]);
        st_side_objects[k]=NULL;
    }
}

/* Great circle distance, using Haversine formula. http://mathforum.org/library/drmath/view/51879.html */
static float distanceto(loc_t a, loc_t b)
{
    float slat=sinf((b.lat-a.lat) * (float) (M_PI/360));
    float slon=sinf((b.lon-a.lon) * (float) (M_PI/360));
    float aa=slat*slat + cosf(a.lat * (float) (M_PI/180)) * cosf(b.lat * (float) (M_PI/180)) * slon*slon;
    aa = fmaxf(0.f, fminf(1.f, aa));
    return RADIUS*2 * atan2f(sqrtf(aa), sqrtf(1-aa));
}



/*
 * Stage 57A:
 * Prepare cumulative geographic waypoint distances.
 *
 * Only routes with explicit acceleration or
 * deceleration settings require this allocation.
 *
 * Distances are stored in the original route order,
 * independently of the vessel's direction.
 */
static void st_journey_clock_init(
    active_route_t *a,
    double now
);


/*
 * Initialise the leg containing the current
 * cumulative route position.
 *
 * Ordinary waypoints remain navigation points.
 * Only designated terminals and route endpoints
 * form journey leg boundaries.
 */
/* Macro D: conservative visual acceleration defaults. Explicit rates,
 * including zero (instantaneous transition), retain priority. */
static double st_default_acceleration(const active_route_t *a)
{
    double length = 2.0 * st_vessel_semilen_m(a);
    if (!isfinite(length) || length <= 0.0) length = 30.0;
    return fmax(0.025, fmin(0.15, 3.0 / length));
}

static double st_effective_acceleration(const active_route_t *a)
{
    return a->settings && a->settings->has_acceleration
        ? a->settings->acceleration_mps2 : st_default_acceleration(a);
}

static double st_effective_deceleration(const active_route_t *a)
{
    return a->settings && a->settings->has_deceleration
        ? a->settings->deceleration_mps2 : 1.4 * st_default_acceleration(a);
}

static int st_journey_terminal_leg_init(
    active_route_t *a,
    double position
)
{
    const route_t *route = a->route;

    size_t count =
        route_terminals_count_for_route(
            route->route_id
        );

    double lower = 0.0;
    double upper = a->journey_length_m;

    int lower_node = 0;
    int upper_node = route->pathlen - 1;

    for (size_t i = 0; i < count; i++)
    {
        const st_route_terminal_t *terminal =
            route_terminals_get_for_route(
                route->route_id,
                i
            );

        if (!terminal ||
            terminal->waypoint_index >= route->pathlen)
        {
            return 0;
        }

        unsigned int node =
            terminal->waypoint_index;

        double distance =
            a->journey_distances_m[node];

        if (a->direction > 0)
        {
            if (distance <= position &&
                distance >= lower)
            {
                lower = distance;
                lower_node = (int)node;
            }

            if (distance > position &&
                distance < upper)
            {
                upper = distance;
                upper_node = (int)node;
            }
        }
        else
        {
            if (distance < position &&
                distance > lower)
            {
                lower = distance;
                lower_node = (int)node;
            }

            if (distance >= position &&
                distance <= upper)
            {
                upper = distance;
                upper_node = (int)node;
            }
        }
    }

    /* Circular routes with multiple distinct terminals have no implicit
     * stop at the repeated closing waypoint. Select neighbours cyclically. */
    if (a->journey_circular && count >= 2)
    {
        int first = -1, last = -1, prev = -1, next = -1;
        for (size_t i = 0; i < count; ++i)
        {
            const st_route_terminal_t *t =
                route_terminals_get_for_route(route->route_id, i);
            int n = (int)t->waypoint_index;
            double d = a->journey_distances_m[n];
            if (first < 0 || d < a->journey_distances_m[first]) first = n;
            if (last < 0 || d > a->journey_distances_m[last]) last = n;
            if (d <= position && (prev < 0 || d > a->journey_distances_m[prev])) prev = n;
            if (d > position && (next < 0 || d < a->journey_distances_m[next])) next = n;
        }
        if (first >= 0 && last >= 0 &&
            a->journey_distances_m[first] < a->journey_distances_m[last])
        {
            lower_node = prev < 0 ? last : prev;
            upper_node = next < 0 ? first : next;
            lower = a->journey_distances_m[lower_node];
            upper = a->journey_distances_m[upper_node];
        }
    }

    double start =
        a->direction > 0 ? lower : upper;

    double end =
        a->direction > 0 ? upper : lower;

    double acceleration = st_effective_acceleration(a);
    double deceleration = st_effective_deceleration(a);

    int ok;
    if (a->journey_circular && start > end)
        ok = st_journey_leg_init_wrapped(&a->journey_leg, start, end,
            a->journey_length_m, 1, st_vessel_speed_mps(a),
            acceleration, deceleration);
    else
        ok = st_journey_leg_init(&a->journey_leg, start, end,
            a->journey_length_m, st_vessel_speed_mps(a),
            acceleration, deceleration);
    if (!ok) return 0;

    a->journey_terminal_node =
        a->direction > 0
            ? upper_node
            : lower_node;

    a->journey_waiting = 0;

    return 1;
}

static int st_journey_geometry_init(active_route_t *a)
{
    const route_t *route;
    double total = 0.0;
    double clearance;
    double acceleration;
    double deceleration;

    if (!a)
        return 0;

    if (!a->route)
        return 0;

    a->journey_multi_terminal =
        route_terminals_count_for_route(
            a->route->route_id
        ) > 0;

    route = a->route;

    if (!route || !route->path || route->pathlen < 2)
        return 0;

    if (a->journey_distances_m)
        return 0;

    a->journey_distances_m = calloc(
        route->pathlen,
        sizeof(*a->journey_distances_m)
    );

    if (!a->journey_distances_m)
        goto invalid_geometry;

    for (unsigned int i = 1; i < route->pathlen; i++)
    {
        double segment = distanceto(
            route->path[i - 1],
            route->path[i]
        );

        if (!isfinite(segment) || segment < 0.0)
            goto invalid_geometry;

        total += segment;

        if (!isfinite(total))
            goto invalid_geometry;

        a->journey_distances_m[i] = total;
    }

    if (total <= 0.0)
        goto invalid_geometry;

    /*
     * Provisional symmetric terminal clearance.
     *
     * Keep the existing half-length convention,
     * but prevent clearance from consuming an
     * entire short crossing.
     *
     * The exact rendering origin and terminal
     * positioning are handled during integration.
     */

    clearance = st_vessel_semilen_m(a);

    if (!isfinite(clearance) || clearance < 0.0)
        goto invalid_geometry;

    clearance = fmin(clearance, total * 0.25);

    a->journey_length_m = total;
    a->journey_clearance_m = clearance;

    if (a->journey_multi_terminal)
    {
        /*
         * Explicit terminal positions are shared
         * between arrival and departure legs.
         *
         * Physical hull clearance is handled
         * separately from the motion profile.
         */
        a->journey_clearance_m = 0.0;

        a->journey_circular =
            a->settings &&
            a->settings->route_mode ==
                ST_ROUTE_MODE_CIRCULAR;

        if (a->journey_circular)
        {
            unsigned int last =
                route->pathlen - 1;

            /*
             * Circular operation requires a
             * genuinely closed route.
             *
             * Do not teleport between different
             * geographical endpoints.
             */
            if (route->path[0].lat !=
                    route->path[last].lat ||
                route->path[0].lon !=
                    route->path[last].lon)
            {
                XPLMDebugString(
                    "SeaTraffic: Circular route "
                    "requires identical endpoints\n"
                );

                goto invalid_geometry;
            }

            a->direction = 1;

            if (a->last_node == (int)last)
                a->last_node = 0;
        }

        if (a->last_node < 0 ||
            a->last_node >= route->pathlen)
        {
            goto invalid_geometry;
        }

        if (a->last_node == 0 &&
            a->direction < 0)
        {
            a->direction = 1;
        }

        if (a->last_node == route->pathlen - 1 &&
            a->direction > 0)
        {
            a->direction = -1;
        }

        if (!st_journey_terminal_leg_init(
                a,
                a->journey_distances_m[a->last_node]))
        {
            goto invalid_geometry;
        }

        /*
         * Retain the existing journey-profile flag
         * for movement dispatch and suspend/resume.
         */
        a->journey_profile = a->journey_leg.profile;

        return 1;
    }

    acceleration = st_effective_acceleration(a);
    deceleration = st_effective_deceleration(a);

    if (!st_motion_profile_init(
            &a->journey_profile,
            total - 2.0 * clearance,
            st_vessel_speed_mps(a),
            acceleration,
            deceleration))
    {
        goto invalid_geometry;
    }

    return 1;

invalid_geometry:

    free(a->journey_distances_m);

    a->journey_distances_m = NULL;
    a->journey_length_m = 0.0;
    a->journey_clearance_m = 0.0;

    memset(
        &a->journey_profile,
        0,
        sizeof(a->journey_profile)
    );

    /* Unconfigured routes retain the legacy fallback if geometry or
     * allocation cannot support a motion profile. */
    return !a->journey_multi_terminal &&
        (!a->settings || (!a->settings->has_acceleration &&
                          !a->settings->has_deceleration));
}


/* Bearing of b from a [radians] http://mathforum.org/library/drmath/view/55417.html */
static float headingto(loc_t a, loc_t b)
{
    float lat1=(a.lat * (float) (M_PI/180));
    float lon1=(a.lon * (float) (M_PI/180));
    float lat2=(b.lat * (float) (M_PI/180));
    float lon2=(b.lon * (float) (M_PI/180));
    float clat2=cosf(lat2);
    return fmodf(atan2f(sinf(lon2-lon1)*clat2, cosf(lat1)*sinf(lat2)-sinf(lat1)*clat2*cosf(lon2-lon1)), (float) (M_PI*2));
}


/* Location distance d along heading h from a [degrees]. Assumes d < circumference/4. http://williams.best.vwh.net/avform.htm#LL */
static void displaced(loc_t a, double h, double d, dloc_t *b)
{
    double lat1=((double) a.lat * M_PI/180);
    double lon1=((double) a.lon * M_PI/180);
    double clat1=cos(lat1);
    double dang=(d/(double)RADIUS);
    double sang=sin(dang);
    b->lat=asin(sin(lat1)*cos(dang)+clat1*sang*cos(h)) * (180*M_1_PI);
    b->lon=(fmod(lon1+asin(sin(h)*sang/clat1)+M_PI, M_PI*2.0) - M_PI) * (180*M_1_PI);
}


/* Macro C: round navigation corners without changing route distances or
 * terminal timing. The quadratic joins both adjacent straight segments.
 * Work in a small local east/north plane, including dateline wrapping. */
static int st_round_corner(active_route_t *a, int node, int direction,
                           double signed_m)
{
    const route_t *r = a->route;
    int last = r->pathlen - 1;
    int prev = node - direction, next = node + direction;
    int seam = node == 0 || node == last;
    if (seam) {
        if (!a->journey_multi_terminal || a->journey_leg.wrap_length_m <= 0.0)
            return 0;
        node = 0;
        prev = direction > 0 ? last - 1 : 1;
        next = direction > 0 ? 1 : last - 1;
    }
    if (prev < 0 || next < 0 || prev > last || next > last)
        return 0;
    double limit = fmin(40.0, fmax(8.0, st_vessel_semilen_m(a)));
    if (fabs(signed_m) >= limit) return 0;
    double incoming = distanceto(r->path[prev], r->path[node]);
    double outgoing = distanceto(r->path[node], r->path[next]);
    double w = fmin(limit, 0.20 * fmin(incoming, outgoing));
    if (w < 1.0 || fabs(signed_m) >= w) return 0;
    if (a->journey_multi_terminal &&
        route_terminals_find(r->route_id, (unsigned int)node)) return 0;
    /* Keep endpoint clearance positions outside the rounded section. */
    if (!a->journey_multi_terminal &&
        (((prev == 0 || prev == last) && incoming - w <= a->journey_clearance_m) ||
         ((next == 0 || next == last) && outgoing - w <= a->journey_clearance_m)))
        return 0;
    double lat = r->path[node].lat, lon = r->path[node].lon;
    double scale = cos(lat * M_PI / 180.0);
    if (fabs(scale) < 0.01) return 0;
    double m = RADIUS * M_PI / 180.0;
    double pe = remainder(r->path[prev].lon - lon, 360.0) * scale * m;
    double pn = (r->path[prev].lat - lat) * m;
    double qe = remainder(r->path[next].lon - lon, 360.0) * scale * m;
    double qn = (r->path[next].lat - lat) * m;
    double pl = hypot(pe, pn), ql = hypot(qe, qn);
    if (pl < 1.0 || ql < 1.0) return 0;
    pe /= pl; pn /= pl; qe /= ql; qn /= ql;
    double dot = -(pe * qe + pn * qn);
    if (dot > 0.9998 || dot < -0.866) return 0;
    double t = (signed_m + w) / (2.0 * w), u = 1.0 - t;
    double east = w * (u*u*pe + t*t*qe);
    double north = w * (u*u*pn + t*t*qn);
    double de = -u*pe + t*qe, dn = -u*pn + t*qn;
    a->loc.lat = lat + north / m;
    a->loc.lon = remainder(lon + east / (m * scale), 360.0);
    a->drawinfo.heading = (float)(atan2(de, dn) * 180.0 / M_PI);
    return 1;
}

static void st_round_segment(active_route_t *a, int start, int end,
                             double offset, double length)
{
    int direction = end > start ? 1 : -1;
    if (!st_round_corner(a, start, direction, offset))
        st_round_corner(a, end, direction, offset - length);
}

/* is this location within distance of the active routes */
static int tooclose(active_route_t *active_routes, loc_t loc, int distance)
{
    active_route_t *active_route = active_routes;
    while (active_route)
    {
        loc_t other;
        if (active_route->new_node)
        {
            /* location hasn't been calculated yet, just use its current node's location */
            other.lat = active_route->route->path[active_route->last_node].lat;
            other.lon = active_route->route->path[active_route->last_node].lon;
        }
        else
        {
            other.lat = active_route->loc.lat;
            other.lon = active_route->loc.lon;
        }
        if (distanceto(loc, other) <= distance) { return 1; }
        active_route = active_route -> next;
    }
    return 0;
}


/* Adjust active routes */
static int st_route_slot(route_t *r)
{
    const st_route_settings_t *s=route_settings_find(r->route_id);
    return active_route_free_slot(active_routes,r,s&&s->schedule_mode?s->vessel_count:1);
}

static void recalc(void)
{
    int active_i, i, j;
    int candidate_n=0;
    route_list_t *candidates=NULL, *local_candidates=NULL;
    int local_n=0, local_active=0;
    active_route_t *a;

    need_recalc=0;

    /* Retire routes that have gone out of range */
    active_i=0;
    a=active_routes;
    while (active_i < active_n && a != NULL)
    {
        if (!(st_tracking_km&&a->k3_plan.peer) &&
            (a->settings && a->settings->schedule_mode ? !st_route_in_coverage(a->route, 0) :
            (st_tracking_km ? !st_track_visible(a) : !inrange(current_tile, a->route->path[a->last_node]))))
        {
            active_route_pop(&active_routes, active_i);			/* retire out-of-range route */
            a=active_route_get(active_routes, active_i);		/* get pointer to next item */
            active_n--;
        }
        else
        {
            if (st_tracking_km && st_local_tile(current_tile, (loc_t){(float)a->loc.lat,(float)a->loc.lon})) local_active++;
            a=a->next;
            active_i++;
        }
    }

    /* Reserve capacity for local traffic as the aircraft moves. */
    if (st_tracking_km) {
        active_i=0; a=active_routes;
        while (a && active_n-local_active > ST_TELEMETRY_MAX-ACTIVE_DEFAULT) {
            if (!a->k3_plan.peer&&!st_local_tile(current_tile,(loc_t){(float)a->loc.lat,(float)a->loc.lon})) {
                active_route_pop(&active_routes,active_i); --active_n;
                a=active_route_get(active_routes,active_i);
            } else { a=a->next; ++active_i; }
        }
    }
    st_trails_sync();
    /* Or if rendering options have changed */
    while (active_n > active_max)
    {
        active_route_pop(&active_routes, rand() % active_n);	/* retire a random route */
        active_n--;
    }

    if (active_n >= active_max) { return; }	/* We have enough routes */

    /* Locate candidate routes */
    int lat_span = st_tracking_km ? (int)ceil(st_tracking_km / 110.0) + 1 : TILE_RANGE;
    double edge = fmin(90.0, fabs(st_tracking_origin.lat) + lat_span);
    int lon_span = st_tracking_km ? (int)fmin(180.0, ceil(st_tracking_km / (110.0 * fmax(0.001, cos(edge*M_PI/180.0)))) + 1) : TILE_RANGE;
    for (i=current_tile.south-lat_span; i<=current_tile.south+lat_span; i++)
        for (j=current_tile.west-lon_span; j<=current_tile.west+lon_span; j++)
        {
            int west = st_tracking_km ? ((j+540)%360)-180 : j;
            route_list_t *route_list=getroutesbytile(i,west);
            while (route_list)
            {
                /* Check it's neither already active nor already a candidate from an adjacent tile */
                if (st_route_slot(route_list->route)>=0 &&
                    !route_list_get_byroute(candidates, route_list->route) &&
                    !route_list_get_byroute(local_candidates, route_list->route))
                {
                    if (st_tracking_km && st_route_in_coverage(route_list->route, 1)) {
                        if (route_list_add(&local_candidates, route_list->route)) local_n++;
                    } else if ((!st_tracking_km || st_route_in_coverage(route_list->route, 0)) &&
                               route_list_add(&candidates, route_list->route)) candidate_n++;
                }
                route_list=route_list->next;
            }
        }

    /* Pick new active routes from candidates */
    if (candidate_n || local_n)
    {
        float now=XPLMGetDataf(ref_monotonic);

        while ((active_n < active_max) && (local_n || (candidate_n && (!st_tracking_km || active_n-local_active < ST_TELEMETRY_MAX-ACTIVE_DEFAULT))))
        {
            int obj_n;
            ship_models_t *models;
            int prefer_local = local_n > 0;
            route_t *newroute = prefer_local ? route_list_pop(&local_candidates, rand() % local_n) : route_list_pop(&candidates, rand() % candidate_n);

            if (!newroute)
            {
                XPLMDebugString("SeaTraffic: Failed to select candidate route\n");
                break;
            }

            if (prefer_local) local_n--; else candidate_n--;

            if (!newroute->path ||
                newroute->pathlen < 2 ||
                newroute->ship_kind < 0 ||
                newroute->ship_kind >= ship_kind_count)
            {
                XPLMDebugString("SeaTraffic: Skipping invalid candidate route\n");
                continue;
            }

            /*
             * Stage 56B: resolve route settings before
             * vessel selection or active route allocation.
             */

            const st_route_settings_t *route_settings =
                route_settings_find(newroute->route_id);

            if (route_settings &&
                route_settings->enabled == 0)
            {
                char message[256];

                snprintf(
                    message,
                    sizeof(message),
                    "SeaTraffic: Route %s disabled by route settings\n",
                    newroute->route_id
                );

                XPLMDebugString(message);
                continue;
            }

            /*
             * Stage 56A: explicit vessel assignments.
             *
             * Assigned routes must not fall back to
             * automatic traffic when their assigned
             * vessels are unavailable.
             */

            const st_vessel_t *custom_vessel = NULL;

            int explicitly_assigned =
                assignments_has_route(
                    newroute->route_id
                );

            if (explicitly_assigned)
            {
                custom_vessel = route_settings && route_settings->schedule_mode
                    ? assignments_available_get(newroute->route_id, 0)
                    : assignments_select_model(newroute->route_id);

                if (!custom_vessel)
                {
                    /*
                     * Explicitly assigned but unavailable.
                     * No active route or runtime ID allocated.
                     */

                    continue;
                }
            }
            else
            {
                /*
                 * Preserve existing automatic category
                 * selection for unassigned routes.
                 */

                custom_vessel =
                    vessels_select_model(
                        newroute->ship_kind
                    );
            }

            /* Automatic scheduled fleets reuse the existing route model. */
            if (route_settings && route_settings->schedule_mode && !explicitly_assigned) {
                active_route_t *existing = active_route_get_byroute(active_routes, newroute);
                if (existing) custom_vessel = existing->vessel;
            }
            int slot=st_route_slot(newroute);
            if(slot<0) continue;
            a = active_route_add(&active_routes);

            if (!a)
            {
                XPLMDebugString("SeaTraffic: Unable to allocate active route\n");
                break;
            }

            active_n++;

            a->schedule_slot=slot;
            a->schedule_hidden=route_settings && route_settings->schedule_mode;
            a->runtime_id = st_allocate_runtime_id();

            /*
             * Use the individual vessel category when
             * available. The stored route category remains
             * unchanged.
             */

            a->ship = &ships[newroute->ship_kind];

            if (custom_vessel &&
                custom_vessel->category >= 0 &&
                custom_vessel->category < ship_kind_count)
            {
                a->ship = &ships[custom_vessel->category];
            }

            /*
             * Catalogue records remain owned by the
             * vessel module.
             */

            a->vessel = (st_vessel_t *)custom_vessel;

            {
                char identity_msg[1024];

                snprintf(
                    identity_msg,
                    sizeof(identity_msg),
                    "SeaTraffic: Runtime ST-%03u | "
                    "Catalogue %s | Vessel %s | Route %s"
                    " | Route ID %s | Selection %s\n",
                    a->runtime_id,
                    a->vessel ? a->vessel->ship_id : "LEGACY",
                    a->vessel ? a->vessel->name : "Legacy vessel",
                    newroute->name ? newroute->name : "Unnamed",
                    newroute->route_id[0]
                        ? newroute->route_id
                        : "LEGACY",
                    explicitly_assigned
                        ? "ASSIGNED"
                        : "AUTOMATIC"
                );

                XPLMDebugString(identity_msg);
            }


            a->route = newroute;

            /* Stage 56B: configuration module owns this record. */
            a->settings = route_settings;

            /*
             * Stage 56B.4:
             * Report explicit cruising speed overrides
             * for both catalogue and legacy vessels.
             */

            if (a->settings && a->settings->has_speed)
            {
                char message[512];

                double default_speed_mps =
                    a->vessel
                    ? a->vessel->speed_mps
                    : (double)a->ship->speed;

                double effective_speed_mps =
                    st_vessel_speed_mps(a);

                snprintf(
                    message,
                    sizeof(message),
                    "SeaTraffic: Route speed override | "
                    "Route ID %s | Runtime ST-%03u | "
                    "Catalogue %s | "
                    "Default %.2f knots | "
                    "Effective %.2f knots\n",
                    newroute->route_id,
                    a->runtime_id,
                    a->vessel
                        ? a->vessel->ship_id
                        : "LEGACY",
                    default_speed_mps *
                        (3600.0 / 1852.0),
                    effective_speed_mps *
                        (3600.0 / 1852.0)
                );

                XPLMDebugString(message);
            }

            /*
             * Stage 56B.5:
             * Report explicit route wake overrides.
             */

            if (a->settings &&
                (a->settings->wake_enabled != -1 ||
                 a->settings->wake_size != ST_ROUTE_WAKE_INHERIT))
            {
                char message[512];

                static const char *const wake_names[] = {
                    "small",
                    "medium",
                    "large"
                };

                snprintf(
                    message,
                    sizeof(message),
                    "SeaTraffic: Route wake override | "
                    "Route ID %s | Runtime ST-%03u | "
                    "Catalogue %s | "
                    "Wake %s | Category %s\n",
                    newroute->route_id,
                    a->runtime_id,
                    a->vessel
                        ? a->vessel->ship_id
                        : "LEGACY",
                    st_vessel_wake_enabled(a)
                        ? "enabled"
                        : "disabled",
                    wake_names[st_wake_kind(a)]
                );

                XPLMDebugString(message);
            }

            a->altmsl = 0;
            a->ref_probe=st_tracking_km ? NULL : XPLMCreateProbe(xplm_ProbeY);
            if (!st_tracking_km && !a->ref_probe)
            {
                XPLMDebugString("SeaTraffic: Unable to create terrain probe\n");
                active_route_pop(&active_routes, 0);
                active_n--;
                continue;
            }
            a->drawinfo.structSize=sizeof(XPLMDrawInfo_t);
            a->drawinfo.pitch=a->drawinfo.roll=0;

#define ST_START_RANGE(tile, loc) (inrange(tile, loc) && (!prefer_local || st_local_tile(tile, loc)))
            /* Find a starting node */
            if (ST_START_RANGE(current_tile, newroute->path[0]) && !tooclose(active_routes->next, newroute->path[0], SHIP_SPACING * st_vessel_semilen_m(a)))
            {
                /* Start of path */
                a->direction=1;
                a->last_node=0;
                a->last_time=now-(st_vessel_semilen_m(a)/st_vessel_speed_mps(a));	/* Move ship away from the dock */
            }
            else if (ST_START_RANGE(current_tile, newroute->path[newroute->pathlen-1]) && !tooclose(active_routes->next, newroute->path[newroute->pathlen-1], SHIP_SPACING * st_vessel_semilen_m(a)))
            {
                /* End of path */
                a->direction=-1;
                a->last_node=newroute->pathlen-1;
                a->last_time=now-(st_vessel_semilen_m(a)/st_vessel_speed_mps(a));	/* Move ship away from the dock */
            }
            else
            {
                a->direction=0;
                for (i=1; i<newroute->pathlen-1; i++)
                    if (ST_START_RANGE(current_tile, newroute->path[i]) && !tooclose(active_routes->next, newroute->path[i], SHIP_SPACING * st_vessel_semilen_m(a)))
                    {
                        /* First node in range */
                        a->direction=1;
                        a->last_node=i;
                        a->last_time=now;
                        break;
                    }
                if (!a->direction)
                {
                    /* Found nothing suitable! Look again, and just shove the ship along its path */
                    a->last_time = now - (SHIP_SPACING * st_vessel_semilen_m(a) / st_vessel_speed_mps(a));
                    if (ST_START_RANGE(current_tile, newroute->path[0]))
                    {
                        /* Start of path */
                        a->direction=1;
                        a->last_node=0;
                    }
                    else if (ST_START_RANGE(current_tile, newroute->path[newroute->pathlen-1]))
                    {
                        /* End of path */
                        a->direction=-1;
                        a->last_node=newroute->pathlen-1;
                    }
                    else
                    {
                        for (i=1; i<newroute->pathlen-1; i++)
                            if (ST_START_RANGE(current_tile, newroute->path[i]))
                            {
                                /* First node in range */
                                a->direction=1;
                                a->last_node=i;
                                break;
                            }
                    }
                }
            }

#undef ST_START_RANGE
            /* Validate route position before accessing the next waypoint */
            if (a->direction != 1 && a->direction != -1)
            {
                XPLMDebugString("SeaTraffic: Invalid ship direction; skipping route\n");
                active_route_pop(&active_routes, 0);
                active_n--;
                continue;
            }

            if (a->last_node < 0 ||
                a->last_node >= newroute->pathlen ||
                a->last_node + a->direction < 0 ||
                a->last_node + a->direction >= newroute->pathlen)
            {
                XPLMDebugString("SeaTraffic: Invalid starting waypoint; skipping route\n");
                active_route_pop(&active_routes, 0);
                active_n--;
                continue;
            }


            /* Stage 54B.2: prefer matching custom vessels. */



            if (custom_vessel)
            {
                a->object_ref = &((st_vessel_t *)a->vessel)->object_ref;
                a->object_name = custom_vessel->model;

                char message[1024];

                snprintf(
                    message,
                    sizeof(message),
                    "SeaTraffic: Custom vessel %s (%s) assigned to route %s\n",
                    custom_vessel->ship_id,
                    custom_vessel->name,
                    newroute->name ? newroute->name : "Unnamed"
                );

                XPLMDebugString(message);

                snprintf(
                    message,
                    sizeof(message),
                    "SeaTraffic: Vessel %s: length=%.2f m, "
                    "beam=%.2f m, speed=%.3f m/s (%.2f knots)\n",
                    custom_vessel->ship_id,
                    custom_vessel->length_m,
                    custom_vessel->beam_m,
                    st_vessel_speed_mps(a),
                    st_vessel_speed_mps(a) *
                        (3600.0 / 1852.0)
                );

                XPLMDebugString(message);
            }
            else
            {
                /* Choose ship model based on starting node's tile */
                ship_models_t *tile_models = models_for_tile(
                    (int)floorf(newroute->path[a->last_node].lat),
                    (int)floorf(newroute->path[a->last_node].lon)
                );

                if (!tile_models)
                {
                    XPLMDebugString("SeaTraffic: No models available for tile\n");
                    active_route_pop(&active_routes, 0);
                    active_n--;
                    continue;
                }

                models = tile_models + newroute->ship_kind;
                if (!models || models->obj_n <= 0 || !models->refs || !models->names)
                {
                    XPLMDebugString("SeaTraffic: No models for ship kind; skipping route\n");
                    active_route_pop(&active_routes, 0);
                    active_n--;
                    continue;
                }
                obj_n = rand() % models->obj_n;
                a->object_ref = &models->refs[obj_n];	/* May be NULL until async load completes */
                a->object_name = models->names[obj_n];
            }

            /*
             * Stage 57A.4a:
             * Prepare journey geometry without changing
             * the existing movement engine yet.
             */
            if (!st_journey_geometry_init(a) ||
                (route_settings && route_settings->schedule_mode && !a->journey_profile.valid))
            {
                XPLMDebugString(
                    "SeaTraffic: Unable to initialise "
                    "journey geometry; skipping route\\n"
                );

                active_route_pop(&active_routes, 0);
                active_n--;
                continue;
            }

            st_journey_clock_init(a, now);

            a->new_node=1;		/* Tell drawships() to calculate state */
            a->next_time = a->last_time + distanceto(newroute->path[a->last_node], newroute->path[a->last_node+a->direction]) / st_vessel_speed_mps(a);

            if (route_settings && route_settings->schedule_mode && st_route_slot(newroute)>=0) {
                if(prefer_local) { if(route_list_add(&local_candidates,newroute)) local_n++; }
                else { if(route_list_add(&candidates,newroute)) candidate_n++; }
            }
            if (prefer_local) local_active++;
            if (!a->schedule_hidden && !st_tracking_km && a->object_ref && *a->object_ref)
                a->instance_ref_ship = XPLMCreateInstance(*a->object_ref, drefs);

            // nst0022 2.2 begin
            /* Stage 6B.3 uses dynamic wake instances; legacy wake disabled. */
            // nst0022 2.2 end
        }
        //active_route_sort(&active_routes, active_n); // Sort active routes by object name for more efficient drawing // nst0022 2.3
    }
    route_list_free(&candidates);
    route_list_free(&local_candidates);
}



/*
 * Stage 57A:
 * Initialise the journey clock from the vessel's
 * selected activation waypoint.
 *
 * Interior activation must not restart acceleration
 * from zero at an arbitrary intermediate waypoint.
 */
static void st_journey_clock_init(
    active_route_t *a,
    double now
)
{
    double position;
    double travelled;

    if (!a->journey_profile.valid)
        return;

    position =
        a->journey_distances_m[a->last_node];

    if (a->journey_multi_terminal)
    {
        double elapsed =
            st_journey_leg_time_at_position(
                &a->journey_leg,
                position
            );

        a->journey_start_time = now - elapsed;

        a->journey_speed_mps =
            st_journey_leg_speed(
                &a->journey_leg,
                elapsed
            );

        return;
    }

    if (a->direction < 0)
        position = a->journey_length_m - position;

    travelled = position - a->journey_clearance_m;

    travelled = fmax(
        0.0,
        fmin(
            travelled,
            a->journey_profile.distance_m
        )
    );

    a->journey_start_time =
        now - st_motion_time_at_distance(
            &a->journey_profile,
            travelled
        );

    a->journey_speed_mps =
        st_motion_speed_at_time(
            &a->journey_profile,
            now - a->journey_start_time
        );
}


/*
 * Locate a geographical position using cumulative
 * distances stored in the original route order.
 *
 * Duplicate waypoints are skipped by the binary
 * search and the positive-length segment check.
 */
static int st_journey_position(
    active_route_t *a,
    double travelled,
    int *segment_start,
    int *segment_end
)
{
    const route_t *route = a->route;
    const double *distances =
        a->journey_distances_m;

    double position;
    double segment_length;
    double offset;

    int lo = 0;
    int hi = route->pathlen - 1;

    position =
        a->journey_clearance_m + travelled;

    if (a->direction < 0)
        position = a->journey_length_m - position;

    position = fmax(
        0.0,
        fmin(position, a->journey_length_m)
    );

    while (hi - lo > 1)
    {
        int mid = lo + (hi - lo) / 2;

        if (distances[mid] <= position)
            lo = mid;
        else
            hi = mid;
    }

    /*
     * Handle repeated waypoints at the end of
     * a route without dividing by zero.
     */

    while (lo > 0 &&
           distances[hi] <= distances[lo])
    {
        lo--;
    }

    segment_length =
        distances[hi] - distances[lo];

    if (segment_length <= 0.0)
        return 0;

    if (a->direction > 0)
    {
        *segment_start = lo;
        *segment_end = hi;

        offset = position - distances[lo];
    }
    else
    {
        *segment_start = hi;
        *segment_end = lo;

        offset = distances[hi] - position;
    }

    offset = fmax(
        0.0,
        fmin(offset, segment_length)
    );

    a->last_hdg = headingto(
        route->path[*segment_start],
        route->path[*segment_end]
    );

    displaced(
        route->path[*segment_start],
        a->last_hdg,
        offset,
        &a->loc
    );

    /*
     * Use the current geographical bearing towards
     * the destination waypoint for rendering.
     *
     * Keep the original segment bearing for the
     * geographical displacement calculation.
     */

    float heading = a->last_hdg;

    if (segment_length - offset > 1.0)
    {
        loc_t current = {
            (float)a->loc.lat,
            (float)a->loc.lon
        };

        float current_heading = headingto(
            current,
            route->path[*segment_end]
        );

        if (isfinite(current_heading))
            heading = current_heading;
    }

    a->drawinfo.heading =
        heading * (float)(180 * M_1_PI);

    st_round_segment(a, *segment_start, *segment_end, offset, segment_length);

    return 1;
}


/*
 * Update a vessel using a complete journey profile.
 *
 * The existing outward-pointing endpoint convention
 * is retained for terminal waiting.
 */

/*
 * Update the current terminal-to-terminal leg.
 *
 * Supports timed terminal waiting,
 * shuttle reversal and circular continuation.
 */
static int st_journey_terminal_update(
    active_route_t *a,
    double now
)
{
    if (!a->journey_leg.valid)
        return 0;

    if (a->journey_waiting)
    {
        a->journey_speed_mps = 0.0;
        a->new_node = 0;

        if (now < a->next_time)
            return 1;

        const route_t *route = a->route;

        int departure_node =
            a->journey_terminal_node;

        if (departure_node < 0 ||
            departure_node >= route->pathlen)
        {
            return 0;
        }

        /*
         * Circular routes continue forwards.
         *
         * The repeated closing waypoint and
         * first waypoint are geographically
         * identical.
         */
        if (a->journey_circular)
        {
            a->direction = 1;

            if (departure_node ==
                    route->pathlen - 1)
            {
                departure_node = 0;
            }
        }
        else
        {
            /*
             * Shuttle routes reverse only at
             * the two route endpoints.
             */
            if (departure_node == 0)
                a->direction = 1;

            if (departure_node ==
                    route->pathlen - 1)
            {
                a->direction = -1;
            }
        }

        double position =
            a->journey_distances_m[
                departure_node
            ];

        if (!st_journey_terminal_leg_init(
                a,
                position))
        {
            return 0;
        }

        a->journey_profile =
            a->journey_leg.profile;

        a->last_node = departure_node;

        a->journey_start_time = now;
        a->last_time = now;

        a->next_time =
            now +
            a->journey_leg.profile.total_time_sec;

        a->journey_waiting = 0;
        a->journey_speed_mps = 0.0;
        a->new_node = 1;

        char message[512];

        snprintf(
            message,
            sizeof(message),
            "SeaTraffic: Terminal departure | "
            "Runtime ST-%03u | Route ID %s | "
            "From waypoint %d | To waypoint %d | "
            "Mode %s | Leg %.1f m | "
            "Duration %.1f sec\n",
            a->runtime_id,
            route->route_id,
            departure_node + 1,
            a->journey_terminal_node + 1,
            a->journey_circular
                ? "CIRCULAR"
                : "SHUTTLE",
            a->journey_leg.length_m,
            a->journey_leg.profile.total_time_sec
        );

        XPLMDebugString(message);

        /*
         * Continue into normal leg positioning
         * at elapsed time zero.
         */
    }

    const route_t *route = a->route;
    const st_journey_leg_t *leg = &a->journey_leg;

    double elapsed =
        fmax(0.0, now - a->journey_start_time);

    int arrived =
        elapsed >= leg->profile.total_time_sec;

    double position =
        st_journey_leg_position(
            leg,
            elapsed
        );

    a->journey_speed_mps =
        st_journey_leg_speed(
            leg,
            elapsed
        );

    size_t segment_start;
    size_t segment_end;

    double offset;

    /*
     * At arrival, locate the incoming segment
     * instead of the next outgoing segment.
     */
    int locate_direction =
        arrived ? -leg->direction : leg->direction;

    /* A wrapped arrival at canonical waypoint zero uses the incoming
     * closing segment, not the first outgoing segment. */
    if (arrived && leg->wrap_length_m > 0.0 && position == 0.0)
        position = leg->wrap_length_m;

    if (!st_journey_leg_locate(
            a->journey_distances_m,
            route->pathlen,
            position,
            locate_direction,
            &segment_start,
            &segment_end,
            &offset))
    {
        return 0;
    }

    double segment_length = fabs(
        a->journey_distances_m[segment_end] -
        a->journey_distances_m[segment_start]
    );

    if (arrived)
    {
        size_t temporary = segment_start;

        segment_start = segment_end;
        segment_end = temporary;

        offset = segment_length - offset;
    }

    a->last_hdg = headingto(
        route->path[segment_start],
        route->path[segment_end]
    );

    displaced(
        route->path[segment_start],
        a->last_hdg,
        offset,
        &a->loc
    );

    float heading = a->last_hdg;

    if (segment_length - offset > 1.0)
    {
        loc_t current = {
            (float)a->loc.lat,
            (float)a->loc.lon
        };

        float current_heading = headingto(
            current,
            route->path[segment_end]
        );

        if (isfinite(current_heading))
            heading = current_heading;
    }

    a->drawinfo.heading =
        heading * (float)(180 * M_1_PI);

    if (!arrived)
        st_round_segment(a, (int)segment_start, (int)segment_end, offset, segment_length);

    if (arrived)
    {
        int node = a->journey_terminal_node;

        /*
         * Use the exact terminal coordinates.
         * Avoid accumulated displacement error.
         */
        a->loc.lat = route->path[node].lat;
        a->loc.lon = route->path[node].lon;

        a->last_node = node;
        a->last_time = now;

        a->journey_speed_mps = 0.0;
        a->journey_waiting = 1;
        a->new_node = 1;

        const st_route_terminal_t *terminal =
            route_terminals_find(
                route->route_id,
                (unsigned int)node
            );

        unsigned int wait_sec =
            terminal && terminal->has_wait
                ? terminal->wait_sec
                : LINGER_TIME;

        a->next_time = now + wait_sec;

        char message[512];

        snprintf(
            message,
            sizeof(message),
            "SeaTraffic: Terminal arrival | "
            "Runtime ST-%03u | Route ID %s | "
            "Waypoint %d | Terminal %s | "
            "Speed 0.00 knots | Wait %u sec\n",
            a->runtime_id,
            route->route_id,
            node + 1,
            terminal
                ? terminal->terminal_name
                : "Route endpoint",
            wait_sec
        );

        XPLMDebugString(message);

        return 1;
    }

    if (a->last_node != (int)segment_start)
        a->new_node = 1;

    a->last_node = (int)segment_start;

    a->last_time =
        a->journey_start_time +
        st_journey_leg_time_at_position(
            leg,
            a->journey_distances_m[segment_start]
        );

    a->next_time =
        a->journey_start_time +
        st_journey_leg_time_at_position(
            leg,
            a->journey_distances_m[segment_end]
        );

    return 1;
}

static int st_journey_update(
    active_route_t *a,
    double now
)
{
    if (a->journey_multi_terminal)
        return st_journey_terminal_update(a, now);

    const route_t *route = a->route;
    const st_motion_profile_t *p =
        &a->journey_profile;

    double elapsed;
    double travelled;

    int segment_start;
    int segment_end;
    int previous_node = a->last_node;

    int lingering =
        (a->last_node == 0 &&
         a->direction == -1) ||
        (a->last_node == route->pathlen - 1 &&
         a->direction == 1);

    if (lingering)
    {
        a->journey_speed_mps = 0.0;

        if (now < a->next_time)
        {
            a->new_node = 0;
            return 1;
        }

        /* Reverse after the existing terminal wait. */

        a->direction = -a->direction;
        a->journey_waiting = 0;
        a->journey_start_time = now;
        a->new_node = 1;
    }

    elapsed = fmax(
        0.0,
        now - a->journey_start_time
    );

    travelled =
        st_motion_distance_at_time(p, elapsed);

    a->journey_speed_mps =
        st_motion_speed_at_time(p, elapsed);

    if (!st_journey_position(
            a,
            travelled,
            &segment_start,
            &segment_end))
    {
        return 0;
    }

    if (elapsed >= p->total_time_sec)
    {
        /*
         * The exact arrival position has already
         * been calculated above.
         */

        a->last_node =
            a->direction > 0
                ? route->pathlen - 1
                : 0;

        a->last_time = now;
        a->next_time = now + LINGER_TIME;
        a->journey_speed_mps = 0.0;
        a->new_node = 1;

        return 1;
    }

    a->last_node = segment_start;

    if (previous_node != a->last_node)
        a->new_node = 1;

    /*
     * Maintain the existing timing fields for
     * compatibility with the remaining engine.
     */

    double next_distance =
        a->journey_distances_m[segment_end];

    if (a->direction < 0)
        next_distance =
            a->journey_length_m - next_distance;

    next_distance -= a->journey_clearance_m;

    next_distance = fmax(
        0.0,
        fmin(next_distance, p->distance_m)
    );

    a->next_time =
        a->journey_start_time +
        st_motion_time_at_distance(
            p,
            next_distance
        );

    double previous_distance =
        a->journey_distances_m[segment_start];

    if (a->direction < 0)
        previous_distance =
            a->journey_length_m -
            previous_distance;

    previous_distance -= a->journey_clearance_m;

    previous_distance = fmax(
        0.0,
        fmin(previous_distance, p->distance_m)
    );

    a->last_time =
        a->journey_start_time +
        st_motion_time_at_distance(
            p,
            previous_distance
        );

    return 1;
}


/* Macro B: visual yaw smoothing for all motion-profile journeys.
 * Navigation bearings and journey timing remain independent of visual yaw. */
static void st_heading_smooth(active_route_t *a, double now)
{
    float target = a->drawinfo.heading;
    if (!isfinite(target)) {
        if (a->heading_initialised)
            a->drawinfo.heading = a->heading_displayed;
        return;
    }
    target = fmodf(target, 360.0f);
    if (target < 0.0f) target += 360.0f;
    if (!a->heading_initialised) {
        a->heading_initialised = 1;
        a->heading_displayed = target;
    } else {
        double dt = fmax(0.0, fmin(now - a->heading_update_time, 0.25));
        float delta = fmodf(target - a->heading_displayed + 540.0f, 360.0f) - 180.0f;
        float limit = (float)(3.0 * dt);
        a->heading_displayed = fmodf(a->heading_displayed +
            fmaxf(-limit, fminf(limit, delta)) + 360.0f, 360.0f);
    }
    a->heading_update_time = now;
    a->drawinfo.heading = a->heading_displayed;
}

/* Stage 57A.7d.1: fixed berth-frame offsets, blended in time.
 * Reconstruct the exact unshifted terminal position during waiting. */
static void st_berth_vector(const st_route_terminal_t *b, double weight,
                            double *north, double *east)
{
    if (!b || !b->has_berth_heading || weight <= 0.0 ||
        (b->berth_forward_m == 0.0 && b->berth_starboard_m == 0.0)) return;
    double h = b->berth_heading_deg * M_PI / 180.0;
    *north += weight * (b->berth_forward_m * cos(h) - b->berth_starboard_m * sin(h));
    *east += weight * (b->berth_forward_m * sin(h) + b->berth_starboard_m * cos(h));
}

static double st_berth_weight(double remaining, double window)
{
    if (window <= 0.0) return 0.0;
    double t = fmax(0.0, fmin(1.0, 1.0 - remaining / window));
    return t * t * (3.0 - 2.0 * t);
}

static void st_berth_position(active_route_t *a, double now,
                              const st_route_terminal_t *arrival)
{
    const route_t *r = a->route;
    int node = a->journey_terminal_node;
    if (node < 0 || node >= r->pathlen) return;
    double north = 0.0, east = 0.0;
    if (a->journey_waiting) {
        a->loc.lat = r->path[node].lat;
        a->loc.lon = r->path[node].lon;
        st_berth_vector(arrival, 1.0, &north, &east);
    } else {
        double duration = a->journey_leg.profile.total_time_sec;
        double elapsed = fmax(0.0, now - a->journey_start_time);
        if (arrival)
            st_berth_vector(arrival, st_berth_weight(duration - elapsed,
                fmin(arrival->align_sec, duration * 0.5)), &north, &east);
        /* Find the departure terminal from the leg's immutable start distance. */
        size_t count = elapsed < duration * 0.5 ?
            route_terminals_count_for_route(r->route_id) : 0;
        for (size_t i = 0; i < count; ++i) {
            const st_route_terminal_t *b = route_terminals_get_for_route(r->route_id, i);
            if (b && b->waypoint_index < r->pathlen &&
                fabs(a->journey_distances_m[b->waypoint_index] - a->journey_leg.start_m) < 0.01) {
                st_berth_vector(b, st_berth_weight(elapsed,
                    fmin(b->align_sec, duration * 0.5)), &north, &east);
                break;
            }
        }
    }
    if (north == 0.0 && east == 0.0) return;
    double distance = hypot(north, east);
    /* Spherical displacement from double-precision coordinates. */
    double lat = a->loc.lat * M_PI / 180.0;
    double lon = a->loc.lon * M_PI / 180.0;
    double h = atan2(east, north), d = distance / (double)RADIUS;
    double lat2 = asin(fmax(-1.0, fmin(1.0, sin(lat)*cos(d) + cos(lat)*sin(d)*cos(h))));
    double lon2 = lon + atan2(sin(h)*sin(d)*cos(lat), cos(d)-sin(lat)*sin(lat2));
    a->loc.lat = lat2 * 180.0 / M_PI;
    a->loc.lon = (fmod(lon2 + 3.0*M_PI, 2.0*M_PI) - M_PI) * 180.0 / M_PI;
}

/* Scheduled journeys reuse the existing motion and terminal geometry. */
static int st_schedule_origin(active_route_t *a)
{
    int origin=0;
    if (a->journey_circular) {
        size_t n=route_terminals_count_for_route(a->route->route_id);
        int first=a->route->pathlen;
        for(size_t i=0;i<n;i++) {
            const st_route_terminal_t *t=route_terminals_get_for_route(a->route->route_id,i);
            if(t && t->waypoint_index < (unsigned)first) first=t->waypoint_index;
        }
        if(first<a->route->pathlen-1) origin=first;
    }
    return origin;
}

/* Walk a complete cycle on a scratch copy, or locate its requested phase.
 * No allocation, rendering, or mutation of the live vessel during measurement. */
static double st_schedule_walk(active_route_t *a, double phase, double now, int apply)
{
    active_route_t q=*a;
    int origin=st_schedule_origin(a), node=origin, dir=1;
    double total=0;
    for(int i=0;i<2*a->route->pathlen+2;i++) {
        q.direction=dir;
        int dest;
        double duration;
        if(q.journey_multi_terminal) {
            if(!st_journey_terminal_leg_init(&q,q.journey_distances_m[node])) return 0;
            dest=q.journey_terminal_node;
            duration=q.journey_leg.profile.total_time_sec;
        } else {
            dest=dir>0?q.route->pathlen-1:0;
            duration=q.journey_profile.total_time_sec;
        }
        if(!isfinite(duration)||duration<=0||dest==node) return 0;
        const st_route_terminal_t *t=route_terminals_find(q.route->route_id,(unsigned)dest);
        double wait=q.journey_multi_terminal && t && t->has_wait?t->wait_sec:LINGER_TIME;
        if(apply && phase<total+duration+wait) {
            double elapsed=phase-total;
            a->direction=dir; a->last_node=node; a->journey_waiting=0;
            a->journey_start_time=now-fmin(elapsed,fmax(0.0,duration-0.000001));
            if(q.journey_multi_terminal) {
                a->journey_leg=q.journey_leg; a->journey_profile=q.journey_leg.profile;
                a->journey_terminal_node=dest;
            }
            if(!st_journey_update(a,now)) return 0;
            if(elapsed>=duration) {
                a->next_time=now+wait-(elapsed-duration);
                a->journey_speed_mps=0;
                a->last_node=dest;
                a->journey_waiting=1;
                if(q.journey_multi_terminal) {
                    a->loc.lat=q.route->path[dest].lat;
                    a->loc.lon=q.route->path[dest].lon;
                }
            }
            return 1;
        }
        total+=duration+wait;
        node=dest;
        if(q.journey_circular) {
            if(node==q.route->pathlen-1) node=0;
        } else if(node==q.route->pathlen-1) dir=-1;
        else if(node==0) dir=1;
        if(node==origin && dir==1) return apply?0:total;
    }
    return 0;
}

/* Locate current continuous journey phase without changing its state. */
static int st_continuous_phase(active_route_t *a, double now, double *phase, double *cycle)
{
    active_route_t q=*a;
    int origin=st_schedule_origin(a), node=origin, dir=1, found=0;
    double total=0;
    for(int i=0;i<2*a->route->pathlen+2;i++) {
        q.direction=dir;
        int dest;
        double duration;
        if(q.journey_multi_terminal) {
            if(!st_journey_terminal_leg_init(&q,q.journey_distances_m[node])) return 0;
            dest=q.journey_terminal_node;
            duration=q.journey_leg.profile.total_time_sec;
        } else {
            dest=dir>0?q.route->pathlen-1:0;
            duration=q.journey_profile.total_time_sec;
        }
        if(!isfinite(duration)||duration<=0||dest==node) return 0;
        const st_route_terminal_t *t=route_terminals_find(q.route->route_id,(unsigned)dest);
        double wait=q.journey_multi_terminal && t && t->has_wait?t->wait_sec:LINGER_TIME;
        int waiting=q.journey_multi_terminal?a->journey_waiting:a->last_node==dest;
        if(dir==a->direction && (!q.journey_multi_terminal ||
           (dest==a->journey_terminal_node && fabs(q.journey_leg.start_m-a->journey_leg.start_m)<0.01))) {
            double elapsed=waiting?duration+wait-fmax(0.0,a->next_time-now):now-a->journey_start_time;
            *phase=total+fmax(0.0,fmin(duration+wait,elapsed));
            found=1;
        }
        total+=duration+wait;
        node=dest;
        if(q.journey_circular) { if(node==q.route->pathlen-1) node=0; }
        else if(node==q.route->pathlen-1) dir=-1;
        else if(node==0) dir=1;
        if(node==origin && dir==1) { *cycle=total; return found; }
    }
    return 0;
}

#include "traffic_berth_origin.h"
#include "traffic_speed_clock.h"

/* Keep the original movement engine for ordinary frames. On a clock jump,
 * reconstruct the current phase plus the signed clock adjustment. */
static int st_continuous_update(active_route_t *a,double now)
{
    if(ref_schedule_time && ref_schedule_day) {
        int day=XPLMGetDatai(ref_schedule_day);
        double sec=XPLMGetDataf(ref_schedule_time);
        if(day>=0 && day<=365 && isfinite(sec) && sec>=0 && sec<86400) {
            double utc=day*86400.0+sec;
            double dt=now-a->schedule_last_now;
            double delta=utc-a->schedule_last_utc;
            /* Treat adjacent year rollover as a short forward/backward jump. */
            if(delta>364*86400.0) delta-=365*86400.0;
            else if(delta< -364*86400.0) delta+=365*86400.0;
            int jump=a->schedule_clock_valid && dt>=0 && fabs(delta-dt)>5.0;
            a->schedule_clock_valid=1;
            a->schedule_last_utc=utc; a->schedule_last_now=now;
            if(jump) {
                st_k4_delay_step(a,now,utc,1);
                double phase,cycle;
                if(st_continuous_phase(a,now,&phase,&cycle) && cycle>0) {
                    phase=fmod(phase+delta-dt,cycle);
                    if(phase<0) phase+=cycle;
                    for(int i=0;i<ST_TRAIL_ROUTES;i++)
                        if(st_trails[i].owner==a) st_trail_clear(&st_trails[i]);
                    a->heading_initialised=0;
                    if(st_schedule_walk(a,phase,now,1)>0) return 1;
                }
            }
        } else a->schedule_clock_valid=0;
    }
    st_k5_departure_delay(a,now,0);
    a->journey_start_time+=st_k4_delay_step(a,now,0,0);
    int ok=st_journey_update(a,now);
    if(ok)st_k4_publish_speed(a);
    return ok;
}

static int st_schedule_update(active_route_t *a,double now)
{
    if(!ref_schedule_time || !ref_schedule_day) {
        st_k4_delay_step(a,now,0,1); a->schedule_hidden=1; a->journey_speed_mps=0; return 1;
    }
    int day=XPLMGetDatai(ref_schedule_day);
    double sec=XPLMGetDataf(ref_schedule_time);
    if(day<0||day>365||!isfinite(sec)||sec<0||sec>=86400) {
        st_k4_delay_step(a,now,0,1); a->schedule_hidden=1; a->journey_speed_mps=0; return 1;
    }
    double utc=day*86400.0+sec;
    if(a->schedule_cycle<=0) a->schedule_cycle=st_schedule_walk(a,0,now,0);
    double cycle=a->schedule_cycle, departure, elapsed;
    if(!st_schedule_slot(a->settings,cycle,utc,a->schedule_slot,&departure,&elapsed)) return 0;
    int allowed=st_schedule_departure_allowed(a->settings,departure);
    int jump=a->schedule_clock_valid &&
        fabs((utc-a->schedule_last_utc)-(now-a->schedule_last_now))>5.0;
    double previous_departure=a->k4_trip.valid?a->k4_trip.departure_utc:NAN;
    double extra=st_k4_delay_step(a,now,utc,jump);
    if(!jump)extra+=st_k5_departure_delay(a,now,1);
    st_k4_trip_result_t trip;
    if(!st_k4_trip_step(&a->k4_trip,utc,departure,elapsed,allowed,cycle,extra,jump,&trip))return 0;
    int hidden=!trip.visible;
    elapsed=trip.phase_sec;
    /* Admission acts only on a new origin departure, not a visible
     * vessel already under way after a simulator clock reconstruction. */
    if (!hidden && (a->k5_spawn_pending || a->schedule_hidden ||
        !isfinite(previous_departure) || fabs(previous_departure-trip.departure_utc)>0.01 || jump)) {
        hidden=st_k5_origin_gate(a,now,utc,&elapsed);
    } else if(hidden) a->k5_spawn_pending=0;
    /* A discontinuous clock must not leave a wake at the old position. */
    if (a->schedule_clock_valid &&
        (fabs((utc-a->schedule_last_utc)-(now-a->schedule_last_now))>5.0 ||
         hidden!=a->schedule_hidden)) {
        for(int i=0;i<ST_TRAIL_ROUTES;i++)
            if(st_trails[i].owner==a) st_trail_clear(&st_trails[i]);
        a->heading_initialised=0;
    }
    a->schedule_clock_valid=1;
    a->schedule_last_utc=utc; a->schedule_last_now=now;
    a->schedule_hidden=hidden;
    if(hidden) {
        int origin=st_schedule_origin(a);
        a->last_node=origin; a->direction=1; a->journey_speed_mps=0;
        a->loc.lat=a->route->path[origin].lat; a->loc.lon=a->route->path[origin].lon;
        a->journey_waiting=1; a->journey_terminal_node=origin;
        a->next_time=now+1; a->journey_start_time=now;
        return 1;
    }
    int ok=st_schedule_walk(a,elapsed,now,1)>0;
    if(ok)st_k4_publish_speed(a);
    return ok;
}

static int drawupdate(void)
{
    static float next_hdg_update=0.0f;

    tile_t new_tile;
    float now;
    int do_hdg_update, active_i;
    XPLMProbeInfo_t probeinfo;
    active_route_t *a;

    /* If we've shifted tile (which can happen without an airport or scenery re-load) then recalculate active routes */
    new_tile.south=(int) floor(XPLMGetDatad(ref_plane_lat));
    new_tile.west=(int) floor(XPLMGetDatad(ref_plane_lon));
    st_tracking_origin.lat = (float)XPLMGetDatad(ref_plane_lat);
    st_tracking_origin.lon = (float)XPLMGetDatad(ref_plane_lon);
    now = XPLMGetDataf(ref_monotonic);
    if (st_tracking_km && now >= st_next_coverage_refresh) {
        st_next_coverage_refresh = now + 30.f;
        need_recalc = 1;
    }
    if (need_recalc || (new_tile.south!=current_tile.south) || (new_tile.west!=current_tile.west))
    {
        current_tile.south=new_tile.south;
        current_tile.west=new_tile.west;
        recalc();
    }

    if (active_n==0) { return 1; }	/* Nothing to do */

    probeinfo.structSize = sizeof(XPLMProbeInfo_t);

    /* Headings change slowly. Reduce time in this function by updating them only periodically */
    now = XPLMGetDataf(ref_monotonic);
    do_hdg_update = (now>=next_hdg_update);
    if (do_hdg_update)
    {
        next_hdg_update=now+HDG_HOLD_TIME;
#ifdef DO_ACTIVE_LIST
        drawmax=0;			/* This iteration is a good time to reset max draw timer */
#endif
    }

    /* Draw ships */
    active_i=0;
    a=active_routes;
    while (active_i < active_n && a != NULL)
    {
        double x, y, z;			/* OpenGL coords */
        route_t *route=a->route;

        /* Validate the active route before processing movement */
        if (!route ||
            !route->path ||
            route->pathlen < 2 ||
            !a->ship ||
            st_vessel_speed_mps(a) <= 0 ||
            (a->direction != 1 && a->direction != -1) ||
            a->last_node < 0 ||
            a->last_node >= route->pathlen)
        {
            XPLMDebugString("SeaTraffic: Removing invalid active route\n");

            active_route_pop(&active_routes, active_i);
            active_n--;

            a = active_route_get(active_routes, active_i);
            continue;
        }

        /*
         * Stage 57A:
         * Configured vessels use journey-wide motion.
         * All other vessels retain legacy movement.
         */
        if (a->journey_profile.valid)
        {
            if (a->heading_initialised)
                a->drawinfo.heading = a->heading_target;
            if (!(a->settings && a->settings->schedule_mode ? st_schedule_update(a,now) : st_continuous_update(a, now)))
            {
                XPLMDebugString(
                    "SeaTraffic: Invalid journey position; "
                    "removing route\n"
                );

                active_route_pop(
                    &active_routes,
                    active_i
                );

                active_n--;

                a = active_route_get(
                    active_routes,
                    active_i
                );

                continue;
            }

            {
                /* Optional terminal orientation, without
                 * modifying position, speed, or the terminal timer. */
                const st_route_terminal_t *berth = NULL;
                if (a->journey_multi_terminal && a->journey_terminal_node >= 0)
                    berth = route_terminals_find(route->route_id,
                        (unsigned int)a->journey_terminal_node);
                if (berth && berth->has_berth_heading &&
                    (a->journey_waiting ||
                     a->journey_leg.profile.total_time_sec -
                     fmax(0.0, now - a->journey_start_time) <= berth->align_sec))
                    a->drawinfo.heading = (float)berth->berth_heading_deg;
                a->heading_target = a->drawinfo.heading;
                st_heading_smooth(a, now);
                if (a->journey_multi_terminal)
                    st_berth_position(a, now, berth);
            }

            if (!(a->settings && a->settings->schedule_mode) && !st_tracking_km && !inrange(
                    current_tile,
                    route->path[a->last_node]))
            {
                if (a->instance_ref_ship)
                {
                    XPLMDestroyInstance(
                        a->instance_ref_ship
                    );

                    a->instance_ref_ship = NULL;
                }

                if (a->instance_ref_wake)
                {
                    XPLMDestroyInstance(
                        a->instance_ref_wake
                    );

                    a->instance_ref_wake = NULL;
                }

                need_recalc = 1;

                a = a->next;
                active_i++;

                continue;
            }
        }
        else
        {
            /* A ship is lingering when its direction points beyond an endpoint. */
            int is_lingering =
                (a->last_node == 0 && a->direction == -1) ||
                (a->last_node == route->pathlen - 1 && a->direction == 1);

            if (now >= a->next_time)
            {
                if (is_lingering)
                {
                    /* Linger time has expired: reverse and depart. */
                    a->direction = -a->direction;
                    a->last_time = now - (st_vessel_semilen_m(a) / st_vessel_speed_mps(a));
                    a->new_node = 1;
                    is_lingering = 0;
                }
                else
                {
                    /* Arrive at the next waypoint. */
                    a->last_node += a->direction;

                    if (!st_tracking_km && !inrange(current_tile, route->path[a->last_node]))
                    {
                        /* Route has moved outside the active area. */
                        if (a->instance_ref_ship)
                        {
                            XPLMDestroyInstance(a->instance_ref_ship);
                            a->instance_ref_ship = NULL;
                        }

                        if (a->instance_ref_wake)
                        {
                            XPLMDestroyInstance(a->instance_ref_wake);
                            a->instance_ref_wake = NULL;
                        }

                        need_recalc = 1;
                        a = a->next;
                        active_i++;
                        continue;
                    }

                    if (a->last_node == 0 ||
                        a->last_node == route->pathlen - 1)
                    {
                        /* Arrived at an endpoint: pause before reversing. */
                        a->last_time = now;
                        a->next_time = now + LINGER_TIME;
                        a->new_node = 0;
                        is_lingering = 1;

                        /* Keep the last calculated position and heading. */
                    }
                    else
                    {
                        /* Continue along the next segment. */
                        a->last_time = now;
                        a->new_node = 1;
                    }
                }
            }
            else if (!is_lingering && !a->new_node)
            {
                /* Normal movement between waypoints. */
                int next_node = a->last_node + a->direction;

                if (next_node >= 0 && next_node < route->pathlen)
                {
                    displaced(
                        route->path[a->last_node],
                        a->last_hdg,
                        st_vessel_semilen_m(a) +
                            (now - a->last_time) * st_vessel_speed_mps(a),
                        &(a->loc)
                    );

                    if (do_hdg_update &&
                        a->next_time - now > HDG_HOLD_TIME)
                    {
                        loc_t loc = {
                            (float)a->loc.lat,
                            (float)a->loc.lon
                        };

                        a->drawinfo.heading =
                            headingto(loc, route->path[next_node]) *
                            (float)(180 * M_1_PI);
                    }
                }
            }

            /* Only calculate a new segment when the ship is moving. */
            if (a->new_node)
            {
                int next_node = a->last_node + a->direction;

                if (next_node < 0 || next_node >= route->pathlen)
                {
                    XPLMDebugString(
                        "SeaTraffic: Invalid moving waypoint; removing route\n"
                    );

                    active_route_pop(&active_routes, active_i);
                    active_n--;
                    a = active_route_get(active_routes, active_i);
                    continue;
                }

                a->last_hdg = headingto(
                    route->path[a->last_node],
                    route->path[next_node]
                );

                a->drawinfo.heading =
                    a->last_hdg * (float)(180 * M_1_PI);

                displaced(
                    route->path[a->last_node],
                    a->last_hdg,
                    st_vessel_semilen_m(a) +
                        (now - a->last_time) * st_vessel_speed_mps(a),
                    &(a->loc)
                );

                a->next_time =
                    a->last_time +
                    distanceto(
                        route->path[a->last_node],
                        route->path[next_node]
                    ) / st_vessel_speed_mps(a);

                if (next_node == 0 ||
                    next_node == route->pathlen - 1)
                {
                    /* Stop before reaching the dock. */
                    a->next_time -=
                        st_vessel_semilen_m(a) / st_vessel_speed_mps(a);
                }
            }
        }

        /* Distant tracks retain their journey state but need no terrain probe. */
        if (st_tracking_km) {
            XPLMWorldToLocal(a->loc.lat, a->loc.lon, 0.0, &x, &y, &z);
            if (!indrawrange((float)x-XPLMGetDataf(ref_view_x), (float)z-XPLMGetDataf(ref_view_z))) {
                if (a->ref_probe) { XPLMDestroyProbe(a->ref_probe); a->ref_probe=NULL; }
                a->drawinfo.x=x; a->drawinfo.y=y; a->drawinfo.z=z;
                a->new_node=0; a=a->next; active_i++; continue;
            }
            if (!a->ref_probe) { a->ref_probe=XPLMCreateProbe(xplm_ProbeY); if (a->ref_probe) a->new_node=1; }
        }
        /* Update altitiude at same time as heading */
        if (a->ref_probe && (do_hdg_update || a->new_node)) /* New node implies altitude update needed */
        {
            /* Not all routes are at sea level, so need a way of determining altitude but without probing every cycle.
             * Should probably probe twice - http://forums.x-plane.org/index.php?showtopic=38688&st=20#entry566469 */
            XPLMProbeResult result;

            XPLMWorldToLocal(a->loc.lat, a->loc.lon, 0.0, &x, &y, &z);

            probeinfo.locationY = (float)y;

            result = XPLMProbeTerrainXYZ(
                a->ref_probe,
                x, y, z,
                &probeinfo
            );

            if (result == xplm_ProbeHitTerrain) {
                a->altmsl = (double)probeinfo.locationY - y;
            } else {
                /* Terrain probe failed: retain the previous valid altitude. */
                /* Do not terminate X-Plane. */
            }
        }

        /* In local co-ordinates for drawing */
        XPLMWorldToLocal(a->loc.lat, a->loc.lon, a->altmsl, &x, &y, &z);
        a->drawinfo.x=x; a->drawinfo.y=y; a->drawinfo.z=z;	/* double -> float */

        a->new_node=0;
        a=a->next;
        active_i++;
    }

    return 1;
}


#include "traffic_passing_runtime.h"

/* Macro K2: make a read-only diagnostic snapshot after all journeys
 * and berth offsets have been evaluated. Limit to the telemetry bubble,
 * no movement adjustments, no terrain probes and no per-frame allocation. */
static void st_traffic_observe(void)
{
    if(!st_collision_diagnostics)return;
    double now=XPLMGetDataf(ref_monotonic);
    if(!st_ca_observer_due(now)) return;
    double utc=NAN;
    if(ref_schedule_day&&ref_schedule_time) {
        int day=XPLMGetDatai(ref_schedule_day);
        double sec=XPLMGetDataf(ref_schedule_time);
        if(day>=0&&day<=365&&isfinite(sec)&&sec>=0&&sec<86400)
            utc=day*86400.0+sec;
    }
    static st_ca_sample_t samples[ST_CA_MAX_VESSELS];
    size_t n=0;
    for(const active_route_t *a=active_routes; a&&n<ST_CA_MAX_VESSELS; a=a->next) {
        if(a->schedule_hidden||!st_track_visible(a)||!a->runtime_id||!a->route||!a->route->path||!a->ship||
           a->last_node<0||a->last_node>=a->route->pathlen||
           !isfinite(a->loc.lat)||!isfinite(a->loc.lon)||
           fabs(a->loc.lat)>=89.0||fabs(a->loc.lon)>180.0)
            continue;
        /* An out-of-coverage continuous vessel can retain an older pose
         * until recalc retires it. Exclude it from this diagnostic sample. */
        if(!(a->settings&&a->settings->schedule_mode)&&!st_tracking_km&&
           !inrange(current_tile,a->route->path[a->last_node])) continue;
        double length=2.0*st_vessel_semilen_m(a);
        if(!isfinite(length)||length<=0) continue;
        double beam=a->vessel?a->vessel->beam_m:0;
        int estimated=!isfinite(beam)||beam<=0||beam>length;
        if(estimated) beam=fmax(1.0,length*0.25);
        st_ca_sample_t *s=&samples[n++];
        memset(s,0,sizeof(*s));
        s->id=a->runtime_id;
        s->route_key=(uintptr_t)a->route;
        snprintf(s->route_id,sizeof(s->route_id),"%s",
                 a->route->route_id[0]?a->route->route_id:"LEGACY");
        s->vessel.lat=a->loc.lat; s->vessel.lon=a->loc.lon;
        s->vessel.heading_deg=a->drawinfo.heading;
        s->vessel.length_m=length; s->vessel.beam_m=fmin(beam,length);
        s->vessel.deceleration_mps2=st_effective_deceleration(a);
        s->reported_speed_mps=st_vessel_actual_speed_mps(a);
        s->estimated_beam=estimated;
        s->berth_waiting=a->journey_waiting||
           (a->last_node==0&&a->direction==-1)||
           (a->last_node==a->route->pathlen-1&&a->direction==1);
    }
    st_ca_observer_update(now,utc,samples,n,XPLMDebugString);
}

/* XPLMRegisterDrawCallback callback */
float	drawships(float  in_elapsed_since_last_call,                // nst0022
                float  in_elapsed_time_since_last_flight_loop,
                int    in_counter,
                void * in_refcon)
{
    float dummy = 0.0f; // nst0022
    active_route_t *a;
//    int is_night;     // nst0022 not used anymore
//  float now;          // nst0022
    float view_x, view_z;
//  int render_pass;    // nst0022
#ifdef DO_ACTIVE_LIST
# if IBM
    __int64 t1, t2;
    QueryPerformanceCounter((LARGE_INTEGER *) &t1);	/* start */
# else
    struct timeval t1, t2;
    gettimeofday(&t1, NULL);		/* start */
# endif
#endif

    //assert((inPhase==xplm_Phase_Objects) && inIsBefore); // nst0022 not needed anymore

    /* We're potentially called multiple times per frame:
     * reflections ("sim/graphics/view/world_render_type" == 1), multiple shadows (== 3) and finally normal (== 0).
     * So skip calculations if we've already run the calculations for this frame. */

    // nst0022 "frame": that is not true, coding is not frame-related, but related to elapsed simulation time
    //         so, the coding does not recalculate more than once in a second
    //         we do not need that, because we are called for every frame via flightloop, so always drawupdate()

    //if ((now = XPLMGetDataf(ref_monotonic)) != last_frame)
    {
        st_k3_restore_nominal();
        drawupdate();
        st_k3_tick();
        st_traffic_observe();
        if (st_show_wakes)
            st_wake_trails_update(XPLMGetDataf(ref_monotonic),
                              XPLMGetDataf(ref_view_x), XPLMGetDataf(ref_view_z));
      //last_frame = now;
#ifdef DO_ACTIVE_LIST
        drawtime = 0;
#endif
    }

    //render_pass = XPLMGetDatai(ref_rentype);            // nst0022
    //is_night = (int) (XPLMGetDataf(ref_night) + 0.67f); // nst0022 not used anymore
    view_x=XPLMGetDataf(ref_view_x);
    view_z=XPLMGetDataf(ref_view_z);

    if (st_show_smoke)
        st_smoke_begin(relpath);
    // nst0022 rendering is not relevant anymore, because we use instancing
    //if (render_pass == 1)		/* reflections */
    //{
    //    for (a=active_routes; a; a=a->next)
    //        if (*a->object_ref && inreflectrange(a->drawinfo.x - view_x, a->drawinfo.z - view_z))
    //            XPLMDrawObjects(*a->object_ref, 1, &(a->drawinfo), is_night, 1);
    //    do_wakes = 1;			/* Do wakes on base pass if reflections enabled */
    //}
    //else				/* shadows or base */
    {
        for (a=active_routes; a; a=a->next)
        {
            if (a->schedule_hidden || !indrawrange(a->drawinfo.x - view_x, a->drawinfo.z - view_z)) {
                if (a->instance_ref_ship) { XPLMDestroyInstance(a->instance_ref_ship); a->instance_ref_ship=NULL; }
                continue;
            }
            if (a->object_ref && *a->object_ref && !a->instance_ref_ship)
                a->instance_ref_ship = XPLMCreateInstance(*a->object_ref, drefs);

            if (a->instance_ref_ship && a->object_ref && *a->object_ref && indrawrange(a->drawinfo.x - view_x, a->drawinfo.z - view_z))
            {
                //XPLMDrawObjects(*a->object_ref, 1, &(a->drawinfo), is_night, 1); // nst0022
                XPLMInstanceSetPosition(a->instance_ref_ship, &(a->drawinfo), &dummy);  // nst0022
                if (st_show_smoke && (inwakerange(a->drawinfo.x-view_x,a->drawinfo.z-view_z) ||
                    hypotf(a->drawinfo.x-view_x,a->drawinfo.z-view_z) < 8000.0f))
                    st_smoke_update(a, st_vessel_actual_speed_mps(a), hypotf(a->drawinfo.x-view_x,a->drawinfo.z-view_z));

                int in_wakerange = inwakerange(a->drawinfo.x - view_x, a->drawinfo.z - view_z);

                // nst0022 2.2 begin

                int is_lingering = 0;

                if ((((a->last_node + 1) == a->route->pathlen) && (a->direction ==  1))  || // at end   of route
                    (( a->last_node      == 0                ) && (a->direction == -1)))    // at start of route
                {
                  is_lingering = 1;
                }

                // wakes
                if (0 && in_wakerange && a->instance_ref_wake)  // only show wakes for ships that are close enough
                {
                  if (st_vessel_actual_speed_mps(a) >= ST_WAKE_MIN_SPEED_MPS)  // Stage 6B.1: slow ferries
                  {
                    if (is_lingering == 0)
                    {
                      a->drawinfo.y += 0.40f; // workaroud: raise wake 40 cm (medium value, varies from ship to ship)
                      XPLMInstanceSetPosition(a->instance_ref_wake, &(a->drawinfo), &dummy);
                      a->drawinfo.y -= 0.40f; // restore old value, just in case

                      a->set_pos_once_wake = 0;
                    }
                    else
                    {
                      if (a->set_pos_once_wake == 0)
                      {
                        a->set_pos_once_wake = 1;

                        a->drawinfo.y -= 1.0f; // lower wake below water level, we do not want to see it
                        XPLMInstanceSetPosition(a->instance_ref_wake, &(a->drawinfo), &dummy);
                        a->drawinfo.y += 1.0f; // restore old value, just in case
                      }
                    }
                  }
                }
                // nst0022 2.2 end
            }
        }

        // nst0022 begin
        ///* Wakes. Drawn after drawing the ships, so that the ships' hulls are visible through alpha.
        // * Batched together to reduce texture swaps. */
        //if (render_pass == 0 && do_wakes)	/* Only draw wakes in base pass */
        //{
        //    do_wakes = 0;
        //    // XPLMSetGraphicsState(1, 1, 1,   1, 1,   0, 0);	/* No depth test/write  - doesn't work with XPLMDrawObjects */
        //    glEnable(GL_POLYGON_OFFSET_FILL);			/* Do this instead - Yuk! */
        //    glPolygonOffset(-2,-2);

        //    for (a=active_routes; a; a=a->next)
        //        if ((st_vessel_speed_mps(a) >= WAKE_MINSPEED) &&	/* Only draw wakes for ships going at speed */
        //            (a->last_node+a->direction >= 0) && (a->last_node+a->direction < a->route->pathlen) &&	/* and not lingering */
        //            inwakerange(a->drawinfo.x - view_x, a->drawinfo.z - view_z))				/* and closeish */
        //        {

        //        }
        //    glDisable(GL_POLYGON_OFFSET_FILL);
        // nst0022 end
        //}
    }

#ifdef DO_ACTIVE_LIST
# if IBM
    QueryPerformanceCounter((LARGE_INTEGER *) &t2);	/* stop */
    drawtime += ((t2 - t1) * 1000000) / ticks_per_sec;
# else
    gettimeofday(&t2, NULL);		/* stop */
    drawtime += (t2.tv_sec-t1.tv_sec) * 1000000 + t2.tv_usec - t1.tv_usec;
# endif
    if (drawtime>drawmax) { drawmax=drawtime; }
    //if (!render_pass) { last_frame = 0; }	/* In DEBUG recalculate while paused for easier debugging / profiling */
#endif
    if (st_show_smoke)
        st_smoke_end();
//  return 1; // nst0022
	return -1.0; // -1.0 executes every 1 frame
}



/**********************************************************************
 * Stage 54E.6b: Screen-space vessel identification labels.
 *
 * Uses X-Plane's published 3D matrices in a 2D drawing callback.
 * No legacy OpenGL 3D rendering is required.
 **********************************************************************/

#define ST_LABEL_DISTANCE_DEFAULT 5000.0f

static int st_labels_enabled = 1;

/* Stage 54E.6b.5: Individual label fields. */
static int st_label_show_runtime   = 1;
static int st_label_show_name      = 1;
static int st_label_show_catalogue = 0;
static int st_label_show_route     = 0;
static int st_label_show_speed     = 0;
static int st_label_show_heading   = 0;

#define ST_LABEL_MAX_LINES 6
#define ST_LABEL_LINE_SIZE 256
static int st_labels_registered = 0;

static float st_label_distance =
    ST_LABEL_DISTANCE_DEFAULT;

static XPLMDataRef st_label_world = NULL;
static XPLMDataRef st_label_projection = NULL;
static XPLMDataRef st_label_width = NULL;
static XPLMDataRef st_label_height = NULL;


/* Multiply a column-major 4x4 matrix by a vector. */
static void st_label_transform(
    float out[4],
    const float matrix[16],
    const float vector[4])
{
    int i;

    for (i = 0; i < 4; ++i)
    {
        out[i] =
            matrix[i]      * vector[0] +
            matrix[i + 4]  * vector[1] +
            matrix[i + 8]  * vector[2] +
            matrix[i + 12] * vector[3];
    }
}


/* Project a local 3D position to 2D screen coordinates. */
static int st_label_project(
    float x, float y, float z,
    const float world[16],
    const float projection[16],
    int width, int height,
    int *screen_x, int *screen_y)
{
    float position[4] = {x, y, z, 1.0f};
    float eye[4];
    float clip[4];
    float nx, ny;

    st_label_transform(eye, world, position);
    st_label_transform(clip, projection, eye);

    /* Reject positions behind or very close to camera. */
    if (!isfinite(clip[3]) || clip[3] <= 0.01f)
        return 0;

    nx = clip[0] / clip[3];
    ny = clip[1] / clip[3];

    if (!isfinite(nx) || !isfinite(ny))
        return 0;

    /* Reject positions outside the visible screen. */
    if (nx < -1.0f || nx > 1.0f ||
        ny < -1.0f || ny > 1.0f)
        return 0;

    *screen_x = (int)((nx + 1.0f) * 0.5f * width);
    *screen_y = (int)((ny + 1.0f) * 0.5f * height);

    return 1;
}


/* Draw the labels independently of ship instancing. */
static int st_draw_vessel_labels(
    XPLMDrawingPhase phase,
    int before,
    void *refcon)
{
    active_route_t *a;

    float world[16];
    float projection[16];

    float camera_x, camera_y, camera_z;
    float distance_limit_squared;

    float yellow[3] = {1.0f, 1.0f, 0.0f};
    float shadow[3] = {0.0f, 0.0f, 0.0f};

    int width, height;

    (void)phase;
    (void)before;
    (void)refcon;

    if (!plugin_enabled ||
        !done_init ||
        ships_suspended ||
        !st_labels_enabled ||
        !active_routes)
        return 1;

    if (XPLMGetDatavf(
            st_label_world, world, 0, 16) != 16)
        return 1;

    if (XPLMGetDatavf(
            st_label_projection, projection, 0, 16) != 16)
        return 1;

    width = XPLMGetDatai(st_label_width);
    height = XPLMGetDatai(st_label_height);

    if (width <= 0 || height <= 0)
        return 1;

    camera_x = XPLMGetDataf(ref_view_x);
    camera_y = XPLMGetDataf(ref_view_y);
    camera_z = XPLMGetDataf(ref_view_z);

    if (!isfinite(camera_x) ||
        !isfinite(camera_y) ||
        !isfinite(camera_z))
        return 1;

    distance_limit_squared =
        st_label_distance * st_label_distance;

    for (a = active_routes; a; a = a->next)
    {
        float x, y, z;
        float dx, dy, dz;
        float length, semilen, offset;
        float heading;
        int sx, sy;
        int line_count = 0;
        int line_index;
        int line_height = 15;

        char labels[ST_LABEL_MAX_LINES][ST_LABEL_LINE_SIZE];

        const char *vessel_name;
        const char *route_name;
        const char *catalogue_id;

        if (!a->runtime_id ||
            !a->instance_ref_ship ||
            !a->object_ref ||
            !*a->object_ref ||
            !a->ship)
            continue;

        x = a->drawinfo.x;
        y = a->drawinfo.y;
        z = a->drawinfo.z;

        if (!isfinite(x) ||
            !isfinite(y) ||
            !isfinite(z) ||
            !isfinite(a->drawinfo.heading))
            continue;

        dx = x - camera_x;
        dy = y - camera_y;
        dz = z - camera_z;

        if (dx * dx + dy * dy + dz * dz >
            distance_limit_squared)
            continue;

        /* Custom models use a bow-based origin.
         * Place their labels nearer the vessel centre.
         */
        if (a->vessel)
            length = (float)a->vessel->length_m;
        else
            length = 2.0f * a->ship->semilen;

        semilen = length * 0.5f;

        if (a->vessel)
        {
            heading = a->drawinfo.heading *
                      (float)(M_PI / 180.0);

            x -= sinf(heading) * semilen;
            z += cosf(heading) * semilen;
        }

        /* Initial estimated height above waterline. */
        offset = length * 0.15f + 3.0f;

        if (offset < 5.0f)
            offset = 5.0f;

        if (offset > 50.0f)
            offset = 50.0f;

        y += offset;

        if (!st_label_project(
                x, y, z,
                world, projection,
                width, height,
                &sx, &sy))
            continue;


        /* Obtain vessel identity from existing route data. */

        route_name =
            (a->route && a->route->name &&
             a->route->name[0])
            ? a->route->name
            : "Unnamed route";

        vessel_name =
            (a->vessel && a->vessel->name[0])
            ? a->vessel->name
            : route_name;

        catalogue_id =
            a->vessel
            ? a->vessel->ship_id
            : "LEGACY";


        /* Runtime identifier. */

        if (st_label_show_runtime)
        {
            snprintf(
                labels[line_count++],
                ST_LABEL_LINE_SIZE,
                "ST-%03u",
                a->runtime_id);
        }


        /* Vessel name, or route name for legacy vessels. */

        if (st_label_show_name)
        {
            snprintf(
                labels[line_count++],
                ST_LABEL_LINE_SIZE,
                "%s",
                vessel_name);
        }


        /* Vessel catalogue identifier. */

        if (st_label_show_catalogue)
        {
            snprintf(
                labels[line_count++],
                ST_LABEL_LINE_SIZE,
                "%s",
                catalogue_id);
        }


        /* Avoid displaying the same name twice. */

        if (st_label_show_route &&
            (!st_label_show_name ||
             strcmp(vessel_name, route_name) != 0))
        {
            snprintf(
                labels[line_count++],
                ST_LABEL_LINE_SIZE,
                "%s",
                route_name);
        }


        /* Current instantaneous vessel speed. */

        if (st_label_show_speed)
        {
            double knots =
                st_vessel_actual_speed_mps(a) * 1.94384449;

            if (isfinite(knots) && knots >= 0.0)
            {
                snprintf(
                    labels[line_count++],
                    ST_LABEL_LINE_SIZE,
                    "Speed: %.1f kts",
                    knots);
            }
        }


        /* Vessel heading, normalized to 000-359 degrees. */

        if (st_label_show_heading)
        {
            float hdg =
                fmodf(a->drawinfo.heading, 360.0f);

            int heading_deg;

            if (hdg < 0.0f)
                hdg += 360.0f;

            heading_deg =
                ((int)(hdg + 0.5f)) % 360;

            snprintf(
                labels[line_count++],
                ST_LABEL_LINE_SIZE,
                "%03d deg",
                heading_deg);
        }


        if (line_count == 0)
            continue;


        /* Draw upwards from the vessel anchor.
         * Keep the runtime identifier at the top.
         */

        sy += 5;

        if (sy < 0 ||
            sy + line_count * line_height >= height)
            continue;


        /* Check that the complete label fits on screen. */

        {
            int fits = 1;

            for (line_index = 0;
                 line_index < line_count;
                 ++line_index)
            {
                float text_width = XPLMMeasureString(
                    xplmFont_Basic,
                    labels[line_index],
                    (int)strlen(labels[line_index]));

                if (sx - text_width * 0.5f < 1.0f ||
                    sx + text_width * 0.5f >= width - 1)
                {
                    fits = 0;
                    break;
                }
            }

            if (!fits)
                continue;
        }


        /* Render each line, horizontally centred. */

        for (line_index = 0;
             line_index < line_count;
             ++line_index)
        {
            float text_width = XPLMMeasureString(
                xplmFont_Basic,
                labels[line_index],
                (int)strlen(labels[line_index]));

            int text_x =
                sx - (int)(text_width * 0.5f);

            int text_y =
                sy + (line_count - 1 - line_index)
                     * line_height;

            /* Black shadow. */

            XPLMDrawString(
                shadow,
                text_x + 1,
                text_y - 1,
                labels[line_index],
                NULL,
                xplmFont_Basic);

            /* Yellow foreground. */

            XPLMDrawString(
                yellow,
                text_x,
                text_y,
                labels[line_index],
                NULL,
                xplmFont_Basic);
        }

    }

    return 1;
}


/* Locate optional label-related X-Plane datarefs. */
static void st_labels_init(void)
{
    st_label_world = XPLMFindDataRef(
        "sim/graphics/view/world_matrix");

    st_label_projection = XPLMFindDataRef(
        "sim/graphics/view/projection_matrix_3d");

    st_label_width = XPLMFindDataRef(
        "sim/graphics/view/window_width");

    st_label_height = XPLMFindDataRef(
        "sim/graphics/view/window_height");

    if (st_label_world &&
        st_label_projection &&
        st_label_width &&
        st_label_height)
    {
        XPLMDebugString(
            "SeaTraffic: Vessel label datarefs available\n");
    }
    else
    {
        XPLMDebugString(
            "SeaTraffic: Vessel label datarefs unavailable; "
            "ship operation unaffected\n");
    }
}


/* Register only one label drawing callback. */
static void st_labels_register(void)
{
    if (st_labels_registered ||
        !st_label_world ||
        !st_label_projection ||
        !st_label_width ||
        !st_label_height)
        return;

    st_labels_registered = XPLMRegisterDrawCallback(
        st_draw_vessel_labels,
        xplm_Phase_Window,
        0,
        NULL);

    if (st_labels_registered)
    {
        XPLMDebugString(
            "SeaTraffic: Vessel label drawing registered\n");
    }
    else
    {
        XPLMDebugString(
            "SeaTraffic: Vessel label registration failed; "
            "ship operation unaffected\n");
    }
}


/* Remove callback before releasing vessel resources. */
static void st_labels_unregister(void)
{
    if (!st_labels_registered)
        return;

    XPLMUnregisterDrawCallback(
        st_draw_vessel_labels,
        xplm_Phase_Window,
        0,
        NULL);

    st_labels_registered = 0;

    XPLMDebugString(
        "SeaTraffic: Vessel label drawing unregistered\n");
}


/**********************************************************************
 * Stage 54E.6b.6: Independent vessel label menu.
 *
 * Existing X-Plane map menu handling remains unchanged.
 **********************************************************************/

static XPLMMenuID st_label_menu = NULL;
static int st_label_menu_index = -1;

#define ST_LABEL_MENU_COUNT 7
#define ST_LABEL_DISTANCE_COUNT 5

typedef struct
{
    const char *title;
    int metres;
    int item_index;

} st_label_distance_item_t;

static st_label_distance_item_t st_label_distances[
    ST_LABEL_DISTANCE_COUNT
] = {
    { "Viewing distance: 1 km",  1000, -1 },
    { "Viewing distance: 2 km",  2000, -1 },
    { "Viewing distance: 5 km",  5000, -1 },
    { "Viewing distance: 10 km", 10000, -1 },
    { "Viewing distance: 20 km", 20000, -1 }
};


static int st_label_valid_distance(int metres)
{
    int i;

    for (i = 0; i < ST_LABEL_DISTANCE_COUNT; ++i)
    {
        if (st_label_distances[i].metres == metres)
            return 1;
    }

    return 0;
}

typedef struct
{
    const char *title;
    int *setting;
    int item_index;

} st_label_menu_item_t;


static st_label_menu_item_t st_label_menu_items[
    ST_LABEL_MENU_COUNT
] = {
    {
        "Show vessel labels",
        &st_labels_enabled,
        -1
    },
    {
        "Runtime identifier",
        &st_label_show_runtime,
        -1
    },
    {
        "Vessel name",
        &st_label_show_name,
        -1
    },
    {
        "Catalogue identifier",
        &st_label_show_catalogue,
        -1
    },
    {
        "Route name",
        &st_label_show_route,
        -1
    },
    {
        "Cruising speed",
        &st_label_show_speed,
        -1
    },
    {
        "Vessel heading",
        &st_label_show_heading,
        -1
    }
};


/* Synchronize menu checkmarks with current settings. */
static void st_label_menu_refresh(void)
{
    int i;

    if (!st_label_menu)
        return;

    for (i = 0; i < ST_LABEL_MENU_COUNT; ++i)
    {
        st_label_menu_item_t *item =
            &st_label_menu_items[i];

        if (item->item_index < 0)
            continue;

        XPLMCheckMenuItem(
            st_label_menu,
            item->item_index,
            *item->setting
                ? xplm_Menu_Checked
                : xplm_Menu_Unchecked);

        /* Individual settings remain configurable
         * even when the master label switch is off.
         */
    }

    for (i = 0; i < ST_LABEL_DISTANCE_COUNT; ++i)
    {
        st_label_distance_item_t *item =
            &st_label_distances[i];

        if (item->item_index < 0)
            continue;

        XPLMCheckMenuItem(
            st_label_menu,
            item->item_index,
            st_label_distance == (float)item->metres
                ? xplm_Menu_Checked
                : xplm_Menu_Unchecked);
    }
}


/* Handle only our independent vessel label menu. */
static void st_label_menu_handler(
    void *menu_refcon,
    void *item_refcon)
{
    int i;

    (void)menu_refcon;

    if (!st_label_menu)
        return;

    for (i = 0; i < ST_LABEL_MENU_COUNT; ++i)
    {
        st_label_menu_item_t *item =
            &st_label_menu_items[i];

        if (item_refcon != (void *)item)
            continue;

        *item->setting = !*item->setting;

        st_label_menu_refresh();

        put_prefs();

        {
            char message[256];

            snprintf(
                message,
                sizeof(message),
                "SeaTraffic: Label setting %s = %s\n",
                item->title,
                *item->setting ? "ON" : "OFF");

            XPLMDebugString(message);
        }

        return;
    }

    for (i = 0; i < ST_LABEL_DISTANCE_COUNT; ++i)
    {
        st_label_distance_item_t *item =
            &st_label_distances[i];

        if (item_refcon != (void *)item)
            continue;

        st_label_distance = (float)item->metres;

        st_label_menu_refresh();

        put_prefs();

        {
            char message[128];

            snprintf(
                message,
                sizeof(message),
                "SeaTraffic: Label viewing distance = %d m\n",
                item->metres);

            XPLMDebugString(message);
        }

        return;
    }
}


/* Create the submenu once after the main menu exists. */
static void st_label_menu_create(void)
{
    int i;

    if (st_label_menu || !my_menu_id)
        return;

    st_label_menu_index = XPLMAppendMenuItem(
        my_menu_id,
        "Vessel labels",
        NULL,
        0);

    if (st_label_menu_index < 0)
        return;

    st_label_menu = XPLMCreateMenu(
        "Vessel labels",
        my_menu_id,
        st_label_menu_index,
        st_label_menu_handler,
        NULL);

    if (!st_label_menu)
    {
        XPLMRemoveMenuItem(
            my_menu_id,
            st_label_menu_index);

        st_label_menu_index = -1;
        return;
    }

    for (i = 0; i < ST_LABEL_MENU_COUNT; ++i)
    {
        st_label_menu_item_t *item =
            &st_label_menu_items[i];

        item->item_index = XPLMAppendMenuItem(
            st_label_menu,
            item->title,
            (void *)item,
            0);

        if (i == 0)
            XPLMAppendMenuSeparator(st_label_menu);
    }

    XPLMAppendMenuSeparator(st_label_menu);

    for (i = 0; i < ST_LABEL_DISTANCE_COUNT; ++i)
    {
        st_label_distance_item_t *item =
            &st_label_distances[i];

        item->item_index = XPLMAppendMenuItem(
            st_label_menu,
            item->title,
            (void *)item,
            0);
    }

    st_label_menu_refresh();

    XPLMDebugString(
        "SeaTraffic: Vessel label submenu created\n");
}


/* Destroy child menu before destroying its parent. */
static void st_label_menu_destroy(void)
{
    int i;

    if (st_label_menu)
    {
        XPLMDestroyMenu(st_label_menu);
        st_label_menu = NULL;
    }

    if (my_menu_id && st_label_menu_index >= 0)
    {
        XPLMRemoveMenuItem(
            my_menu_id,
            st_label_menu_index);
    }

    st_label_menu_index = -1;

    for (i = 0; i < ST_LABEL_MENU_COUNT; ++i)
        st_label_menu_items[i].item_index = -1;

    for (i = 0; i < ST_LABEL_DISTANCE_COUNT; ++i)
        st_label_distances[i].item_index = -1;
}

#ifdef DO_ACTIVE_LIST
static void drawdebug(XPLMWindowID inWindowID, void *inRefcon)
{
    char buf[256];
    int top, bottom;
    static int left=10, right=310;
    float width, width1;
    float color[] = { 1.0, 1.0, 1.0 };	/* RGB White */
    float now=XPLMGetDataf(ref_monotonic);
    float view_x=XPLMGetDataf(ref_view_x);
    float view_z=XPLMGetDataf(ref_view_z);

    active_route_t *a=active_routes;

    XPLMGetScreenSize(NULL, &top);
    top-=20;	/* leave room for X-Plane's menubar */
    bottom=top-40-60*active_route_length(active_routes);
    XPLMSetWindowGeometry(inWindowID, left, top, right, bottom);
    XPLMDrawTranslucentDarkBox(left, top, right, bottom);

    sprintf(buf, "Tile: %+3d,%+4d Active: %2d      Now:  %7.1f", current_tile.south, current_tile.west, active_n, now);
    XPLMDrawString(color, left + 5, top - 10, buf, 0, xplmFont_Basic);
    sprintf(buf, "View: %10.3f,%10.3f,%10.3f %6.1f\xC2\xB0", XPLMGetDataf(ref_view_x), XPLMGetDataf(ref_view_y), XPLMGetDataf(ref_view_z), XPLMGetDataf(ref_view_h));
    XPLMDrawString(color, left + 5, top - 20, buf, 0, xplmFont_Basic);
    width=XPLMMeasureString(xplmFont_Basic, buf, strlen(buf));
    sprintf(buf, "Draw: %4d Max: %4d", drawtime, drawmax);
    XPLMDrawString(color, left + 5, top - 30, buf, 0, xplmFont_Basic);
    top-=40;

    while (a!=NULL)
    {
        sprintf(buf, "%s: %s", ships[a->route->ship_kind].token, a->route->name);
        XPLMDrawString(color, left + 5, top - 10, buf, 0, xplmFont_Basic);
        width1=XPLMMeasureString(xplmFont_Basic, buf, strlen(buf));
        if (width1>width) { width=width1; }
        sprintf(buf, "Path: %3d/%3d %+d Last: %7.1f Next: %7.1f", a->last_node, a->route->pathlen, a->direction, a->last_time, a->next_time);
        XPLMDrawString(color, left + 5, top - 20, buf, 0, xplmFont_Basic);
        width1=XPLMMeasureString(xplmFont_Basic, buf, strlen(buf));
        if (width1>width) { width=width1; }
        sprintf(buf, "Last: %11.7f,%12.7f %6.1f\xC2\xB0", a->route->path[a->last_node].lat, a->route->path[a->last_node].lon, a->last_hdg * 180.0*M_1_PI);
        XPLMDrawString(color, left + 5, top - 30, buf, 0, xplmFont_Basic);
        sprintf(buf, "Now:  %11.7f,%12.7f %7.1f", a->loc.lat, a->loc.lon, a->altmsl);
        XPLMDrawString(color, left + 5, top - 40, buf, 0, xplmFont_Basic);
        sprintf(buf, "Draw: %10.3f,%10.3f,%10.3f %6.1f\xC2\xB0 %s", a->drawinfo.x, a->drawinfo.y, a->drawinfo.z, a->drawinfo.heading, indrawrange(a->drawinfo.x - view_x, a->drawinfo.z - view_z) ? "" : "*");
        XPLMDrawString(color, left + 5, top - 50, buf, 0, xplmFont_Basic);
        top-=60;
        a=a->next;
    }
    right=20+(int)width;	/* For next time */
}
#endif	/* DO_ACTIVE_LIST */

//---------
// function
//---------

/* Change diagnostic state only: do not reset active collision plans,
 * timed delays, berth holds, or movement clocks. */
static void st_set_collision_diagnostics(int enabled)
{
    st_collision_diagnostics=!!enabled;
    st_ca_observer_reset();
    st_k3_pair_log_time=-INFINITY;
    st_k3_summary=-1;
    st_k4_last_summary=st_k5_summary=-INFINITY;
}

// nst0022 2.1 begin
static void menuhandler(void * inMenuRef,
                        void * inItemRef)
{

  switch ((intptr_t) inItemRef)
  {
    case menu_index_item1: toggle_menu_item(menu_index_item1, &check1); break;
    case menu_index_item2: toggle_menu_item(menu_index_item2, &check2); break;
    case menu_index_item3: toggle_menu_item(menu_index_item3, &check3); break;
    case menu_index_wakes:
        st_show_wakes = !st_show_wakes;
        XPLMCheckMenuItem(my_menu_id, menu_index_wakes,
            st_show_wakes ? xplm_Menu_Checked : xplm_Menu_Unchecked);
        if (!st_show_wakes)
            st_trails_clear_all();
        put_prefs();
        break;
    case menu_index_smoke:
        st_show_smoke = !st_show_smoke;
        XPLMCheckMenuItem(my_menu_id, menu_index_smoke,
            st_show_smoke ? xplm_Menu_Checked : xplm_Menu_Unchecked);
        if (!st_show_smoke)
            st_smoke_shutdown();
        put_prefs();
        break;
    case menu_index_collision_diagnostics:
        st_set_collision_diagnostics(!st_collision_diagnostics);
        XPLMCheckMenuItem(my_menu_id, menu_index_collision_diagnostics,
            st_collision_diagnostics ? xplm_Menu_Checked : xplm_Menu_Unchecked);
        XPLMDebugString(st_collision_diagnostics ?
            "SeaTraffic: Detailed collision diagnostics enabled\n" :
            "SeaTraffic: Detailed collision diagnostics disabled; avoidance remains active\n");
        put_prefs();
        break;
  }
}

//---------
// function
//---------

static void toggle_menu_item( menu_index_t    menu_index_itemx,
                              XPLMMenuCheck * check)
{
  XPLMMenuCheck tmpCheck = xplm_Menu_NoCheck;

  XPLMCheckMenuItemState(my_menu_id, menu_index_itemx, &tmpCheck);

  tmpCheck = (tmpCheck == xplm_Menu_Checked) ? xplm_Menu_Unchecked : xplm_Menu_Checked;

  * check = tmpCheck;

  XPLMCheckMenuItem(my_menu_id, menu_index_itemx, tmpCheck);
}

//---------
// function
//---------

static void put_prefs()
{
    char path[PATH_MAX];
    char temporary[PATH_MAX];

    int n;
    int failed;

    FILE *fh;

    XPLMMenuCheck current1 = xplm_Menu_Checked;
    XPLMMenuCheck current2 = xplm_Menu_Checked;
    XPLMMenuCheck current3 = xplm_Menu_Checked;

    if (!my_menu_id)
        return;

    XPLMCheckMenuItemState(
        my_menu_id, menu_index_item1, &current1);

    XPLMCheckMenuItemState(
        my_menu_id, menu_index_item2, &current2);

    XPLMCheckMenuItemState(
        my_menu_id, menu_index_item3, &current3);

    n = snprintf(
        path, sizeof(path), "%s/prefs", relpath);

    if (n < 0 || (size_t)n >= sizeof(path))
        return;

    n = snprintf(
        temporary, sizeof(temporary), "%s.tmp", path);

    if (n < 0 || (size_t)n >= sizeof(temporary))
        return;

    fh = fopen(temporary, "w");

    if (!fh)
    {
        XPLMDebugString(
            "SeaTraffic: Unable to write preferences\n");

        return;
    }

    failed = fprintf(
        fh,
        "%d%d%d\n"
        "show_wakes=%d\n"
        "show_smoke=%d\n"
        "collision_diagnostics=%d\n"
        "labels_enabled=%d\n"
        "label_show_runtime=%d\n"
        "label_show_name=%d\n"
        "label_show_catalogue=%d\n"
        "label_show_route=%d\n"
        "label_show_speed=%d\n"
        "label_show_heading=%d\n"
        "label_distance_m=%d\n",
        (int)current1,
        (int)current2,
        (int)current3,
        st_show_wakes,
        st_show_smoke,
        st_collision_diagnostics,
        st_labels_enabled,
        st_label_show_runtime,
        st_label_show_name,
        st_label_show_catalogue,
        st_label_show_route,
        st_label_show_speed,
        st_label_show_heading,
        (int)st_label_distance) < 0;

    if (fclose(fh) != 0)
        failed = 1;

    if (failed)
    {
        remove(temporary);

        XPLMDebugString(
            "SeaTraffic: Preference write failed\n");

        return;
    }

    if (rename(temporary, path) != 0)
    {
        remove(temporary);

        XPLMDebugString(
            "SeaTraffic: Preference replacement failed\n");

        return;
    }

    check1_old = current1;
    check2_old = current2;
    check3_old = current3;

    XPLMDebugString(
        "SeaTraffic: Preferences saved\n");
}

//---------
// function
//---------

static void get_prefs()
{
    char path[PATH_MAX];
    char text[256];

    int n;

    FILE *fh = NULL;

    check1 = xplm_Menu_Checked;
    check2 = xplm_Menu_Checked;
    check3 = xplm_Menu_Checked;

    st_show_wakes = 1;
    st_show_smoke = 1;
    st_collision_diagnostics = 0;
    st_labels_enabled       = 1;
    st_label_show_runtime   = 1;
    st_label_show_name      = 1;
    st_label_show_catalogue = 0;
    st_label_show_route     = 0;
    st_label_show_speed     = 0;
    st_label_show_heading   = 0;

    st_label_distance = ST_LABEL_DISTANCE_DEFAULT;

    n = snprintf(
        path, sizeof(path), "%s/prefs", relpath);

    if (n >= 0 && (size_t)n < sizeof(path))
        fh = fopen(path, "r");

    if (fh)
    {
        if (fgets(text, sizeof(text), fh))
        {
            XPLMMenuCheck *checks[3] = {
                &check1, &check2, &check3
            };

            size_t i;
            size_t length = strlen(text);

            for (i = 0; i < 3 && i < length; ++i)
            {
                int value = text[i] - '0';

                if (value == (int)xplm_Menu_Checked ||
                    value == (int)xplm_Menu_Unchecked)
                {
                    *checks[i] = (XPLMMenuCheck)value;
                }
            }
        }

        while (fgets(text, sizeof(text), fh))
        {
            char key[64];
            char extra;

            int value;

            if (sscanf(
                    text,
                    "%63[^=]=%d %c",
                    key,
                    &value,
                    &extra) != 2)
                continue;

            if (strcmp(key, "label_distance_m") == 0)
            {
                if (st_label_valid_distance(value))
                    st_label_distance = (float)value;

                continue;
            }

            if (value != 0 && value != 1)
                continue;

            if (strcmp(key, "show_wakes") == 0)
                st_show_wakes = value;

            else if (strcmp(key, "show_smoke") == 0)
                st_show_smoke = value;

            else if (strcmp(key, "collision_diagnostics") == 0)
                st_collision_diagnostics = value;

            else if (strcmp(key, "labels_enabled") == 0)
                st_labels_enabled = value;

            else if (strcmp(key, "label_show_runtime") == 0)
                st_label_show_runtime = value;

            else if (strcmp(key, "label_show_name") == 0)
                st_label_show_name = value;

            else if (strcmp(key, "label_show_catalogue") == 0)
                st_label_show_catalogue = value;

            else if (strcmp(key, "label_show_route") == 0)
                st_label_show_route = value;

            else if (strcmp(key, "label_show_speed") == 0)
                st_label_show_speed = value;

            else if (strcmp(key, "label_show_heading") == 0)
                st_label_show_heading = value;
        }

        fclose(fh);

        XPLMDebugString(
            "SeaTraffic: Preferences loaded\n");
    }
    else
    {
        XPLMDebugString(
            "SeaTraffic: Using default preferences\n");
    }

    XPLMCheckMenuItem(
        my_menu_id, menu_index_item1, check1);

    XPLMCheckMenuItem(
        my_menu_id, menu_index_item2, check2);

    XPLMCheckMenuItem(
        my_menu_id, menu_index_item3, check3);

    XPLMCheckMenuItem(my_menu_id, menu_index_wakes,
        st_show_wakes ? xplm_Menu_Checked : xplm_Menu_Unchecked);

    XPLMCheckMenuItem(my_menu_id, menu_index_smoke,
        st_show_smoke ? xplm_Menu_Checked : xplm_Menu_Unchecked);
    XPLMCheckMenuItem(my_menu_id, menu_index_collision_diagnostics,
        st_collision_diagnostics ? xplm_Menu_Checked : xplm_Menu_Unchecked);

    check1_old = check1;
    check2_old = check2;
    check3_old = check3;

    {
        char message[256];

        snprintf(
            message,
            sizeof(message),
            "SeaTraffic: Label preferences: "
            "enabled=%d runtime=%d name=%d "
            "catalogue=%d route=%d speed=%d "
            "heading=%d distance=%d m\n",
            st_labels_enabled,
            st_label_show_runtime,
            st_label_show_name,
            st_label_show_catalogue,
            st_label_show_route,
            st_label_show_speed,
            st_label_show_heading,
            (int)st_label_distance);

        XPLMDebugString(message);
    }
}
// nst0022 2.1 end


#ifdef DEBUG
static void mybad(const char *inMessage)
{
    if (inMessage != NULL) {
        XPLMDebugString("SeaTraffic SDK error: ");
        XPLMDebugString(inMessage);
        XPLMDebugString("\n");
    }
}
#endif


static int failinit(char *outDescription)
{
    XPLMDebugString("SeaTraffic: ");
    XPLMDebugString(outDescription);
    XPLMDebugString("\n");
    return 0;
}


/* Convert path to posix style in-place */
static void posixify(char *path)
{
#if APL
    if (*path!='/')
    {
        /* X-Plane 9 - screw around with HFS paths FFS */
        int isfolder = (path[strlen(path)-1]==':');
        CFStringRef hfspath = CFStringCreateWithCString(NULL, path, kCFStringEncodingMacRoman);
        CFURLRef url = CFURLCreateWithFileSystemPath(NULL, hfspath, kCFURLHFSPathStyle, 0);
        CFStringRef posixpath = CFURLCopyFileSystemPath(url, kCFURLPOSIXPathStyle);
        CFStringGetCString(posixpath, path, PATH_MAX, kCFStringEncodingUTF8);
        CFRelease(hfspath);
        CFRelease(url);
        CFRelease(posixpath);
        if (isfolder && path[strlen(path)-1]!='/') { strcat(path, "/"); }	/* converting from HFS loses trailing separator */
    }
#elif IBM
    char *c;
    for (c=path; *c; c++) if (*c=='\\') *c='/';
#endif
}


/**********************************************************************
 Plugin entry points
 **********************************************************************/

/* Validate the common atlas once at startup; map failure is nonfatal. */
static void st_map_icons_init(void)
{
    static const unsigned char png_signature[8] =
        {137, 80, 78, 71, 13, 10, 26, 10};
    char absolute_path[PATH_MAX], message[PATH_MAX + 128];
    unsigned char header[33];
    struct stat info;
    FILE *fh;

    st_map_sheet_available = 0;
    st_map_sheet_path[0] = '\0';
    int n = snprintf(absolute_path, sizeof(absolute_path), "%s%s",
                     mypath, ST_MAP_SHEET_REL);
    int r = snprintf(st_map_sheet_path, sizeof(st_map_sheet_path), "%s%s",
                     relpath, ST_MAP_SHEET_REL);
    if (n < 0 || (size_t)n >= sizeof(absolute_path) ||
        r < 0 || (size_t)r >= sizeof(st_map_sheet_path))
    {
        XPLMDebugString("SeaTraffic: Map icon sheet path too long\n");
        return;
    }

    if (stat(absolute_path, &info) != 0 || !S_ISREG(info.st_mode) ||
        info.st_size < (long)sizeof(header) || !(fh = fopen(absolute_path, "rb")))
    {
        snprintf(message, sizeof(message),
                 "SeaTraffic: Map icon sheet unavailable: %s\n", absolute_path);
        XPLMDebugString(message);
        return;
    }
    size_t got = fread(header, 1, sizeof(header), fh);
    fclose(fh);
    /* PNG signature and first IHDR chunk: 256 x 256, 8-bit RGBA. */
    if (got != sizeof(header) ||
        memcmp(header, png_signature, sizeof(png_signature)) != 0 ||
        memcmp(header + 8, "\x00\x00\x00\x0dIHDR", 8) != 0)
    {
        XPLMDebugString("SeaTraffic: Invalid map icon sheet PNG header\n");
        return;
    }
    unsigned long width = ((unsigned long)header[16] << 24) |
                          ((unsigned long)header[17] << 16) |
                          ((unsigned long)header[18] << 8) | header[19];
    unsigned long height = ((unsigned long)header[20] << 24) |
                           ((unsigned long)header[21] << 16) |
                           ((unsigned long)header[22] << 8) | header[23];
    if (width != ST_MAP_SHEET_COLS * ST_MAP_CELL_PX ||
        height != ST_MAP_SHEET_ROWS * ST_MAP_CELL_PX ||
        header[24] != 8 || header[25] != 6)
    {
        XPLMDebugString("SeaTraffic: Invalid map icon sheet dimensions/format\n");
        return;
    }
    st_map_sheet_available = 1;
    XPLMDebugString("SeaTraffic: Shared map icon sheet ready (15 categories)\n");
    XPLMDebugString("SeaTraffic: Map icons use fixed 40 UI-unit size\n");
}


/* Registered vessels use their actual catalogue category; legacy boats
 * use the route category. No per-vessel icon filename or texture lookup. */
static int st_vessel_map_cell(const active_route_t *a, int *s, int *t)
{
    if (!st_map_sheet_available || !a || !a->route)
        return 0;

    int kind = (int)a->route->ship_kind;
    if (a->vessel && (int)a->vessel->category >= 0 &&
        a->vessel->category < ship_kind_count)
        kind = (int)a->vessel->category;

    if (kind < 0 || kind >= ship_kind_count)
        return 0;

    *s = kind % ST_MAP_SHEET_COLS;
    /* Atlas rows are written top-down; the SDK's cell origin is bottom-left. */
    *t = ST_MAP_SHEET_ROWS - 1 - kind / ST_MAP_SHEET_COLS;
    return 1;
}


PLUGIN_API int XPluginStart(char *outName, char *outSignature, char *outDescription)
{
    char buffer[PATH_MAX], *c;

    sprintf(outName, "SeaTraffic v%.1f", VERSION);
    strcpy(outSignature, "Marginal.SeaTraffic");
    sprintf(outDescription, "SeaTraffic v%.1f. Animated marine traffic. By Marginal, updated for XP 12.0+ by kartingkid", VERSION);

#ifdef DEBUG
    XPLMSetErrorCallback(mybad);
#endif

    /* Get path for my resources in posix format */
    XPLMEnableFeature("XPLM_USE_NATIVE_PATHS", 1);	/* X-Plane 10+ */
    XPLMGetPluginInfo(XPLMGetMyID(), NULL, mypath, NULL, NULL);
    posixify(mypath);
    if (!(c=strrchr(mypath, '/')))
    {
        strcpy(outDescription, "Can't find my plugin");
        return failinit(outDescription);
    }
    *(c+1)='\0';
    if (!strcmp(c-3, "/32/") || !strcmp(c-3, "/64/")) { *(c-2)='\0'; }	/* plugins one level down on some builds, so go up */

    XPLMGetSystemPath(buffer);
    posixify(buffer);
    if (strncmp(mypath, buffer, strlen(buffer)) != 0)
    {
        strcpy(outDescription,
               "SeaTraffic plugin path is outside the X-Plane directory");
        return failinit(outDescription);
    }

    relpath = mypath + strlen(buffer);

    st_map_icons_init();

    st_patch_objects_load();

    if (!readroutes(mypath, outDescription)) { return failinit(outDescription); }	/* read routes.txt */

    ref_view_x   =XPLMFindDataRef("sim/graphics/view/view_x");
    ref_view_y   =XPLMFindDataRef("sim/graphics/view/view_y");
    ref_view_z   =XPLMFindDataRef("sim/graphics/view/view_z");
    ref_view_h   =XPLMFindDataRef("sim/graphics/view/view_heading");
    ref_plane_lat=XPLMFindDataRef("sim/flightmodel/position/latitude");
    ref_plane_lon=XPLMFindDataRef("sim/flightmodel/position/longitude");
    ref_night    =XPLMFindDataRef("sim/graphics/scenery/percent_lights_on");
    ref_rentype  =XPLMFindDataRef("sim/graphics/view/world_render_type");
    ref_monotonic=XPLMFindDataRef("sim/time/total_running_time_sec");
    ref_schedule_time=XPLMFindDataRef("sim/time/zulu_time_sec");
    ref_schedule_day=XPLMFindDataRef("sim/time/zulu_date_days");
    if (!(ref_view_x && ref_view_y && ref_view_z && ref_view_h && ref_plane_lat && ref_plane_lon && ref_night && ref_rentype && ref_monotonic))
    {
        strcpy(outDescription, "Can't access X-Plane datarefs!");
        return failinit(outDescription);
    }

    vessels_init(mypath);
    assignments_init(mypath);
    route_settings_init(mypath);
    route_terminals_init(mypath);

    st_register_telemetry();

    st_labels_init();

    srand(time(NULL));	/* Seed rng */

#ifdef DO_ACTIVE_LIST
    windowId = XPLMCreateWindow(10, 750, 310, 650, 1, drawdebug, NULL, NULL, NULL);	/* size overridden later */
# if IBM
    QueryPerformanceFrequency((LARGE_INTEGER *) &ticks_per_sec);
# endif
#endif

    return 1;
}


/* Temporarily release X-Plane handles, retaining route progress and model choice. */
static void suspend_ships(void)
{
    active_route_t *a;
    if (ships_suspended) return;
    st_ca_observer_reset();
    st_k3_pending.active=0;
    st_k6_release_probe();
    st_k3_suspended_utc=st_k3_utc();
    st_k3_last_now=NAN; st_k3_last_utc=NAN; st_k3_last_scan=-1;
    ships_suspended_at = XPLMGetDataf(ref_monotonic);
    st_trails_clear_all();
    for (a = active_routes; a; a = a->next)
    {
        if (a->instance_ref_ship)
        {
            XPLMDestroyInstance(a->instance_ref_ship);
            a->instance_ref_ship = NULL;
        }
        if (a->instance_ref_wake)
        {
            XPLMDestroyInstance(a->instance_ref_wake);
            a->instance_ref_wake = NULL;
        }
        if (a->ref_probe)
        {
            XPLMDestroyProbe(a->ref_probe);
            a->ref_probe = NULL;
        }
    }
    ships_suspended = 1;
    XPLMDebugString("SeaTraffic: Ships suspended at current route positions\n");
}

/* Resume progress at the exact point it was suspended, not at a route origin. */
static void resume_ships(void)
{
    active_route_t *a;
    float elapsed;
    if (!ships_suspended) return;
    elapsed = XPLMGetDataf(ref_monotonic) - ships_suspended_at;
    if (elapsed < 0.0f) elapsed = 0.0f;
    double resume_utc=st_k3_utc();
    for (a = active_routes; a; a = a->next)
    {
        if(a->k3_plan.peer&&a->settings&&a->settings->schedule_mode&&
           (!isfinite(resume_utc)||!isfinite(st_k3_suspended_utc)||
            fabs(resume_utc-st_k3_suspended_utc)>5)) {
            st_k3_log("RESET",a->runtime_id,a->k3_plan.peer,"scheduled UTC advanced while suspended");
            memset(&a->k3_plan,0,sizeof(a->k3_plan));a->k3_state=0;
        }
        a->last_time += elapsed;
        if (a->heading_initialised)
            a->heading_update_time += elapsed;
        a->next_time += elapsed;
        a->schedule_clock_valid = 0;
        if(a->settings&&a->settings->schedule_mode&&
           (!isfinite(resume_utc)||!isfinite(st_k3_suspended_utc)||
            fabs(resume_utc-st_k3_suspended_utc)>5))
            st_k4_delay_step(a,0,0,1);
        if(a->k4_active) {
            a->k4_last_now+=elapsed;
            a->k4_last_utc=resume_utc;
        }

        /* Stage 57A: preserve journey progress. */
        if (a->journey_profile.valid)
            a->journey_start_time += elapsed;
        a->ref_probe = st_tracking_km ? NULL : XPLMCreateProbe(xplm_ProbeY);
        if (!a->schedule_hidden && !st_tracking_km && a->object_ref && *a->object_ref)
            a->instance_ref_ship = XPLMCreateInstance(*a->object_ref, drefs);
        a->set_pos_once_wake = 0;
    }
    ships_suspended = 0;
    XPLMDebugString("SeaTraffic: Ships resumed from saved route positions\n");
}

/* Release all active ships and their associated X-Plane resources. */
static void cleanup_active_routes(void)
{
    st_k3_reset("active routes cleaned up");
    st_ca_observer_reset();
    while (active_routes != NULL)
    {
        active_route_pop(&active_routes, 0);
    }

    active_n = 0;
    need_recalc = 1;
    ships_suspended = 0;
}



static void st_map_destroy(void)
{
    if (g_layer)
    {
        XPLMMapLayerID layer = g_layer;

        XPLMDebugString(
            "SeaTraffic: Destroying map layer\n");

        if (XPLMDestroyMapLayer(layer))
        {
            g_layer = NULL;
            s_icon_width = 0.0f;

            XPLMDebugString(
                "SeaTraffic: Map layer destroyed\n");
        }
        else
        {
            XPLMDebugString(
                "SeaTraffic: Map layer destruction failed\n");
        }
    }
}


PLUGIN_API void XPluginStop(void)
{
    st_ca_observer_reset();
    st_smoke_shutdown();
    st_labels_unregister();

    /* No callbacks may access model or route data after this point. */
    if (flightloop_registered)
    {
        XPLMUnregisterFlightLoopCallback(drawships, NULL);
        flightloop_registered = 0;
    }
    plugin_enabled = 0;

    st_map_destroy();

    /* Instances and probes must be destroyed before unloading objects. */
    cleanup_active_routes();
    st_patch_objects_unload();

    st_unregister_telemetry();

    /* Free route definitions and ship model resources. */
    route_terminals_cleanup();
    route_settings_cleanup();
    assignments_cleanup();
    routes_cleanup();
    models_cleanup();
    vessels_cleanup();


#ifdef DO_ACTIVE_LIST
    if (windowId)
    {
        XPLMDestroyWindow(windowId);
        windowId = NULL;
    }
#endif


    st_label_menu_destroy();

    if (my_menu_id)
    {
        XPLMDestroyMenu(my_menu_id);
        my_menu_id = NULL;
    }
    if (my_menu_index >= 0)
    {
        XPLMRemoveMenuItem(XPLMFindPluginsMenu(), my_menu_index);
        my_menu_index = -1;
    }

    /* Map creation hooks are managed by X-Plane for the plugin lifetime;
       the SDK does not provide an unregister function. */
    done_init = 0;
    map_hook_registered = 0;
    XPLMDebugString("SeaTraffic: Plugin cleanup complete\n");
}


PLUGIN_API int XPluginEnable(void)
{
    plugin_enabled = 1;

    st_labels_register();

    /* There is no map-hook unregister API. Register just once for this
       plugin lifetime and gate its callback while disabled. */
    if (!map_hook_registered)
    {
        XPLMRegisterMapCreationHook(&create_our_map_layer, NULL);
        map_hook_registered = 1;
    }

    /* Restore existing ships before exposing them to the map. */
    if (done_init)
    {
        resume_ships();

        if (XPLMMapExists(XPLM_MAP_USER_INTERFACE))
            create_our_map_layer(
                XPLM_MAP_USER_INTERFACE, NULL);
    }

    /* Default models are initialized later, after scenery libraries load. */
    if (done_init && !flightloop_registered)
    {
        XPLMRegisterFlightLoopCallback(drawships, 0.1f, NULL);
        flightloop_registered = 1;
    }
    return 1;
}

PLUGIN_API void XPluginDisable(void)
{
    st_smoke_shutdown();
    plugin_enabled = 0;

    st_labels_unregister();

    if (flightloop_registered)
    {
        XPLMUnregisterFlightLoopCallback(drawships, NULL);
        flightloop_registered = 0;
    }

    st_map_destroy();

    /* Release only X-Plane handles; retain route progress and ship models. */
    suspend_ships();


    if (done_init)
        put_prefs();

    XPLMDebugString("SeaTraffic: Plugin disabled\n");
}

PLUGIN_API void XPluginReceiveMessage(XPLMPluginID inFrom, long inMessage, void *inParam)
{
    /* Defer model loading until the scenery library is available, as before. */
    if (!done_init && plugin_enabled)
    {
        if (!models_init(relpath))
        {
            /* Allow a subsequent scenery message to retry safely. */
            models_cleanup();
            XPLMDebugString("SeaTraffic: Model initialization failed\n");
            return;
        }

        vessels_load_models(relpath, mypath);
        assignments_validate_models();

        XPLMEnableFeature("XPLM_WANTS_REFLECTIONS", 1);
        my_menu_index = XPLMAppendMenuItem(XPLMFindPluginsMenu(), "SeaTraffic", NULL, 1);
        my_menu_id = XPLMCreateMenu("SeaTraffic", XPLMFindPluginsMenu(),
                                    my_menu_index, menuhandler, NULL);
        XPLMAppendMenuItem(my_menu_id, "Map: draw routes", (void *)menu_index_item1, 0);
        XPLMAppendMenuItem(my_menu_id, "Map: draw icons", (void *)menu_index_item2, 0);
        XPLMAppendMenuItem(my_menu_id, "Map: draw labels", (void *)menu_index_item3, 0);
        XPLMAppendMenuItem(my_menu_id, "Show wakes", (void *)menu_index_wakes, 0);
        XPLMAppendMenuItem(my_menu_id, "Show smoke", (void *)menu_index_smoke, 0);
        XPLMAppendMenuItem(my_menu_id, "Detailed collision diagnostics", (void *)menu_index_collision_diagnostics, 0);
        get_prefs();
        st_load_visibility();

        st_label_menu_create();

        done_init = 1;
        need_recalc = 1;

        if (XPLMMapExists(XPLM_MAP_USER_INTERFACE))
            create_our_map_layer(
                XPLM_MAP_USER_INTERFACE, NULL);

        if (!flightloop_registered)
        {
            XPLMRegisterFlightLoopCallback(drawships, 0.1f, NULL);
            flightloop_registered = 1;
        }
        XPLMDebugString("SeaTraffic: Plugin initialized\n");
        XPLMDebugString("SeaTraffic: Extended ripple wake reach enabled (L5.16)\n");
    }

    //if (ref_renopt)		/* change to rendering options causes SCENERY_LOADED */ // nst0022 2.3
    //{
    //    int new_active_max = XPLMGetDatai(ref_renopt) * RENDERING_SCALE;
    //    if (new_active_max > ACTIVE_MAX) { new_active_max = ACTIVE_MAX; }
    //    if (active_max != new_active_max)
    //    {
    //        active_max = new_active_max;
    //        need_recalc = 1;
    //    }
    //}
}

//---------
// function nst0022 2.1
//---------

void create_our_map_layer(const char  * mapIdentifier,
                          void        * refcon)
{
	if (plugin_enabled && done_init && !g_layer && mapIdentifier &&                     // only create while enabled
                                                        // (e.g., as a result of a previous callback), or, if we did,
                                                        // it is been destroyed
			!strcmp(mapIdentifier, XPLM_MAP_USER_INTERFACE))  // we only want to create a layer in the normal user interface map (not the IOS)
	{
		XPLMCreateMapLayer_t params = {0};

		params.structSize             = sizeof(XPLMCreateMapLayer_t);
		params.mapToCreateLayerIn     = XPLM_MAP_USER_INTERFACE;
		params.willBeDeletedCallback  = &will_be_deleted;
		params.prepCacheCallback      = &prep_cache;
		params.showUiToggle           = 1;                      // 1 = "SeaTraffic" appears in map window, is initially always checked
		params.refcon                 = NULL;
		params.layerType              = xplm_MapLayer_Markings;
		params.drawCallback           = &draw_markings;
		params.iconCallback           = &draw_marking_icons;
		params.labelCallback          = &draw_marking_labels;
		params.layerName              = "SeaTraffic";

		// note:  this could fail (return NULL), if we had not already confirmed,
    //        that params.mapToCreateLayerIn exists in X-Plane already

		s_icon_width = 0.0f;

        XPLMDebugString(
            "SeaTraffic: Creating map layer\n");

        g_layer = XPLMCreateMapLayer(&params);

        if (g_layer)
            XPLMDebugString(
                "SeaTraffic: Map layer created\n");
        else
            XPLMDebugString(
                "SeaTraffic: Map layer creation failed\n");
	}
}

//---------
// function nst0022 2.1
//---------

void prep_cache(XPLMMapLayerID        layerID,
                const float         * inTotalMapBoundsLeftTopRightBottom,
                XPLMMapProjectionID   projectionID,
                void                * inRefcon)
{

    if (!plugin_enabled ||
        !done_init ||
        !layerID ||
        !projectionID ||
        !inTotalMapBoundsLeftTopRightBottom)
        return;

	// because the map uses true cartographical projections, the size of 1 meter in map units can change
	// depending on where you are asking about
  // we ask about the midpoint of the available bounds and assume
  // the answer will not change too terribly much over the size of the maps shown in the UI

	const float midpoint_x = (inTotalMapBoundsLeftTopRightBottom[0] + inTotalMapBoundsLeftTopRightBottom[2]) / 2;
	const float midpoint_y = (inTotalMapBoundsLeftTopRightBottom[1] + inTotalMapBoundsLeftTopRightBottom[3]) / 2;

  // Geographic fallback: draw an icon 1000 metres wide if UI scaling is unavailable.

	s_icon_width = XPLMMapScaleMeter(projectionID, midpoint_x, midpoint_y) * 1000;
}

//---------
// function nst0022 2.1
//---------

void will_be_deleted( XPLMMapLayerID    layerID,
                      void            * inRefcon)
{
	if (layerID == g_layer)
  {
        g_layer = NULL;
        s_icon_width = 0.0f;

        XPLMDebugString(
            "SeaTraffic: Map layer deletion callback\n");
  }
}

//---------
// function nst0022 2.1
//---------

void draw_markings( XPLMMapLayerID        layerID,
                    const float         * inMapBoundsLeftTopRightBottom,
                    float                 zoomRatio,
                    float                 mapUnitsPerUserInterfaceUnit,
                    XPLMMapStyle          mapStyle,
                    XPLMMapProjectionID   projectionID,
                    void                * inRefcon)
{

    if (!plugin_enabled ||
        !done_init ||
        !g_layer ||
        layerID != g_layer ||
        !projectionID ||
        check1 != xplm_Menu_Checked)
  {
    return;
  }

  // nst022 2.3
  active_route_t  * a = active_routes; // first of active routes
  float             x,
                    y;

  //---------------
  // draw the lines
  //---------------

	// the arbitrary OpenGL drawing done for our markings layer

	XPLMSetGraphicsState(0, // no fog
		                   0, // 0 texture units
		                   0, // no lighting
		                   0, // no alpha testing
		                   1, // do alpha blend
		                   1, // do depth testing
		                   0  // no depth writingx
	);

	glColor3f(0.2, 0.5, 0.8); // blueish line color
  glLineWidth(2);           // same as xplane's flight paths
  // begin anti-aliasing
  glEnable    (GL_LINE_SMOOTH                       );
  glEnable    (GL_POLYGON_SMOOTH                    );
  glHint      (GL_LINE_SMOOTH_HINT   , GL_NICEST    );
  glHint      (GL_POLYGON_SMOOTH_HINT, GL_NICEST    );
  glEnable    (GL_BLEND                             );
  glBlendFunc (GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA );
  // end anti-aliasing

  //glLineStipple(1, 0xc6c6);   // define dashed line: 16 "pixels", 4 x (2 on, 2 off)
  //glEnable(GL_LINE_STIPPLE);  // use dashed line

  // nst022 2.3
  while (a != NULL)
  {
    if (!a->route ||
        !a->route->path ||
        a->route->pathlen < 2)
    {
        a = a->next;
        continue;
    }

    glBegin(GL_LINE_STRIP);

    for (int k = 0; k < a->route->pathlen; k++)
    {
		  XPLMMapProject(projectionID, a->route->path[k].lat, a->route->path[k].lon, &x, &y);

      glVertex3f(x, y, 0.0f);
    }

    glEnd();

    a = a->next;
  }
}

//---------
// function nst0022 2.1
//---------

void draw_marking_icons(XPLMMapLayerID        layerID,
                        const float         * inMapBoundsLeftTopRightBottom,
                        float                 zoomRatio,
                        float                 mapUnitsPerUserInterfaceUnit,
                        XPLMMapStyle          mapStyle,
                        XPLMMapProjectionID   projectionID,
                        void                * inRefcon)
{

    if (!st_map_sheet_available ||
        !plugin_enabled ||
        !done_init ||
        !g_layer ||
        layerID != g_layer ||
        !projectionID ||
        !isfinite(s_icon_width) ||
        s_icon_width <= 0.0f ||
        check2 != xplm_Menu_Checked)
  {
    return;
  }

  /* Like native map symbols, size in UI units rather than ground metres.
     The SDK reports map units per UI unit each draw, including map zoom. */
  float icon_width = s_icon_width; /* safe geographic fallback */
  if (isfinite(mapUnitsPerUserInterfaceUnit) &&
      mapUnitsPerUserInterfaceUnit > 0.0f)
  {
      const float screen_width = 40.0f * mapUnitsPerUserInterfaceUnit;
      if (isfinite(screen_width) && screen_width > 0.0f)
          icon_width = screen_width;
  }

  active_route_t  * a = active_routes;
	float             x,
                    y;

  while (a != NULL)
  {
    if (!a->route ||
        (int)a->route->ship_kind < 0 ||
        a->route->ship_kind >= ship_kind_count ||
        !isfinite(a->loc.lat) ||
        !isfinite(a->loc.lon) ||
        fabs(a->loc.lat) > 90.0 ||
        fabs(a->loc.lon) > 180.0)
    {
        a = a->next;
        continue;
    }

    XPLMMapProject(
        projectionID,
        a->loc.lat, a->loc.lon, &x, &y);

    if (!isfinite(x) || !isfinite(y))
    {
        a = a->next;
        continue;
    }


    int cell_s, cell_t;
    if (!st_vessel_map_cell(a, &cell_s, &cell_t))
    {
        a = a->next;
        continue;
    }

    /* The glyph's bow points up. Apply vessel heading and the projection's
       local true-north offset, keeping the existing map-relative orientation. */
    float heading = a->drawinfo.heading;
    float north = XPLMMapGetNorthHeading(projectionID, x, y);
    if (!isfinite(heading) || !isfinite(north))
    {
        a = a->next;
        continue;
    }
    float rotation = fmodf(fmodf(heading, 360.0f) + fmodf(north, 360.0f), 360.0f);
    if (rotation < 0.0f) rotation += 360.0f;

    XPLMDrawMapIconFromSheet(layerID, st_map_sheet_path,
                            cell_s, cell_t,
                            ST_MAP_SHEET_COLS, ST_MAP_SHEET_ROWS,
                            x, y,
                            xplm_MapOrientation_Map,
                            rotation, icon_width);
    a = a->next;
  }
}

//---------
// function nst0022 2.1
//---------

void draw_marking_labels( XPLMMapLayerID        layerID,
                          const float         * inMapBoundsLeftTopRightBottom,
                          float                 zoomRatio,
                          float                 mapUnitsPerUserInterfaceUnit,
                          XPLMMapStyle          mapStyle,
                          XPLMMapProjectionID   projectionID,
                          void                * inRefcon)
{

    if (!plugin_enabled ||
        !done_init ||
        !g_layer ||
        layerID != g_layer ||
        !projectionID ||
        check3 != xplm_Menu_Checked)
  {
    return;
  }

  // do not label, when zoomed too far out, everything will run together in a big, illegible mess
	if (zoomRatio >= 18)
	{
    active_route_t  * a       = active_routes;
		float             x,
                      y;
		const double      offset_x  = -0.0025;


    while (a != NULL)
    {
        if (!a->route ||
            !a->route->name ||
            !isfinite(a->loc.lat) ||
            !isfinite(a->loc.lon) ||
            fabs(a->loc.lat + offset_x) > 90.0 ||
            fabs(a->loc.lon) > 180.0)
        {
            a = a->next;
            continue;
        }

        XPLMMapProject(
            projectionID,
            a->loc.lat + offset_x,
            a->loc.lon, &x, &y);

        if (!isfinite(x) || !isfinite(y))
        {
            a = a->next;
            continue;
        }


      /* Stage 54E.7g.1: individual vessel and route label. */
      char vessel_label[1024];

      const char *route_name = a->route->name;
      const char *map_label = route_name;

      if (!route_name[0])
          route_name = "Unnamed route";

      map_label = route_name;

      if (a->vessel && a->vessel->name[0])
      {
          if (strcmp(a->vessel->name, route_name) == 0)
          {
              map_label = a->vessel->name;
          }
          else
          {
              int n = snprintf(
                  vessel_label,
                  sizeof(vessel_label),
                  "%s - %s",
                  a->vessel->name,
                  route_name);

              if (n >= 0 &&
                  (size_t)n < sizeof(vessel_label))
              {
                  map_label = vessel_label;
              }
              else
              {
                  map_label = a->vessel->name;
              }
          }
      }

      XPLMDrawMapLabel( layerID,
                        map_label,
                        x,
                        y,
                        xplm_MapOrientation_Map,
                        0);
      a = a->next;
    }
	}
}

