#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <math.h>

#include "XPLMUtilities.h"
#include "XPLMScenery.h"

#include "seatraffic.h"
#include "route_settings.h"
#include "route_schedule.h"


#define SETTINGS_FIELDS 19
#define LEGACY_FIELDS 13
#define SETTINGS_LINE_SIZE 4096
#define SETTINGS_PATH_SIZE 4096

#define SETTINGS_SPEED_MIN 0.1
#define SETTINGS_SPEED_MAX 100.0

/* Stage 57A: acceleration/deceleration in m/s squared. */
#define SETTINGS_ACCELERATION_MIN 0.001
#define SETTINGS_ACCELERATION_MAX 2.0


static st_route_settings_t *records = NULL;

static size_t record_count = 0;
static size_t record_capacity = 0;


static const char *expected_header =
    "database_id,route_id,enabled,speed_knots,"
    "wake_enabled,wake_size,acceleration_mps2,"
    "deceleration_mps2,start_wait_sec,end_wait_sec,"
    "route_mode,vessel_count,spacing_m";


static void settings_log(const char *message)
{
    char buffer[1024];

    snprintf(
        buffer,
        sizeof(buffer),
        "SeaTraffic: Route settings: %s\n",
        message
    );

    XPLMDebugString(buffer);
}


static void settings_line_log(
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

    settings_log(buffer);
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


/*
 * Validate and normalise a database UUID.
 */

static int normalise_uuid(char *value)
{
    size_t i;
    int nonzero = 0;

    if (strlen(value) != 36)
        return 0;

    for (i = 0; i < 36; i++)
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


/*
 * Preserve empty CSV fields.
 * Quoted fields are not supported by this format.
 */

static int split_fields(
    char *line,
    char **fields, size_t expected
)
{
    size_t count = 1;
    char *p;

    if (strchr(line, '"'))
        return 0;

    fields[0] = line;

    for (p = line; *p; p++)
    {
        if (*p == ',')
        {
            if (count >= SETTINGS_FIELDS)
                return 0;

            *p = '\0';

            fields[count++] = p + 1;
        }
    }

    if (count != expected)
        return 0;

    for (size_t i = 0; i < count; i++)
        fields[i] = trim_field(fields[i]);

    return 1;
}


static int parse_optional_bool(
    const char *value,
    int *result
)
{
    if (!*value)
    {
        *result = -1;
        return 1;
    }

    if (!strcmp(value, "0"))
    {
        *result = 0;
        return 1;
    }

    if (!strcmp(value, "1"))
    {
        *result = 1;
        return 1;
    }

    return 0;
}


static int parse_speed(
    const char *value,
    st_route_settings_t *record
)
{
    char *end;
    double speed;
    int digits = 0;
    int decimal_points = 0;

    record->has_speed = 0;
    record->speed_knots = 0.0;

    if (!*value)
        return 1;

    /*
     * Accept ordinary decimal notation only.
     */

    for (const char *p = value; *p; p++)
    {
        if (*p >= '0' && *p <= '9')
        {
            digits++;
        }
        else if (*p == '.')
        {
            decimal_points++;

            if (decimal_points > 1)
                return 0;
        }
        else
        {
            return 0;
        }
    }

    if (!digits)
        return 0;

    errno = 0;

    speed = strtod(value, &end);

    if (errno || end == value || *end ||
        !isfinite(speed))
    {
        return 0;
    }

    if (speed < SETTINGS_SPEED_MIN ||
        speed > SETTINGS_SPEED_MAX)
    {
        return 0;
    }

    record->has_speed = 1;
    record->speed_knots = speed;

    return 1;
}


static int parse_wake_size(
    const char *value,
    st_route_wake_size_t *result
)
{
    if (!*value)
        *result = ST_ROUTE_WAKE_INHERIT;

    else if (!strcmp(value, "auto"))
        *result = ST_ROUTE_WAKE_AUTO;

    else if (!strcmp(value, "small"))
        *result = ST_ROUTE_WAKE_SMALL;

    else if (!strcmp(value, "medium"))
        *result = ST_ROUTE_WAKE_MEDIUM;

    else if (!strcmp(value, "large"))
        *result = ST_ROUTE_WAKE_LARGE;

    else
        return 0;

    return 1;
}


void route_settings_cleanup(void)
{
    free(records);

    records = NULL;
    record_count = 0;
    record_capacity = 0;
}


size_t route_settings_count(void)
{
    return record_count;
}


const st_route_settings_t *route_settings_get(
    size_t index
)
{
    if (index >= record_count)
        return NULL;

    return &records[index];
}


const st_route_settings_t *route_settings_find(
    const char *route_id
)
{
    if (!route_id || !*route_id)
        return NULL;

    for (size_t i = 0; i < record_count; i++)
    {
        if (!strcmp(
                records[i].route_id,
                route_id))
        {
            return &records[i];
        }
    }

    return NULL;
}


static int append_record(
    const st_route_settings_t *record
)
{
    if (record_count >= ST_ROUTE_SETTINGS_MAX)
        return 0;

    if (record_count == record_capacity)
    {
        size_t new_capacity =
            record_capacity
            ? record_capacity * 2
            : 64;

        if (new_capacity > ST_ROUTE_SETTINGS_MAX)
            new_capacity = ST_ROUTE_SETTINGS_MAX;

        st_route_settings_t *new_records =
            realloc(
                records,
                new_capacity * sizeof(*records)
            );

        if (!new_records)
            return 0;

        records = new_records;
        record_capacity = new_capacity;
    }

    records[record_count++] = *record;

    return 1;
}



/*
 * Stage 57A:
 * Parse an optional positive acceleration or
 * deceleration rate in metres per second squared.
 *
 * Blank values preserve existing behaviour.
 */
static int parse_motion_rate(
    const char *value,
    int *present,
    double *rate
)
{
    const char *p;
    char *end;
    double parsed;
    int digits = 0;
    int decimal_points = 0;

    if (!value || !present || !rate)
        return 0;

    *present = 0;
    *rate = 0.0;

    if (!*value)
        return 1;

    /*
     * Accept ordinary decimal notation only.
     * Reject signs, exponents, NaN and infinity.
     */
    for (p = value; *p; p++)
    {
        if (*p >= '0' && *p <= '9')
        {
            digits++;
        }
        else if (*p == '.')
        {
            decimal_points++;

            if (decimal_points > 1)
                return 0;
        }
        else
        {
            return 0;
        }
    }

    if (!digits)
        return 0;

    errno = 0;
    end = NULL;

    parsed = strtod(value, &end);

    if (errno != 0 ||
        end == value ||
        !end ||
        *end != '\0' ||
        !isfinite(parsed) ||
        parsed < SETTINGS_ACCELERATION_MIN ||
        parsed > SETTINGS_ACCELERATION_MAX)
    {
        return 0;
    }

    *present = 1;
    *rate = parsed;

    return 1;
}


void route_settings_init(
    const char *resource_path
)
{
    FILE *file;

    char path[SETTINGS_PATH_SIZE];
    char line[SETTINGS_LINE_SIZE];
    char summary[512];

    size_t line_number = 0;

    size_t invalid = 0;
    size_t other_database = 0;
    size_t disabled = 0;
    size_t speed_overrides = 0;
    size_t wake_overrides = 0;
    size_t acceleration_overrides = 0;
    size_t deceleration_overrides = 0;
    size_t reserved_records = 0;

    int header_seen = 0;
    size_t field_count = LEGACY_FIELDS;
    int fatal_error = 0;
    int path_length;

    route_settings_cleanup();

    if (!routes_database_identified())
    {
        settings_log(
            "legacy database; defaults retained"
        );

        return;
    }

    if (!resource_path || !*resource_path)
    {
        settings_log(
            "invalid resource path; defaults retained"
        );

        return;
    }

    size_t resource_length = strlen(resource_path);

    path_length = snprintf(
        path,
        sizeof(path),
        "%s%sroute_settings.csv",
        resource_path,
        resource_path[resource_length - 1] == '/'
            ? ""
            : "/"
    );

    if (path_length < 0 ||
        (size_t)path_length >= sizeof(path))
    {
        settings_log(
            "configuration path too long; defaults retained"
        );

        return;
    }

    file = fopen(path, "r");

    if (!file)
    {
        if (errno == ENOENT)
        {
            settings_log(
                "no configuration file; defaults retained"
            );
        }
        else
        {
            settings_log(
                "cannot open configuration; defaults retained"
            );
        }

        return;
    }

    while (fgets(line, sizeof(line), file))
    {
        char *value;
        char *fields[SETTINGS_FIELDS];

        st_route_settings_t record = {0};

        line_number++;

        /*
         * Reject oversized physical lines.
         */

        if (!strchr(line, '\n') && !feof(file))
        {
            int ch;

            while ((ch = fgetc(file)) != '\n' &&
                   ch != EOF)
            {
                /* Drain remainder of line. */
            }

            settings_line_log(
                line_number,
                "oversized configuration line"
            );

            if (!header_seen)
            {
                fatal_error = 1;
                break;
            }

            invalid++;
            continue;
        }

        value = line;

        /*
         * Optional UTF-8 BOM.
         */

        if (line_number == 1 &&
            strlen(value) >= 3 &&
            (unsigned char)value[0] == 0xEF &&
            (unsigned char)value[1] == 0xBB &&
            (unsigned char)value[2] == 0xBF)
        {
            value += 3;
        }

        value = trim_field(value);

        if (!*value || *value == '#')
            continue;

        if (!header_seen)
        {
            if (!strcmp(value, expected_header))
                field_count = LEGACY_FIELDS;
            else if (!strcmp(value, "database_id,route_id,enabled,speed_knots,wake_enabled,wake_size,acceleration_mps2,deceleration_mps2,start_wait_sec,end_wait_sec,route_mode,vessel_count,spacing_m,schedule_mode,departure_interval_min,operating_start,operating_end,season_start,season_end"))
                field_count = SETTINGS_FIELDS;
            else
            {
                settings_line_log(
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
            settings_line_log(
                line_number,
                "invalid field count or quoted field"
            );

            invalid++;
            continue;
        }

        if (!normalise_uuid(fields[0]))
        {
            settings_line_log(
                line_number,
                "invalid database UUID"
            );

            invalid++;
            continue;
        }

        /*
         * Ignore settings belonging to another profile.
         */

        if (strcmp(
                fields[0],
                routes_database_id()))
        {
            other_database++;
            continue;
        }

        /*
         * Existing route lookup validates the route ID.
         */

        if (strlen(fields[1]) !=
                sizeof(record.route_id) - 1 ||
            !routes_find_by_id(fields[1]))
        {
            settings_line_log(
                line_number,
                "unknown or invalid route ID"
            );

            invalid++;
            continue;
        }

        if (route_settings_find(fields[1]))
        {
            settings_line_log(
                line_number,
                "duplicate route settings; first record retained"
            );

            invalid++;
            continue;
        }

        if (!parse_optional_bool(
                fields[2],
                &record.enabled))
        {
            settings_line_log(
                line_number,
                "invalid route enabled value"
            );

            invalid++;
            continue;
        }

        if (!parse_speed(fields[3], &record))
        {
            settings_line_log(
                line_number,
                "invalid cruising speed"
            );

            invalid++;
            continue;
        }

        if (!parse_optional_bool(
                fields[4],
                &record.wake_enabled))
        {
            settings_line_log(
                line_number,
                "invalid wake enabled value"
            );

            invalid++;
            continue;
        }

        if (!parse_wake_size(
                fields[5],
                &record.wake_size))
        {
            settings_line_log(
                line_number,
                "invalid wake size"
            );

            invalid++;
            continue;
        }

        /*
         * Stage 57A:
         * Activate acceleration and deceleration.
         */

        if (!parse_motion_rate(
                fields[6],
                &record.has_acceleration,
                &record.acceleration_mps2))
        {
            settings_line_log(
                line_number,
                "invalid acceleration rate"
            );

            invalid++;
            continue;
        }

        if (!parse_motion_rate(
                fields[7],
                &record.has_deceleration,
                &record.deceleration_mps2))
        {
            settings_line_log(
                line_number,
                "invalid deceleration rate"
            );

            invalid++;
            continue;
        }

        /*
         * Remaining Stage 57 fields are reserved.
         */

        /*
         * Route operating mode.
         *
         * Blank inherits the existing shuttle
         * behaviour.
         */
        if (!*fields[10])
        {
            record.route_mode =
                ST_ROUTE_MODE_INHERIT;
        }
        else if (strcmp(fields[10], "shuttle") == 0)
        {
            record.route_mode =
                ST_ROUTE_MODE_SHUTTLE;
        }
        else if (strcmp(fields[10], "circular") == 0)
        {
            record.route_mode =
                ST_ROUTE_MODE_CIRCULAR;
        }
        else
        {
            char message[256];

            snprintf(
                message,
                sizeof(message),
                "SeaTraffic: Route settings: "
                "invalid route mode for %s\n",
                fields[1]
            );

            XPLMDebugString(message);

            continue;
        }

        record.vessel_count = 1;
        record.operating_start = record.operating_end = -1;
        if (field_count == SETTINGS_FIELDS &&
            !st_schedule_parse(&record, fields[11], fields[13], fields[14],
                               fields[15], fields[16], fields[17], fields[18]))
        {
            settings_line_log(line_number, "invalid schedule; continuous operation retained");
            record.schedule_mode = 0;
            record.vessel_count = 1;
        }
        int reserved_present = 0;

        for (size_t i = 8; i < LEGACY_FIELDS; i++)
        {
            if (i != 10 && (i != 11 || field_count == LEGACY_FIELDS) && *fields[i])
                reserved_present = 1;
        }

        memcpy(
            record.route_id,
            fields[1],
            sizeof(record.route_id)
        );

        if (!append_record(&record))
        {
            settings_log(
                "record allocation or capacity failure"
            );

            fatal_error = 1;
            break;
        }

        if (record.enabled == 0)
            disabled++;

        if (record.has_speed)
            speed_overrides++;

        if (record.wake_enabled != -1 ||
            record.wake_size != ST_ROUTE_WAKE_INHERIT)
        {
            wake_overrides++;
        }

        if (record.has_acceleration)
            acceleration_overrides++;

        if (record.has_deceleration)
            deceleration_overrides++;

        if (reserved_present)
            reserved_records++;
    }

    if (ferror(file))
        fatal_error = 1;

    fclose(file);

    if (fatal_error || !header_seen)
    {
        route_settings_cleanup();

        settings_log(
            "configuration rejected; defaults retained"
        );

        return;
    }

    snprintf(
        summary,
        sizeof(summary),
        "%zu stored, %zu disabled routes, "
        "%zu speed overrides, %zu wake overrides, "
        "%zu other database, %zu invalid",
        record_count,
        disabled,
        speed_overrides,
        wake_overrides,
        other_database,
        invalid
    );

    settings_log(summary);

    snprintf(
        summary,
        sizeof(summary),
        "%zu acceleration overrides, "
        "%zu deceleration overrides",
        acceleration_overrides,
        deceleration_overrides
    );

    settings_log(summary);

    if (reserved_records)
    {
        snprintf(
            summary,
            sizeof(summary),
            "%zu records contain reserved Stage 57 fields; "
            "reserved values not applied",
            reserved_records
        );

        settings_log(summary);
    }
}
