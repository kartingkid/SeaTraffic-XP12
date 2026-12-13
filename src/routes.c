/*
 * SeaTraffic
 *
 * (c) Jonathan Harris 2012
 *
 */

#include "seatraffic.h"

/* Globals */
static route_list_t *routes[180][360];	/* array of link lists of routes by tile */


/* Owns each allocated route exactly once. */
typedef struct owned_route_t
{
    route_t *route;
    struct owned_route_t *next;
} owned_route_t;

static owned_route_t *owned_routes = NULL;

/*
 * Stage 55.1d.2:
 * Metadata for the currently loaded route database.
 *
 * Empty database_id identifies a legacy database.
 */
static char database_id[ST_DATABASE_ID_SIZE] = {0};
static char database_name[ST_DATABASE_NAME_SIZE] = {0};

/* Stage 55.1d.3: persistent allocation metadata. */
static unsigned int next_route_id = 0;


/* prototypes */
static int addroutetotile(route_t *route);



/*
 * Stage 55.1:
 * Validate permanent route identifiers.
 *
 * RT000000 is reserved and must not be allocated.
 */
static int valid_route_id(const char *value)
{
    size_t i;

    if (!value || strlen(value) != ST_ROUTE_ID_SIZE - 1)
        return 0;

    if (value[0] != 'R' || value[1] != 'T')
        return 0;

    for (i = 2; i < ST_ROUTE_ID_SIZE - 1; i++)
    {
        if (value[i] < '0' || value[i] > '9')
            return 0;
    }

    if (!strcmp(value, "RT000000"))
        return 0;

    return 1;
}


/*
 * Find a route using its permanent identifier.
 *
 * Legacy routes have an empty identifier and are
 * deliberately excluded from identifier lookup.
 */
route_t *routes_find_by_id(const char *route_id)
{
    owned_route_t *owned;

    if (!valid_route_id(route_id))
        return NULL;

    for (owned = owned_routes; owned; owned = owned->next)
    {
        if (owned->route &&
            !strcmp(owned->route->route_id, route_id))
        {
            return owned->route;
        }
    }

    return NULL;
}


/*
 * Report permanent and legacy route counts.
 */
static void report_route_identifiers(void)
{
    owned_route_t *owned;

    size_t identified = 0;
    size_t legacy = 0;

    char message[256];

    for (owned = owned_routes; owned; owned = owned->next)
    {
        if (!owned->route)
            continue;

        if (owned->route->route_id[0])
            identified++;
        else
            legacy++;
    }

    snprintf(
        message,
        sizeof(message),
        "SeaTraffic: Routes: %zu loaded, "
        "%zu permanent IDs, %zu legacy routes.\n",
        identified + legacy,
        identified,
        legacy
    );

    XPLMDebugString(message);
}



/*
 * Validate canonical UUID text.
 *
 * Format: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
 *
 * UUIDs are stored in lowercase.
 * The all-zero UUID is reserved.
 */
static int valid_database_id(const char *value)
{
    size_t i;
    int nonzero = 0;

    if (!value ||
        strlen(value) != ST_DATABASE_ID_SIZE - 1)
        return 0;

    for (i = 0; i < ST_DATABASE_ID_SIZE - 1; i++)
    {
        unsigned char ch = (unsigned char)value[i];

        if (i == 8 || i == 13 ||
            i == 18 || i == 23)
        {
            if (ch != '-')
                return 0;
        }
        else
        {
            if (!((ch >= '0' && ch <= '9') ||
                  (ch >= 'a' && ch <= 'f') ||
                  (ch >= 'A' && ch <= 'F')))
                return 0;

            if (ch != '0')
                nonzero = 1;
        }
    }

    return nonzero;
}


const char *routes_database_id(void)
{
    return database_id;
}


const char *routes_database_name(void)
{
    return database_name;
}


int routes_database_identified(void)
{
    return database_id[0] != '\0';
}


/*
 * Remove leading and trailing whitespace
 * from metadata values.
 */
static char *trim_route_metadata(char *value)
{
    char *end;

    while (isspace((unsigned char)*value))
        value++;

    end = value + strlen(value);

    while (end > value &&
           isspace((unsigned char)end[-1]))
    {
        *--end = '\0';
    }

    return value;
}


/*
 * Database names may contain UTF-8 text,
 * but must not contain control characters.
 */
static int valid_database_name(const char *value)
{
    const unsigned char *p;

    if (!value || !*value ||
        strlen(value) >= ST_DATABASE_NAME_SIZE)
        return 0;

    for (p = (const unsigned char *)value; *p; p++)
    {
        if (*p < 32 || *p == 127)
            return 0;
    }

    return 1;
}


static void report_database_identity(void)
{
    char message[512];

    if (routes_database_identified())
    {
        snprintf(
            message,
            sizeof(message),
            "SeaTraffic: Database: %s | %s\n",
            database_id,
            database_name[0]
                ? database_name
                : "Unnamed database"
        );
    }
    else
    {
        snprintf(
            message,
            sizeof(message),
            "SeaTraffic: Database: legacy "
            "(no permanent database ID)\n"
        );
    }

    XPLMDebugString(message);
}



/*
 * Parse the allocation counter without accepting
 * signs, decimal points or trailing characters.
 *
 * Zero indicates invalid or absent metadata.
 */
static unsigned int parse_next_route_id(
    const char *value)
{
    unsigned int result = 0;

    if (!value || !*value)
        return 0;

    while (*value)
    {
        unsigned int digit;

        if (*value < '0' || *value > '9')
            return 0;

        digit = (unsigned int)(*value - '0');

        if (result >
            (ST_ROUTE_ID_EXHAUSTED - digit) / 10U)
            return 0;

        result = result * 10U + digit;

        value++;
    }

    if (!result || result > ST_ROUTE_ID_EXHAUSTED)
        return 0;

    return result;
}


unsigned int routes_next_route_id(void)
{
    return next_route_id;
}


/*
 * Find the highest currently allocated route ID.
 *
 * Deleted IDs are protected by the persistent
 * allocation counter maintained by Studio.
 */
static unsigned int highest_route_id(void)
{
    owned_route_t *owned;
    unsigned int highest = 0;

    for (owned = owned_routes;
         owned;
         owned = owned->next)
    {
        unsigned int number;

        if (!owned->route ||
            !valid_route_id(owned->route->route_id))
            continue;

        number = parse_next_route_id(
            owned->route->route_id + 2
        );

        if (number > highest)
            highest = number;
    }

    return highest;
}


/*
 * Validate the counter against the loaded routes.
 */
static int validate_route_allocation(char *err)
{
    unsigned int highest;

    if (!next_route_id)
        return 1;

    if (!routes_database_identified())
    {
        sprintf(
            err,
            "next_route_id requires database_id"
        );

        return 0;
    }

    highest = highest_route_id();

    if (next_route_id <= highest)
    {
        sprintf(
            err,
            "next_route_id must exceed RT%06u",
            highest
        );

        return 0;
    }

    return 1;
}


static void report_route_allocation(void)
{
    char message[256];

    if (!next_route_id)
    {
        snprintf(
            message,
            sizeof(message),
            "SeaTraffic: Route allocation: "
            "no persistent counter\n"
        );
    }
    else if (
        next_route_id == ST_ROUTE_ID_EXHAUSTED)
    {
        snprintf(
            message,
            sizeof(message),
            "SeaTraffic: Route allocation: "
            "identifier range exhausted\n"
        );
    }
    else
    {
        snprintf(
            message,
            sizeof(message),
            "SeaTraffic: Route allocation: "
            "highest RT%06u, next RT%06u\n",
            highest_route_id(),
            next_route_id
        );
    }

    XPLMDebugString(message);
}


int readroutes(char *mypath, char *err)
{
    char buffer[PATH_MAX], *c;
    FILE *h;
    int lineno=0;
    route_t *currentroute=NULL;

    database_id[0] = '\0';
    database_name[0] = '\0';
    next_route_id = 0;

    strcpy(buffer, mypath);
    strcat(buffer, "routes.txt");
    if (!(h=fopen(buffer, "r")))
    {
        strcpy(err, "Can't open routes.txt");
        return 0;
    }
    if (!(c=fgets(buffer, PATH_MAX, h)))
    {
        fclose(h);
        strcpy(err, "Can't read routes.txt");
        return 0;
    }
    if (!strncmp(c, "\xef\xbb\xbf", 3)) { c+=3; }	/* skip Unicode BOM */
    while (c)
    {
        lineno++;
        while (isspace(*c)) { c++; }	/* ltrim */
        if (*c == '#')
        {
            /*
             * Stage 55.1:
             * Ordinary comments remain ignored.
             *
             * Recognised metadata:
             * # route_id=RT000001
             */

            char *metadata = c + 1;

            while (isspace((unsigned char)*metadata))
                metadata++;

            if (!strncmp(metadata, "database_id=", 12))
            {
                char *value =
                    trim_route_metadata(metadata + 12);

                size_t i;

                if (owned_routes || currentroute)
                {
                    sprintf(
                        err,
                        "Misplaced database_id at line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                if (database_id[0])
                {
                    sprintf(
                        err,
                        "Repeated database_id at line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                if (!valid_database_id(value))
                {
                    sprintf(
                        err,
                        "Invalid database_id at line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                for (i = 0;
                     i < ST_DATABASE_ID_SIZE - 1;
                     i++)
                {
                    database_id[i] =
                        (char)tolower(
                            (unsigned char)value[i]
                        );
                }

                database_id[ST_DATABASE_ID_SIZE - 1] =
                    '\0';
            }
            else if (!strncmp(
                         metadata,
                         "database_name=",
                         14))
            {
                char *value =
                    trim_route_metadata(metadata + 14);

                if (owned_routes || currentroute)
                {
                    sprintf(
                        err,
                        "Misplaced database_name at line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                if (database_name[0])
                {
                    sprintf(
                        err,
                        "Repeated database_name at line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                if (!valid_database_name(value))
                {
                    sprintf(
                        err,
                        "Invalid database_name at line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                memcpy(
                    database_name,
                    value,
                    strlen(value) + 1
                );
            }
            else if (!strncmp(
                         metadata,
                         "next_route_id=",
                         14))
            {
                char *value =
                    trim_route_metadata(metadata + 14);

                unsigned int number;

                if (owned_routes || currentroute)
                {
                    sprintf(
                        err,
                        "Misplaced next_route_id at line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                if (next_route_id)
                {
                    sprintf(
                        err,
                        "Repeated next_route_id at line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                number = parse_next_route_id(value);

                if (!number)
                {
                    sprintf(
                        err,
                        "Invalid next_route_id at line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                next_route_id = number;
            }
            else if (!strncmp(metadata, "route_id=", 9))
            {
                char *value = metadata + 9;
                char *end;

                while (isspace((unsigned char)*value))
                    value++;

                end = value + strlen(value);

                while (end > value &&
                       isspace((unsigned char)end[-1]))
                {
                    *--end = '\0';
                }

                /*
                 * Metadata belongs immediately after
                 * the route header, before waypoints.
                 */
                if (!currentroute || currentroute->pathlen)
                {
                    sprintf(
                        err,
                        "Misplaced route_id at routes.txt line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                if (!valid_route_id(value))
                {
                    sprintf(
                        err,
                        "Invalid route_id at routes.txt line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                if (currentroute->route_id[0])
                {
                    sprintf(
                        err,
                        "Repeated route_id at routes.txt line %d",
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                if (routes_find_by_id(value))
                {
                    sprintf(
                        err,
                        "Duplicate route_id %.8s at line %d",
                        value,
                        lineno
                    );

                    fclose(h);
                    return 0;
                }

                memcpy(
                    currentroute->route_id,
                    value,
                    ST_ROUTE_ID_SIZE
                );
            }
        }
        else if (!*c)			/* Blank line = end of record */
        {
            if (currentroute)
            {
                if (currentroute->pathlen >= 2)
                {
                    if (!addroutetotile(currentroute))
                    {
                        strcpy(err, "Out of memory");
                        return 0;
                    }
                }
                else
                {
                    sprintf(err, "Route requires at least 2 waypoints at routes.txt line %d", lineno);
                    return 0;
                }
                currentroute=NULL;
            }
        }
        else if (currentroute)		/* New point on path of existing route */
        {
            if (!(currentroute->path=realloc(currentroute->path, (currentroute->pathlen+1)*sizeof(loc_t))))
            {
                strcpy(err, "Out of memory");
                return 0;
            }
            if (sscanf(c, "%f %f", &(currentroute->path[currentroute->pathlen].lat), &(currentroute->path[currentroute->pathlen].lon)) != 2)
            {
                sprintf(err, "Invalid location at routes.txt line %d", lineno);
                return 0;
            }
            currentroute->pathlen++;
        }
        else				/* New route */
        {
            int i;
            char *name=c;
            while ((*name) && !isspace(*name)) { name++; }	/* split line into shiptype and name */
            while ((*name) && isspace(*name)) { *(name++)=0; }	/* split line into shiptype and name */

            currentroute = calloc(1, sizeof(route_t));

            if (!currentroute)
            {
                strcpy(err, "Out of memory");
                fclose(h);
                return 0;
            }

            /* Register ownership immediately, including partial routes. */
            owned_route_t *owned = malloc(sizeof(*owned));

            if (!owned)
            {
                free(currentroute);
                currentroute = NULL;
                strcpy(err, "Out of memory");
                fclose(h);
                return 0;
            }

            owned->route = currentroute;
            owned->next = owned_routes;
            owned_routes = owned;

            for (i=0; i<ship_kind_count; i++)
            {
                if (!strcmp(c, ships[i].token))
                {
                    currentroute->ship_kind=i;
                    break;
                }
            }
            if (i==ship_kind_count)
            {
                sprintf(err, "Unrecognised ship type \"%s\" at routes.txt line %d", c, lineno);
                return 0;
            }
            // nst0022 2.1 activated begin
            c=name+strlen(name)-1;				/* name is utf-8 encoded, which X-Plane can render */
            while ((c>=name) && isspace(*c)) { *(c--)=0; };	/* rtrim */
            currentroute->name=strdup(name);
            // nst0022 2.1 activated end
        }
        c=fgets(buffer, PATH_MAX, h);
    }

    if (currentroute)			/* last one */
    {
        if (currentroute->pathlen >= 2)
        {
            if (!addroutetotile(currentroute))
            {
                strcpy(err, "Out of memory");
                return 0;
            }
        }
        else
        {
            sprintf(err, "Route requires at least 2 waypoints at routes.txt line %d", lineno);
            return 0;
        }
    }

    fclose(h);

    if (!validate_route_allocation(err))
        return 0;

    report_database_identity();
    report_route_identifiers();
    report_route_allocation();

    return 1;
}


/* Add a route to the tile list */
static int addroutetotile(route_t *route)
{
    int i;
    for (i=0; i<route->pathlen; i++)
    {
        route_list_t **route_list;
        int south, west;
        south=(int)floor(route->path[i].lat);
        west=(int)floor(route->path[i].lon);
        if (south < -90 || south > 89 || west < -180 || west > 179) continue;
        route_list=&routes[south+90][west+180];

        if (!*route_list || (*route_list)->route!=route)	/* We add from front so only need to check first route */
        {
            if (!route_list_add(route_list, route)) { return 0; }
        }
    }
    return 1;
}


route_list_t *getroutesbytile(int south, int west)
{
    if (south < -90 || south > 89 || west < -180 || west > 179) return NULL;
    return routes[south+90][west+180];
}


void routes_cleanup(void)
{
    int south, west;

    /* First free tile-list nodes, not their route pointers. */
    for (south = 0; south < 180; south++)
    {
        for (west = 0; west < 360; west++)
        {
            route_list_free(&routes[south][west]);
        }
    }

    /* Then free each owned route exactly once. */
    while (owned_routes)
    {
        owned_route_t *next = owned_routes->next;
        route_t *route = owned_routes->route;

        if (route)
        {
            free(route->path);
            free(route->name);
            free(route);
        }

        free(owned_routes);
        owned_routes = next;
    }

    database_id[0] = '\0';
    database_name[0] = '\0';
    next_route_id = 0;

    XPLMDebugString("SeaTraffic: Route cleanup complete\n");
}


/**********************************************************************
 Linked list manipulation
 **********************************************************************/

/* Allocates and adds to front of list */
route_list_t *route_list_add(route_list_t **route_list, route_t *route)
{
    route_list_t *newroute;
    if (!(newroute=malloc(sizeof(route_list_t)))) { return 0; }
    newroute->route=route;
    newroute->next=*route_list;
    *route_list=newroute;
    return *route_list;
}


route_list_t *route_list_get_byroute(route_list_t *route_list, route_t *route)
{
    while (route_list!=NULL)
    {
        if (route_list->route==route) { return route_list; }
        route_list=route_list->next;
    }
    return NULL;
}


/* Return nth item in list. Assumes that there are n items in list */
route_t *route_list_pop(route_list_t **route_list, int n)
{
    route_list_t **lastptr, *this;
    route_t *route;

    if (!route_list || n < 0)
        return NULL;

    lastptr = route_list;

    while (n > 0 && *lastptr != NULL) {
        lastptr = &(*lastptr)->next;
        n--;
    }

    if (*lastptr == NULL)
        return NULL;

    this = *lastptr;
    route = this->route;
    *lastptr = this->next;

    free(this);
    return route;
}


int route_list_length(route_list_t *route_list)
{
    int i=0;
    while (route_list!=NULL)
    {
        i++;
        route_list=route_list->next;
    }
    return i;
}


/* Free entire list */
void route_list_free(route_list_t **route_list)
{
    route_list_t *next;
    while (*route_list)
    {
        next=(*route_list)->next;
        if (* route_list) // nst0022 2.1
        {
          free(* route_list);
        }
        *route_list=next;
    }
}


/* Allocates and adds to front of list */
active_route_t *active_route_add(active_route_t **active_routes)
{
    active_route_t *newroute;

    if (!active_routes)
        return NULL;

    newroute = calloc(1, sizeof(active_route_t));

    if (!newroute)
        return NULL;

    newroute->next = *active_routes;
    *active_routes = newroute;

    return newroute;
}


active_route_t *active_route_get(active_route_t *active_routes, int n)
{
    if (n < 0)
        return NULL;

    while (n > 0 && active_routes != NULL)
    {
        active_routes = active_routes->next;
        n--;
    }

    return active_routes;
}


active_route_t *active_route_get_byroute(active_route_t *active_routes, route_t *route)
{
    while (active_routes!=NULL)
    {
        if (active_routes->route==route) { return active_routes; }
        active_routes=active_routes->next;
    }
    return NULL;
}


int active_route_free_slot(active_route_t *head, route_t *route, int count)
{
    for (int slot=0; slot<count; ++slot) {
        active_route_t *a=head;
        while (a && (a->route!=route || a->schedule_slot!=slot)) a=a->next;
        if (!a) return slot;
    }
    return -1;
}

void active_route_pop(active_route_t **active_routes, int n)
{
    active_route_t **lastptr, *this;

    if (!active_routes || n < 0)
        return;

    lastptr = active_routes;

    while (n > 0 && *lastptr != NULL) {
        lastptr = &(*lastptr)->next;
        n--;
    }

    if (*lastptr == NULL)
        return;

    this = *lastptr;
    *lastptr = this->next;

    if (this->instance_ref_ship)
        XPLMDestroyInstance(this->instance_ref_ship);

    if (this->instance_ref_wake)
        XPLMDestroyInstance(this->instance_ref_wake);

    if (this->ref_probe)
        XPLMDestroyProbe(this->ref_probe);

    /* Stage 57A: release cumulative journey distances. */
    free(this->journey_distances_m);

    free(this);
}


int active_route_length(active_route_t *active_routes)
{
    int i=0;
    while (active_routes!=NULL)
    {
        i++;
        active_routes=active_routes->next;
    }
    return i;
}

// nst0022 2.3
///* Callback for active_route_sort */
//static int sortactive(const void *a, const void *b)
//{
//    const active_route_t *const *ra = a, *const *rb = b;
//    return strcmp((*ra)->object_name, (*rb)->object_name);
//}
//
//
///* Sort active routes by object name to minimise texture swaps when drawing.
// * Rather than actually shuffling the routes around in memory we just sort an array of pointers and then go back
// * and fix up the linked list. */
//void active_route_sort(active_route_t **active_routes, int active_n)
//{
//    int i;
//    active_route_t *table[ACTIVE_MAX], *active_route;
//
//    if (active_n <= 2) return;		/* Nothing useful to do */
//
//    for (i = 0, active_route = *active_routes; active_route; active_route = active_route->next)
//        table[i++] = active_route;
//    qsort(table, active_n, sizeof(active_route), sortactive);
//    *active_routes = table[0];  // nst0022 this does not look good, table is defined on the stack, but passed to the caller
//    for (i = 0; i < active_n; i++)
//        table[i]->next = i < active_n-1 ? table[i+1] : NULL;
//}
