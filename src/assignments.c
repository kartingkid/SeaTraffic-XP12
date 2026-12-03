/*
 * SeaTraffic - Individual vessel assignments
 * Stage 56A
 *
 * Configuration is read-only.
 * SeaTraffic Studio manages assignment records.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>

#include "XPLMUtilities.h"
#include "XPLMScenery.h"

#include "seatraffic.h"
#include "vessels.h"
#include "assignments.h"


typedef struct
{
    char route_id[ST_ROUTE_ID_SIZE];
    char ship_id[64];
    int enabled;

} st_assignment_t;


static st_assignment_t *records = NULL;
static size_t record_count = 0;
static size_t record_capacity = 0;


/* Release assignment storage. */

void assignments_cleanup(void)
{
    free(records);

    records = NULL;
    record_count = 0;
    record_capacity = 0;
}


size_t assignments_count(void)
{
    return record_count;
}


int assignments_get(
    size_t index,
    const char **route_id,
    const char **ship_id,
    int *enabled)
{
    if (index >= record_count)
        return 0;

    if (route_id)
        *route_id = records[index].route_id;

    if (ship_id)
        *ship_id = records[index].ship_id;

    if (enabled)
        *enabled = records[index].enabled;

    return 1;
}


/* Remove surrounding whitespace. */

static char *assignment_trim(char *value)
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


/* Validate and normalise a database UUID. */

static int assignment_database_id(char *value)
{
    size_t i;
    int nonzero = 0;

    if (strlen(value) != ST_DATABASE_ID_SIZE - 1)
        return 0;

    for (i = 0; i < ST_DATABASE_ID_SIZE - 1; i++)
    {
        unsigned char ch =
            (unsigned char)value[i];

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

            value[i] = (char)tolower(ch);
        }
    }

    return nonzero;
}


/* Validate permanent route identifier syntax. */

static int assignment_route_id(const char *value)
{
    size_t i;

    if (strlen(value) != ST_ROUTE_ID_SIZE - 1)
        return 0;

    if (value[0] != 'R' || value[1] != 'T')
        return 0;

    for (i = 2; i < ST_ROUTE_ID_SIZE - 1; i++)
    {
        if (value[i] < '0' || value[i] > '9')
            return 0;
    }

    return strcmp(value, "RT000000") != 0;
}


/* Validate vessel catalogue identifier syntax. */

static int assignment_ship_id(const char *value)
{
    const unsigned char *p;

    if (!*value || strlen(value) >= 64)
        return 0;

    for (p = (const unsigned char *)value; *p; p++)
    {
        if (!((*p >= 'A' && *p <= 'Z') ||
              (*p >= 'a' && *p <= 'z') ||
              (*p >= '0' && *p <= '9') ||
              *p == '_' || *p == '-'))
            return 0;
    }

    return 1;
}


/*
 * Split exactly four CSV fields.
 *
 * All fields contain identifiers or a boolean.
 * Quoted CSV fields are not required or supported.
 */

static int assignment_split(
    char *line,
    char *fields[4])
{
    size_t i;

    for (i = 0; i < 4; i++)
    {
        char *comma = strchr(line, ',');

        if (i < 3)
        {
            if (!comma)
                return 0;

            *comma = '\0';
        }
        else if (comma)
        {
            return 0;
        }

        fields[i] = assignment_trim(line);

        if (!*fields[i])
            return 0;

        if (i < 3)
            line = comma + 1;
    }

    return 1;
}


/* Report a configuration problem. */

static void assignment_warning(
    size_t line,
    const char *reason)
{
    char message[512];

    snprintf(
        message,
        sizeof(message),
        "SeaTraffic: Assignments: line %zu: %s\n",
        line,
        reason
    );

    XPLMDebugString(message);
}


/* Detect repeated route/vessel relationships. */

static int assignment_duplicate(
    const char *route_id,
    const char *ship_id)
{
    size_t i;

    for (i = 0; i < record_count; i++)
    {
        if (!strcmp(records[i].route_id, route_id) &&
            !strcmp(records[i].ship_id, ship_id))
        {
            return 1;
        }
    }

    return 0;
}


/* Allocate and store an assignment record. */

static int assignment_append(
    const char *route_id,
    const char *ship_id,
    int enabled)
{
    st_assignment_t *record;

    if (record_count >= ST_ASSIGNMENT_MAX)
        return 0;

    if (record_count == record_capacity)
    {
        size_t capacity =
            record_capacity
                ? record_capacity * 2
                : 64;

        st_assignment_t *new_records;

        if (capacity > ST_ASSIGNMENT_MAX)
            capacity = ST_ASSIGNMENT_MAX;

        new_records = realloc(
            records,
            capacity * sizeof(*records)
        );

        if (!new_records)
            return 0;

        records = new_records;
        record_capacity = capacity;
    }

    record = &records[record_count];

    memset(record, 0, sizeof(*record));

    memcpy(
        record->route_id,
        route_id,
        strlen(route_id) + 1
    );

    memcpy(
        record->ship_id,
        ship_id,
        strlen(ship_id) + 1
    );

    record->enabled = enabled;

    record_count++;

    return 1;
}


/* Read the optional assignment configuration. */

void assignments_init(const char *resource_path)
{
    char path[4096];
    char line[2048];
    char message[512];

    FILE *file;

    size_t line_number = 0;
    size_t other_database = 0;
    size_t invalid = 0;
    size_t disabled = 0;

    int header_seen = 0;
    int length;

    assignments_cleanup();

    if (!routes_database_identified())
    {
        XPLMDebugString(
            "SeaTraffic: Assignments: legacy route "
            "database; automatic selection retained\n"
        );

        return;
    }

    if (!resource_path || !*resource_path)
        return;

    length = snprintf(
        path,
        sizeof(path),
        "%s%sroute_assignments.csv",
        resource_path,
        resource_path[strlen(resource_path) - 1] == '/'
            ? ""
            : "/"
    );

    if (length < 0 ||
        (size_t)length >= sizeof(path))
    {
        XPLMDebugString(
            "SeaTraffic: Assignments: "
            "configuration path too long\n"
        );

        return;
    }

    file = fopen(path, "r");

    if (!file)
    {
        if (errno == ENOENT)
        {
            XPLMDebugString(
                "SeaTraffic: Assignments: "
                "no configuration file; "
                "automatic selection retained\n"
            );
        }
        else
        {
            XPLMDebugString(
                "SeaTraffic: Assignments: "
                "unable to open configuration file\n"
            );
        }

        return;
    }

    while (fgets(line, sizeof(line), file))
    {
        char *value = line;
        char *fields[4];

        const st_vessel_t *vessel;

        int enabled;

        line_number++;

        /*
         * Reject oversized records rather than
         * interpreting fragments as new records.
         */

        if (!strchr(line, '\n') && !feof(file))
        {
            int ch;

            while ((ch = fgetc(file)) != '\n' &&
                   ch != EOF)
            {
            }

            assignment_warning(
                line_number,
                "record too long"
            );

            invalid++;
            continue;
        }

        /* Accept an optional UTF-8 BOM. */

        if (line_number == 1 &&
            strlen(value) >= 3 &&
            (unsigned char)value[0] == 0xef &&
            (unsigned char)value[1] == 0xbb &&
            (unsigned char)value[2] == 0xbf)
        {
            value += 3;
        }

        value = assignment_trim(value);

        if (!*value || *value == '#')
            continue;

        if (!assignment_split(value, fields))
        {
            assignment_warning(
                line_number,
                "expected four CSV fields"
            );

            invalid++;
            continue;
        }

        /* Require the defined CSV header. */

        if (!header_seen)
        {
            if (strcmp(fields[0], "database_id") ||
                strcmp(fields[1], "route_id") ||
                strcmp(fields[2], "ship_id") ||
                strcmp(fields[3], "enabled"))
            {
                assignment_warning(
                    line_number,
                    "invalid CSV header"
                );

                goto failed;
            }

            header_seen = 1;
            continue;
        }

        if (!assignment_database_id(fields[0]) ||
            !assignment_route_id(fields[1]) ||
            !assignment_ship_id(fields[2]))
        {
            assignment_warning(
                line_number,
                "invalid identifier"
            );

            invalid++;
            continue;
        }

        if (!strcmp(fields[3], "1"))
            enabled = 1;
        else if (!strcmp(fields[3], "0"))
            enabled = 0;
        else
        {
            assignment_warning(
                line_number,
                "enabled must be 0 or 1"
            );

            invalid++;
            continue;
        }

        /*
         * Assignments for other databases are valid
         * but not applicable to this session.
         */

        if (strcmp(
                fields[0],
                routes_database_id()))
        {
            other_database++;
            continue;
        }

        if (!routes_find_by_id(fields[1]))
        {
            assignment_warning(
                line_number,
                "unknown route ID"
            );

            invalid++;
            continue;
        }

        vessel = vessels_find(fields[2]);

        if (!vessel)
        {
            assignment_warning(
                line_number,
                "unknown vessel ID; explicit "
                "assignment retained"
            );
        }

        if (assignment_duplicate(
                fields[1],
                fields[2]))
        {
            assignment_warning(
                line_number,
                "duplicate route/vessel assignment"
            );

            invalid++;
            continue;
        }

        /*
         * Preserve the configured assignment flag.
         *
         * Vessel existence, catalogue enablement
         * and model availability are evaluated
         * separately during eligibility checks.
         */

        if (!assignment_append(
                fields[1],
                fields[2],
                enabled))
        {
            assignment_warning(
                line_number,
                "assignment storage limit "
                "or allocation failure"
            );

            goto failed;
        }

        if (!enabled)
            disabled++;
    }

    if (ferror(file))
    {
        XPLMDebugString(
            "SeaTraffic: Assignments: "
            "configuration read error\n"
        );

        goto failed;
    }

    if (!header_seen)
    {
        XPLMDebugString(
            "SeaTraffic: Assignments: "
            "missing CSV header\n"
        );

        goto failed;
    }

    fclose(file);

    snprintf(
        message,
        sizeof(message),
        "SeaTraffic: Assignments: "
        "%zu stored, %zu enabled, "
        "%zu disabled, %zu other database, "
        "%zu invalid\n",
        record_count,
        record_count - disabled,
        disabled,
        other_database,
        invalid
    );

    XPLMDebugString(message);

    return;

failed:

    fclose(file);

    assignments_cleanup();

    XPLMDebugString(
        "SeaTraffic: Assignments: "
        "configuration discarded; "
        "automatic selection retained\n"
    );
}


/*
 * Determine whether a route has explicit assignments.
 *
 * Disabled and unavailable assignments still establish
 * an explicit route relationship.
 */

int assignments_has_route(const char *route_id)
{
    size_t i;

    if (!route_id || !*route_id)
        return 0;

    for (i = 0; i < record_count; i++)
    {
        if (!strcmp(records[i].route_id, route_id))
            return 1;
    }

    return 0;
}


/*
 * Resolve an assignment to an eligible vessel.
 *
 * Explicit assignments are not restricted by
 * the original route category.
 */

static const st_vessel_t *assignment_eligible(
    const st_assignment_t *record)
{
    const st_vessel_t *vessel;

    if (!record || !record->enabled)
        return NULL;

    vessel = vessels_find(record->ship_id);

    if (!vessel)
        return NULL;

    if (!vessel->enabled)
        return NULL;

    if (!vessel->object_ref)
        return NULL;

    return vessel;
}


/* Count eligible vessels assigned to a route. */

size_t assignments_available_count(
    const char *route_id)
{
    size_t i;
    size_t available = 0;

    if (!route_id || !*route_id)
        return 0;

    for (i = 0; i < record_count; i++)
    {
        if (strcmp(records[i].route_id, route_id))
            continue;

        if (assignment_eligible(&records[i]))
            available++;
    }

    return available;
}


/* Retrieve an eligible vessel by pool index. */

const st_vessel_t *assignments_available_get(
    const char *route_id,
    size_t index)
{
    size_t i;

    if (!route_id || !*route_id)
        return NULL;

    for (i = 0; i < record_count; i++)
    {
        const st_vessel_t *vessel;

        if (strcmp(records[i].route_id, route_id))
            continue;

        vessel = assignment_eligible(&records[i]);

        if (!vessel)
            continue;

        if (index == 0)
            return vessel;

        index--;
    }

    return NULL;
}


/*
 * Select one eligible vessel from the assigned pool.
 *
 * Multiple simultaneous vessels will use indexed
 * access in a later development stage.
 */

const st_vessel_t *assignments_select_model(
    const char *route_id)
{
    size_t available;
    size_t index;

    available = assignments_available_count(route_id);

    if (!available)
        return NULL;

    if (available == 1)
        return assignments_available_get(route_id, 0);

    index = (size_t)rand() % available;

    return assignments_available_get(route_id, index);
}


/*
 * Validate assignments after vessel model loading.
 *
 * This function reports configuration status without
 * altering the stored assignment records.
 */

void assignments_validate_models(void)
{
    size_t i;

    size_t available = 0;
    size_t assignment_disabled = 0;
    size_t vessel_missing = 0;
    size_t vessel_disabled = 0;
    size_t model_unavailable = 0;

    char message[512];

    for (i = 0; i < record_count; i++)
    {
        const st_assignment_t *record = &records[i];
        const st_vessel_t *vessel;

        const char *reason = NULL;

        if (!record->enabled)
        {
            assignment_disabled++;
            continue;
        }

        vessel = vessels_find(record->ship_id);

        if (!vessel)
        {
            vessel_missing++;
            reason = "vessel missing";
        }
        else if (!vessel->enabled)
        {
            vessel_disabled++;
            reason = "vessel disabled";
        }
        else if (!vessel->object_ref)
        {
            model_unavailable++;
            reason = "model unavailable";
        }
        else
        {
            available++;
        }

        if (reason)
        {
            snprintf(
                message,
                sizeof(message),
                "SeaTraffic: Assignments: "
                "%s | %s | %s\n",
                record->route_id,
                record->ship_id,
                reason
            );

            XPLMDebugString(message);
        }
    }

    snprintf(
        message,
        sizeof(message),
        "SeaTraffic: Assignment eligibility: "
        "%zu available, "
        "%zu assignment disabled, "
        "%zu vessel missing, "
        "%zu vessel disabled, "
        "%zu model unavailable\n",
        available,
        assignment_disabled,
        vessel_missing,
        vessel_disabled,
        model_unavailable
    );

    XPLMDebugString(message);
}
