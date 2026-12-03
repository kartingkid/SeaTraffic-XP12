#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <math.h>

#include "XPLMUtilities.h"
#include "XPLMScenery.h"

#include "seatraffic.h"
#include "route_terminals.h"


#define TERMINAL_FIELDS 9
#define TERMINAL_LINE_SIZE 4096
#define TERMINAL_PATH_SIZE 4096


static st_route_terminal_t *records = NULL;

static size_t record_count = 0;
static size_t record_capacity = 0;


static const char *expected_header =
    "database_id,route_id,waypoint_index,"
    "terminal_name,wait_sec";


static const char *extended_header =
    "database_id,route_id,waypoint_index,terminal_name,wait_sec,berth_heading_deg,align_sec";

static const char *position_header =
    "database_id,route_id,waypoint_index,terminal_name,wait_sec,berth_heading_deg,align_sec,berth_forward_m,berth_starboard_m";

static int parse_berth_offset(const char *s, double *out)
{
    char *end;
    if (!*s) { *out = 0.0; return 1; }
    errno = 0;
    double v = strtod(s, &end);
    if (errno || end == s || *end || !isfinite(v) || fabs(v) > 100.0)
        return 0;
    *out = v;
    return 1;
}

static void terminals_log(const char *message)
{
    char buffer[1024];

    snprintf(
        buffer,
        sizeof(buffer),
        "SeaTraffic: Route terminals: %s\n",
        message
    );

    XPLMDebugString(buffer);
}


static void terminals_line_log(
    size_t line_number,
    const char *message
)
{
    char buffer[512];

    snprintf(
        buffer,
        sizeof(buffer),
        "line %zu: %s",
        line_number,
        message
    );

    terminals_log(buffer);
}


static char *trim_field(char *value)
{
    char *end;

    while (*value &&
           isspace((unsigned char)*value))
    {
        value++;
    }

    end = value + strlen(value);

    while (end > value &&
           isspace((unsigned char)end[-1]))
    {
        end--;
    }

    *end = '\0';

    return value;
}


static int normalise_uuid(char *value)
{
    int nonzero = 0;

    if (strlen(value) != 36)
        return 0;

    for (size_t i = 0; i < 36; i++)
    {
        unsigned char ch =
            (unsigned char)value[i];

        if (i == 8 || i == 13 ||
            i == 18 || i == 23)
        {
            if (ch != '-')
                return 0;

            continue;
        }

        if (!((ch >= '0' && ch <= '9') ||
              (ch >= 'a' && ch <= 'f') ||
              (ch >= 'A' && ch <= 'F')))
        {
            return 0;
        }

        if (ch != '0')
            nonzero = 1;

        value[i] = (char)tolower(ch);
    }

    return nonzero;
}


static int valid_route_id(const char *value)
{
    int nonzero = 0;

    if (!value || strlen(value) != 8)
        return 0;

    if (value[0] != 'R' || value[1] != 'T')
        return 0;

    for (size_t i = 2; i < 8; i++)
    {
        if (value[i] < '0' || value[i] > '9')
            return 0;

        if (value[i] != '0')
            nonzero = 1;
    }

    return nonzero;
}


static int split_fields(
    char *line,
    char **fields, size_t expected_count
)
{
    size_t count = 1;

    if (strchr(line, '"'))
        return 0;

    fields[0] = line;

    for (char *p = line; *p; p++)
    {
        if (*p == ',')
        {
            if (count >= TERMINAL_FIELDS)
                return 0;

            *p = '\0';

            fields[count++] = p + 1;
        }
    }

    if (count != expected_count)
        return 0;

    for (size_t i = 0; i < count; i++)
        fields[i] = trim_field(fields[i]);

    return 1;
}


static int parse_uint(
    const char *value,
    unsigned int maximum,
    unsigned int *result
)
{
    unsigned long parsed;
    char *end = NULL;

    if (!value || !*value || !result)
        return 0;

    for (const char *p = value; *p; p++)
    {
        if (*p < '0' || *p > '9')
            return 0;
    }

    errno = 0;

    parsed = strtoul(value, &end, 10);

    if (errno != 0 ||
        end == value ||
        !end ||
        *end != '\0' ||
        parsed > maximum)
    {
        return 0;
    }

    *result = (unsigned int)parsed;

    return 1;
}


static int valid_terminal_name(
    const char *value
)
{
    size_t length = strlen(value);

    if (length == 0 ||
        length >= ST_TERMINAL_NAME_SIZE)
    {
        return 0;
    }

    for (const unsigned char *p =
            (const unsigned char *)value;
         *p;
         p++)
    {
        if (*p < 32 || *p == 127)
            return 0;
    }

    return 1;
}


/*
 * Treat an exactly repeated closing waypoint as
 * the same terminal as the first waypoint.
 *
 * Near-but-not-identical coordinates are not
 * automatically merged.
 */
static unsigned int canonical_waypoint(
    const route_t *route,
    unsigned int index
)
{
    if (!route || !route->path ||
        route->pathlen < 2)
    {
        return index;
    }

    unsigned int last =
        (unsigned int)route->pathlen - 1;

    if (index == last &&
        route->path[0].lat ==
            route->path[last].lat &&
        route->path[0].lon ==
            route->path[last].lon)
    {
        return 0;
    }

    return index;
}


void route_terminals_cleanup(void)
{
    free(records);

    records = NULL;

    record_count = 0;
    record_capacity = 0;
}


size_t route_terminals_count(void)
{
    return record_count;
}


const st_route_terminal_t *route_terminals_get(
    size_t index
)
{
    if (index >= record_count)
        return NULL;

    return &records[index];
}


size_t route_terminals_count_for_route(
    const char *route_id
)
{
    size_t count = 0;

    if (!route_id)
        return 0;

    for (size_t i = 0; i < record_count; i++)
    {
        if (strcmp(
                records[i].route_id,
                route_id) == 0)
        {
            count++;
        }
    }

    return count;
}


const st_route_terminal_t *route_terminals_get_for_route(
    const char *route_id,
    size_t index
)
{
    if (!route_id)
        return NULL;

    for (size_t i = 0; i < record_count; i++)
    {
        if (strcmp(
                records[i].route_id,
                route_id) != 0)
        {
            continue;
        }

        if (index == 0)
            return &records[i];

        index--;
    }

    return NULL;
}


const st_route_terminal_t *route_terminals_find(
    const char *route_id,
    unsigned int waypoint_index
)
{
    if (!route_id)
        return NULL;

    const route_t *route =
        routes_find_by_id(route_id);

    if (!route ||
        waypoint_index >= route->pathlen)
    {
        return NULL;
    }

    waypoint_index = canonical_waypoint(
        route,
        waypoint_index
    );

    for (size_t i = 0; i < record_count; i++)
    {
        if (records[i].waypoint_index ==
                waypoint_index &&
            strcmp(
                records[i].route_id,
                route_id) == 0)
        {
            return &records[i];
        }
    }

    return NULL;
}


static int append_record(
    const st_route_terminal_t *record
)
{
    if (record_count >= ST_ROUTE_TERMINALS_MAX)
        return 0;

    if (record_count == record_capacity)
    {
        size_t capacity =
            record_capacity
            ? record_capacity * 2
            : 64;

        if (capacity > ST_ROUTE_TERMINALS_MAX)
            capacity = ST_ROUTE_TERMINALS_MAX;

        st_route_terminal_t *new_records =
            realloc(
                records,
                capacity * sizeof(*records)
            );

        if (!new_records)
            return 0;

        records = new_records;
        record_capacity = capacity;
    }

    records[record_count++] = *record;

    return 1;
}


static int compare_records(
    const void *left,
    const void *right
)
{
    const st_route_terminal_t *a = left;
    const st_route_terminal_t *b = right;

    int result = strcmp(
        a->route_id,
        b->route_id
    );

    if (result != 0)
        return result;

    if (a->waypoint_index < b->waypoint_index)
        return -1;

    if (a->waypoint_index > b->waypoint_index)
        return 1;

    return 0;
}


void route_terminals_init(
    const char *resource_path
)
{
    FILE *file;

    char path[TERMINAL_PATH_SIZE];
    char line[TERMINAL_LINE_SIZE];
    char summary[512];

    size_t line_number = 0;
    size_t invalid = 0;
    size_t duplicates = 0;
    size_t other_database = 0;
    size_t wait_overrides = 0;

    int header_seen = 0;
    size_t field_count = 5;
    size_t berth_count = 0;
    size_t offset_count = 0;
    int fatal_error = 0;

    route_terminals_cleanup();

    if (!routes_database_identified())
    {
        terminals_log(
            "legacy database; defaults retained"
        );

        return;
    }

    if (!resource_path || !*resource_path)
    {
        terminals_log(
            "invalid resource path; defaults retained"
        );

        return;
    }

    size_t length = strlen(resource_path);

    int path_length = snprintf(
        path,
        sizeof(path),
        "%s%sroute_terminals.csv",
        resource_path,
        resource_path[length - 1] == '/'
            ? ""
            : "/"
    );

    if (path_length < 0 ||
        (size_t)path_length >= sizeof(path))
    {
        terminals_log(
            "configuration path too long"
        );

        return;
    }

    file = fopen(path, "r");

    if (!file)
    {
        terminals_log(
            errno == ENOENT
            ? "no configuration file; defaults retained"
            : "cannot open configuration; defaults retained"
        );

        return;
    }

    while (fgets(line, sizeof(line), file))
    {
        char *fields[TERMINAL_FIELDS];

        st_route_terminal_t record = {0};

        line_number++;

        if (!strchr(line, '\n') && !feof(file))
        {
            int ch;

            while ((ch = fgetc(file)) != '\n' &&
                   ch != EOF)
            {
                /* Drain oversized line. */
            }

            terminals_line_log(
                line_number,
                "oversized line"
            );

            if (!header_seen)
            {
                fatal_error = 1;
                break;
            }

            invalid++;
            continue;
        }

        char *value = line;

        if (line_number == 1 &&
            strlen(value) >= 3 &&
            (unsigned char)value[0] == 0xef &&
            (unsigned char)value[1] == 0xbb &&
            (unsigned char)value[2] == 0xbf)
        {
            value += 3;
        }

        value = trim_field(value);

        if (!*value || *value == '#')
            continue;

        if (!header_seen)
        {
            if (strcmp(value, position_header) == 0)
                field_count = 9;
            else if (strcmp(value, extended_header) == 0)
                field_count = 7;
            else if (strcmp(value, expected_header) != 0)
            {
                terminals_line_log(
                    line_number,
                    "invalid configuration header"
                );

                fatal_error = 1;
                break;
            }

            header_seen = 1;
            continue;
        }

        if (!split_fields(value, fields, field_count))
        {
            terminals_line_log(
                line_number,
                "invalid CSV fields"
            );

            invalid++;
            continue;
        }

        if (!normalise_uuid(fields[0]))
        {
            terminals_line_log(
                line_number,
                "invalid database UUID"
            );

            invalid++;
            continue;
        }

        if (strcmp(
                fields[0],
                routes_database_id()) != 0)
        {
            other_database++;
            continue;
        }

        const route_t *route = NULL;

        if (valid_route_id(fields[1]))
            route = routes_find_by_id(fields[1]);

        if (!route || !route->path ||
            route->pathlen < 2)
        {
            terminals_line_log(
                line_number,
                "unknown or invalid route ID"
            );

            invalid++;
            continue;
        }

        unsigned int waypoint;

        if (!parse_uint(
                fields[2],
                route->pathlen,
                &waypoint) ||
            waypoint == 0)
        {
            terminals_line_log(
                line_number,
                "invalid waypoint index"
            );

            invalid++;
            continue;
        }

        record.waypoint_index =
            canonical_waypoint(
                route,
                waypoint - 1
            );

        if (!valid_terminal_name(fields[3]))
        {
            terminals_line_log(
                line_number,
                "invalid terminal name"
            );

            invalid++;
            continue;
        }

        if (*fields[4])
        {
            if (!parse_uint(
                    fields[4],
                    ST_TERMINAL_WAIT_MAX,
                    &record.wait_sec))
            {
                terminals_line_log(
                    line_number,
                    "invalid terminal waiting period"
                );

                invalid++;
                continue;
            }

            record.has_wait = 1;
        }

        /* SeaTraffic v3.0 - kartingkid: optional visual berth heading. Invalid optional
         * values do not discard the existing terminal or waiting time. */
        if (field_count >= 7 && (*fields[5] || *fields[6]))
        {
            unsigned int heading, align = 60;
            if (parse_uint(fields[5], 359, &heading) &&
                (!*fields[6] || (parse_uint(fields[6], 600, &align) && align > 0)))
            {
                record.has_berth_heading = 1;
                record.berth_heading_deg = heading;
                record.align_sec = align;
            }
            else
                terminals_line_log(line_number, "invalid berth settings; heading override ignored");
        }

        if (field_count == 9 && (*fields[7] || *fields[8]))
        {
            double forward, starboard;
            if (record.has_berth_heading &&
                parse_berth_offset(fields[7], &forward) &&
                parse_berth_offset(fields[8], &starboard))
            {
                record.berth_forward_m = forward;
                record.berth_starboard_m = starboard;
            }
            else
                terminals_line_log(line_number, "invalid berth offsets; position override ignored");
        }

        snprintf(
            record.route_id,
            sizeof(record.route_id),
            "%s",
            fields[1]
        );

        snprintf(
            record.terminal_name,
            sizeof(record.terminal_name),
            "%s",
            fields[3]
        );

        if (route_terminals_find(
                record.route_id,
                record.waypoint_index))
        {
            terminals_line_log(
                line_number,
                "duplicate terminal; first retained"
            );

            duplicates++;
            continue;
        }

        if (!append_record(&record))
        {
            terminals_log(
                "allocation failure or record limit"
            );

            fatal_error = 1;
            break;
        }

        if (record.has_wait)
            wait_overrides++;
        if (record.has_berth_heading)
            berth_count++;
        if (record.berth_forward_m || record.berth_starboard_m)
            offset_count++;
    }

    if (ferror(file))
        fatal_error = 1;

    fclose(file);

    if (!header_seen || fatal_error)
    {
        route_terminals_cleanup();

        terminals_log(
            "configuration discarded; defaults retained"
        );

        return;
    }

    if (record_count > 1)
    {
        qsort(
            records,
            record_count,
            sizeof(*records),
            compare_records
        );
    }

    snprintf(
        summary,
        sizeof(summary),
        "%zu stored, %zu wait overrides, "
        "%zu duplicates, %zu other database, "
        "%zu invalid, %zu berth headings, %zu berth offsets",
        record_count,
        wait_overrides,
        duplicates,
        other_database,
        invalid, berth_count, offset_count
    );

    terminals_log(summary);
}
