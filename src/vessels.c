/*
 * SeaTraffic - Individual vessel configuration
 * Stage 54A
 */

#include "seatraffic.h"
#include "vessels.h"

#include <errno.h>
#include <sys/stat.h>

#define ST_CSV_FIELDS 10
#define ST_LINE_MAX 4096

static st_vessel_t *vessel_list = NULL;
static size_t vessel_count = 0;

static const char *csv_header =
    "ship_id,name,category,model,length_m,beam_m,"
    "speed_knots,wake_size,wake_enabled,enabled";


static void vessel_log(const char *message)
{
    char buffer[1024];

    snprintf(buffer, sizeof(buffer),
             "SeaTraffic: Vessels: %.*s\n",
             (int)(sizeof(buffer) - sizeof("SeaTraffic: Vessels: \n")),
             message);

    XPLMDebugString(buffer);
}


static char *trim(char *s)
{
    char *end;

    while (isspace((unsigned char)*s))
        s++;

    end = s + strlen(s);

    while (end > s &&
           isspace((unsigned char)end[-1]))
        end--;

    *end = '\0';

    return s;
}


static int copy_field(char *dest, size_t size,
                      const char *value)
{
    if (!value || !*value || strlen(value) >= size)
        return 0;

    memcpy(dest, value, strlen(value) + 1);

    return 1;
}


static int split_fields(char *line, char **fields)
{
    int count = 1;
    char *p;

    if (strchr(line, '"'))
        return 0;

    fields[0] = line;

    for (p = line; *p; p++)
    {
        if (*p == ',')
        {
            if (count >= ST_CSV_FIELDS)
                return 0;

            *p = '\0';
            fields[count++] = p + 1;
        }
    }

    if (count != ST_CSV_FIELDS)
        return 0;

    for (int i = 0; i < count; i++)
        fields[i] = trim(fields[i]);

    return 1;
}


static int parse_category(const char *value,
                          ship_kind_t *category)
{
    for (int i = 0; i < ship_kind_count; i++)
    {
        if (!strcmp(value, ships[i].token))
        {
            *category = (ship_kind_t)i;
            return 1;
        }
    }

    return 0;
}


static int parse_number(const char *value,
                        double minimum,
                        double maximum,
                        double *result)
{
    char *end;
    double number;

    errno = 0;
    number = strtod(value, &end);

    if (errno || end == value || *end ||
        !isfinite(number) ||
        number < minimum || number > maximum)
        return 0;

    *result = number;

    return 1;
}


static int parse_bool(const char *value, int *result)
{
    if (!strcmp(value, "1"))
    {
        *result = 1;
        return 1;
    }

    if (!strcmp(value, "0"))
    {
        *result = 0;
        return 1;
    }

    return 0;
}


static int parse_wake(const char *value,
                      st_wake_size_t *result)
{
    if (!strcmp(value, "auto"))
        *result = ST_WAKE_AUTO;
    else if (!strcmp(value, "small"))
        *result = ST_WAKE_SMALL;
    else if (!strcmp(value, "medium"))
        *result = ST_WAKE_MEDIUM;
    else if (!strcmp(value, "large"))
        *result = ST_WAKE_LARGE;
    else
        return 0;

    return 1;
}


static int valid_id(const char *value)
{
    if (!*value)
        return 0;

    for (; *value; value++)
    {
        if (!isalnum((unsigned char)*value) &&
            *value != '_' && *value != '-')
            return 0;
    }

    return 1;
}


static int valid_model(const char *resource_path,
                       const char *model)
{
    char path[PATH_MAX];
    struct stat info;
    size_t len = strlen(model);

    if (len < 5 ||
        model[0] == '/' ||
        strchr(model, '\\') ||
        strchr(model, ':') ||
        strstr(model, "..") ||
        strcmp(model + len - 4, ".obj"))
        return 0;

    int n = snprintf(path, sizeof(path),
                     "%s%s", resource_path, model);

    if (n < 0 || (size_t)n >= sizeof(path))
        return 0;

    if (stat(path, &info) != 0)
        return 0;

    return S_ISREG(info.st_mode);
}


void vessels_cleanup(void)
{
    vessels_unload_models();

    free(vessel_list);

    vessel_list = NULL;
    vessel_count = 0;
}


size_t vessels_count(void)
{
    return vessel_count;
}


const st_vessel_t *vessels_get(size_t index)
{
    if (index >= vessel_count)
        return NULL;

    return &vessel_list[index];
}


const st_vessel_t *vessels_find(const char *ship_id)
{
    if (!ship_id)
        return NULL;

    for (size_t i = 0; i < vessel_count; i++)
    {
        if (!strcmp(vessel_list[i].ship_id, ship_id))
            return &vessel_list[i];
    }

    return NULL;
}


void vessels_init(const char *resource_path)
{
    char path[PATH_MAX];
    char line[ST_LINE_MAX];
    char message[256];

    FILE *file;
    unsigned long lineno = 0;

    int header_found = 0;
    size_t enabled_count = 0;

    vessels_cleanup();

    int n = snprintf(path, sizeof(path),
                     "%sships.csv", resource_path);

    if (n < 0 || (size_t)n >= sizeof(path))
    {
        vessel_log("Configuration path too long.");
        return;
    }

    file = fopen(path, "r");

    if (!file)
    {
        if (errno == ENOENT)
            vessel_log(
                "No ships.csv; using legacy vessel system.");
        else
            vessel_log(
                "Cannot open ships.csv; using legacy system.");

        return;
    }

    vessel_list = calloc(ST_VESSEL_MAX,
                         sizeof(*vessel_list));

    if (!vessel_list)
    {
        fclose(file);
        vessel_log("Allocation failed; using legacy system.");
        return;
    }

    while (fgets(line, sizeof(line), file))
    {
        char *fields[ST_CSV_FIELDS];
        char *record;

        st_vessel_t vessel = {0};

        lineno++;

        if (!strchr(line, '\n') && !feof(file))
            goto invalid;

        record = line;

        if (lineno == 1 &&
            !strncmp(record, "\xef\xbb\xbf", 3))
            record += 3;

        record = trim(record);

        if (!*record || *record == '#')
            continue;

        if (!header_found)
        {
            if (strcmp(record, csv_header))
                goto invalid;

            header_found = 1;
            continue;
        }

        if (vessel_count >= ST_VESSEL_MAX)
            goto invalid;

        if (!split_fields(record, fields))
            goto invalid;

        if (!valid_id(fields[0]) ||
            !copy_field(vessel.ship_id,
                        sizeof(vessel.ship_id), fields[0]) ||
            !copy_field(vessel.name,
                        sizeof(vessel.name), fields[1]) ||
            !parse_category(fields[2], &vessel.category) ||
            !copy_field(vessel.model,
                        sizeof(vessel.model), fields[3]) ||
            !parse_number(fields[4], 1.0, 1000.0,
                          &vessel.length_m) ||
            !parse_number(fields[5], 0.1, 300.0,
                          &vessel.beam_m) ||
            !parse_number(fields[6], 0.1, 100.0,
                          &vessel.speed_knots) ||
            !parse_wake(fields[7], &vessel.wake_size) ||
            !parse_bool(fields[8], &vessel.wake_enabled) ||
            !parse_bool(fields[9], &vessel.enabled))
            goto invalid;

        if (vessel.beam_m > vessel.length_m ||
            vessels_find(vessel.ship_id) ||
            !valid_model(resource_path, vessel.model))
            goto invalid;

        vessel.speed_mps =
            vessel.speed_knots * 1852.0 / 3600.0;

        vessel_list[vessel_count++] = vessel;

        if (vessel.enabled)
            enabled_count++;
    }

    if (ferror(file) || !header_found)
        goto invalid;

    fclose(file);

    snprintf(message, sizeof(message),
             "Loaded %zu definitions (%zu enabled).",
             vessel_count, enabled_count);

    vessel_log(message);

    return;

invalid:

    fclose(file);

    snprintf(message, sizeof(message),
             "Invalid ships.csv at line %lu; "
             "discarding configuration and using legacy system.",
             lineno);

    vessel_log(message);

    vessels_cleanup();
}


/*
 * Stage 54B.1
 * Load individual vessel models after scenery
 * libraries become available.
 */

size_t vessels_loaded_count(void)
{
    size_t count = 0;

    for (size_t i = 0; i < vessel_count; i++)
    {
        if (vessel_list[i].object_ref)
            count++;
    }

    return count;
}



/*
 * Stage 54F.4a:
 * Load optional hull-specific side-wake resources.
 *
 * The generated wake uses the same origin as the
 * individual vessel OBJ.
 *
 * Missing resources retain the category fallback.
 */

static void vessel_load_side_wake(
    st_vessel_t *vessel,
    const char *relative_path,
    const char *absolute_path)
{
    char obj_path[PATH_MAX];
    char png_path[PATH_MAX];
    char sdk_path[PATH_MAX];
    char message[1024];

    struct stat info;

    size_t len;
    int n;

    if (!vessel || !vessel->object_ref ||
        vessel->side_wake_ref)
        return;

    len = strlen(vessel->model);

    if (len < 5 ||
        strcmp(vessel->model + len - 4, ".obj"))
        return;

    n = snprintf(
        obj_path, sizeof(obj_path),
        "%s%.*s_side_wake.obj",
        absolute_path,
        (int)(len - 4),
        vessel->model
    );

    if (n < 0 || (size_t)n >= sizeof(obj_path))
        goto fallback;

    n = snprintf(
        png_path, sizeof(png_path),
        "%s%.*s_side_wake.png",
        absolute_path,
        (int)(len - 4),
        vessel->model
    );

    if (n < 0 || (size_t)n >= sizeof(png_path))
        goto fallback;

    n = snprintf(
        sdk_path, sizeof(sdk_path),
        "%s%.*s_side_wake.obj",
        relative_path,
        (int)(len - 4),
        vessel->model
    );

    if (n < 0 || (size_t)n >= sizeof(sdk_path))
        goto fallback;

    /* Do not request missing resources from X-Plane. */

    if (stat(obj_path, &info) != 0 ||
        !S_ISREG(info.st_mode) ||
        info.st_size <= 0)
        goto fallback;

    if (stat(png_path, &info) != 0 ||
        !S_ISREG(info.st_mode) ||
        info.st_size < 8)
        goto fallback;

    /* Check the texture PNG signature. */

    {
        static const unsigned char expected[8] = {
            137, 80, 78, 71, 13, 10, 26, 10
        };

        unsigned char signature[8];

        FILE *fp = fopen(png_path, "rb");

        if (!fp)
            goto fallback;

        size_t bytes = fread(
            signature, 1, sizeof(signature), fp
        );

        fclose(fp);

        if (bytes != sizeof(signature) ||
            memcmp(signature, expected, 8) != 0)
            goto fallback;
    }

    vessel->side_wake_ref = loadobject(sdk_path);

    if (!vessel->side_wake_ref)
        goto fallback;

    snprintf(
        message, sizeof(message),
        "%s: individual side wake loaded.",
        vessel->ship_id
    );

    vessel_log(message);
    return;

fallback:

    snprintf(
        message, sizeof(message),
        "%s: individual side wake unavailable; "
        "using category fallback.",
        vessel->ship_id
    );

    vessel_log(message);
}

/* Stage 54F.4a.10: optional individual bow foam. */

/*
 * Stage 54F.4b:
 * Individual ripple resource management.
 */

static void vessel_unload_ripple_wakes(
    st_vessel_t *vessel)
{
    if (!vessel)
        return;

    for (int side = 0; side < 2; side++)
    {
        for (int fade = 0; fade < 3; fade++)
        {
            if (vessel->ripple_wake_ref[side][fade])
            {
                XPLMUnloadObject(
                    vessel->ripple_wake_ref[side][fade]
                );

                vessel->ripple_wake_ref[side][fade] = NULL;
            }
        }
    }
}


static int vessel_ripple_wakes_ready(
    const st_vessel_t *vessel)
{
    if (!vessel)
        return 0;

    for (int side = 0; side < 2; side++)
    {
        for (int fade = 0; fade < 3; fade++)
        {
            if (!vessel->ripple_wake_ref[side][fade])
                return 0;
        }
    }

    return 1;
}


static int vessel_ripple_png_valid(
    const char *path)
{
    static const unsigned char expected[8] = {
        137, 80, 78, 71, 13, 10, 26, 10
    };

    unsigned char signature[8];

    struct stat info;

    if (stat(path, &info) != 0 ||
        !S_ISREG(info.st_mode) ||
        info.st_size < 8)
        return 0;

    FILE *fp = fopen(path, "rb");

    if (!fp)
        return 0;

    size_t bytes = fread(
        signature,
        1,
        sizeof(signature),
        fp
    );

    fclose(fp);

    return bytes == sizeof(signature) &&
           memcmp(signature, expected, 8) == 0;
}


static void vessel_load_ripple_wakes(
    st_vessel_t *vessel,
    const char *relative_path,
    const char *absolute_path)
{
    static const char *side_names[2] = {
        "port",
        "starboard"
    };

    char obj_path[PATH_MAX];
    char png_path[PATH_MAX];
    char sdk_path[2][3][PATH_MAX];

    char message[1024];

    struct stat info;

    size_t len;
    int n;

    if (!vessel ||
        !vessel->object_ref ||
        !vessel->wake_enabled)
        return;

    if (vessel_ripple_wakes_ready(vessel))
        return;

    /* Remove any incomplete previous resource set. */

    vessel_unload_ripple_wakes(vessel);

    len = strlen(vessel->model);

    if (len < 5 ||
        strcmp(vessel->model + len - 4, ".obj"))
        goto unavailable;

    /*
     * Validate the entire resource set before
     * requesting any objects from X-Plane.
     */

    for (int fade = 0; fade < 3; fade++)
    {
        n = snprintf(
            png_path,
            sizeof(png_path),
            "%s%.*s_ripple_%d.png",
            absolute_path,
            (int)(len - 4),
            vessel->model,
            fade
        );

        if (n < 0 ||
            (size_t)n >= sizeof(png_path))
            goto unavailable;

        if (!vessel_ripple_png_valid(png_path))
            goto unavailable;

        for (int side = 0; side < 2; side++)
        {
            n = snprintf(
                obj_path,
                sizeof(obj_path),
                "%s%.*s_ripple_%s_%d.obj",
                absolute_path,
                (int)(len - 4),
                vessel->model,
                side_names[side],
                fade
            );

            if (n < 0 ||
                (size_t)n >= sizeof(obj_path))
                goto unavailable;

            if (stat(obj_path, &info) != 0 ||
                !S_ISREG(info.st_mode) ||
                info.st_size <= 0)
                goto unavailable;

            n = snprintf(
                sdk_path[side][fade],
                sizeof(sdk_path[side][fade]),
                "%s%.*s_ripple_%s_%d.obj",
                relative_path,
                (int)(len - 4),
                vessel->model,
                side_names[side],
                fade
            );

            if (n < 0 ||
                (size_t)n >=
                    sizeof(sdk_path[side][fade]))
                goto unavailable;
        }
    }

    /*
     * Load all six objects.
     * Partial resource sets are not retained.
     */

    for (int side = 0; side < 2; side++)
    {
        for (int fade = 0; fade < 3; fade++)
        {
            vessel->ripple_wake_ref[side][fade] =
                loadobject(sdk_path[side][fade]);

            if (!vessel->ripple_wake_ref[side][fade])
                goto unavailable;
        }
    }

    snprintf(
        message,
        sizeof(message),
        "%s: individual ripple wakes loaded "
        "(6 objects, 3 textures).",
        vessel->ship_id
    );

    vessel_log(message);

    return;

unavailable:

    vessel_unload_ripple_wakes(vessel);

    snprintf(
        message,
        sizeof(message),
        "%s: individual ripple wakes unavailable; "
        "existing wakes retained.",
        vessel->ship_id
    );

    vessel_log(message);
}


static void vessel_load_bow_wake(
    st_vessel_t *vessel,
    const char *relative_path,
    const char *absolute_path)
{
    char obj_path[PATH_MAX];
    char png_path[PATH_MAX];
    char sdk_path[PATH_MAX];
    char message[1024];

    struct stat info;

    size_t len;
    int n;

    if (!vessel || !vessel->object_ref ||
        vessel->bow_wake_ref)
        return;

    len = strlen(vessel->model);

    if (len < 5 ||
        strcmp(vessel->model + len - 4, ".obj"))
        return;

    n = snprintf(
        obj_path, sizeof(obj_path),
        "%s%.*s_bow_wake.obj",
        absolute_path,
        (int)(len - 4),
        vessel->model
    );

    if (n < 0 || (size_t)n >= sizeof(obj_path))
        goto fallback;

    n = snprintf(
        png_path, sizeof(png_path),
        "%s%.*s_bow_wake.png",
        absolute_path,
        (int)(len - 4),
        vessel->model
    );

    if (n < 0 || (size_t)n >= sizeof(png_path))
        goto fallback;

    n = snprintf(
        sdk_path, sizeof(sdk_path),
        "%s%.*s_bow_wake.obj",
        relative_path,
        (int)(len - 4),
        vessel->model
    );

    if (n < 0 || (size_t)n >= sizeof(sdk_path))
        goto fallback;

    /* Do not request missing resources from X-Plane. */

    if (stat(obj_path, &info) != 0 ||
        !S_ISREG(info.st_mode) ||
        info.st_size <= 0)
        goto fallback;

    if (stat(png_path, &info) != 0 ||
        !S_ISREG(info.st_mode) ||
        info.st_size < 8)
        goto fallback;

    /* Check the texture PNG signature. */

    {
        static const unsigned char expected[8] = {
            137, 80, 78, 71, 13, 10, 26, 10
        };

        unsigned char signature[8];

        FILE *fp = fopen(png_path, "rb");

        if (!fp)
            goto fallback;

        size_t bytes = fread(
            signature, 1, sizeof(signature), fp
        );

        fclose(fp);

        if (bytes != sizeof(signature) ||
            memcmp(signature, expected, 8) != 0)
            goto fallback;
    }

    vessel->bow_wake_ref = loadobject(sdk_path);

    if (!vessel->bow_wake_ref)
        goto fallback;

    snprintf(
        message, sizeof(message),
        "%s: individual bow wake loaded.",
        vessel->ship_id
    );

    vessel_log(message);
    return;

fallback:

    snprintf(
        message, sizeof(message),
        "%s: individual bow wake unavailable; "
        "using category fallback.",
        vessel->ship_id
    );

    vessel_log(message);
}

/* Stage 54F.4a.9: optional stern infill. */
static void vessel_load_stern_wake(
    st_vessel_t *vessel,
    const char *relative_path,
    const char *absolute_path)
{
    char obj_path[PATH_MAX];
    char png_path[PATH_MAX];
    char sdk_path[PATH_MAX];
    char message[1024];

    struct stat info;

    size_t len;
    int n;

    if (!vessel || !vessel->object_ref ||
        vessel->stern_wake_ref)
        return;

    len = strlen(vessel->model);

    if (len < 5 ||
        strcmp(vessel->model + len - 4, ".obj"))
        return;

    n = snprintf(
        obj_path, sizeof(obj_path),
        "%s%.*s_stern_wake.obj",
        absolute_path,
        (int)(len - 4),
        vessel->model
    );

    if (n < 0 || (size_t)n >= sizeof(obj_path))
        goto fallback;

    n = snprintf(
        png_path, sizeof(png_path),
        "%s%.*s_stern_wake.png",
        absolute_path,
        (int)(len - 4),
        vessel->model
    );

    if (n < 0 || (size_t)n >= sizeof(png_path))
        goto fallback;

    n = snprintf(
        sdk_path, sizeof(sdk_path),
        "%s%.*s_stern_wake.obj",
        relative_path,
        (int)(len - 4),
        vessel->model
    );

    if (n < 0 || (size_t)n >= sizeof(sdk_path))
        goto fallback;

    /* Do not request missing resources from X-Plane. */

    if (stat(obj_path, &info) != 0 ||
        !S_ISREG(info.st_mode) ||
        info.st_size <= 0)
        goto fallback;

    if (stat(png_path, &info) != 0 ||
        !S_ISREG(info.st_mode) ||
        info.st_size < 8)
        goto fallback;

    /* Check the texture PNG signature. */

    {
        static const unsigned char expected[8] = {
            137, 80, 78, 71, 13, 10, 26, 10
        };

        unsigned char signature[8];

        FILE *fp = fopen(png_path, "rb");

        if (!fp)
            goto fallback;

        size_t bytes = fread(
            signature, 1, sizeof(signature), fp
        );

        fclose(fp);

        if (bytes != sizeof(signature) ||
            memcmp(signature, expected, 8) != 0)
            goto fallback;
    }

    vessel->stern_wake_ref = loadobject(sdk_path);

    if (!vessel->stern_wake_ref)
        goto fallback;

    snprintf(
        message, sizeof(message),
        "%s: individual stern infill loaded.",
        vessel->ship_id
    );

    vessel_log(message);
    return;

fallback:

    snprintf(
        message, sizeof(message),
        "%s: individual stern infill unavailable; "
        "retaining historical wake only.",
        vessel->ship_id
    );

    vessel_log(message);
}

void vessels_load_models(const char *relative_path,
                         const char *absolute_path)
{
    char path[PATH_MAX];
    char message[1024];

    size_t enabled = 0;
    size_t failed = 0;

    if (!vessel_list || !vessel_count)
        return;

    for (size_t i = 0; i < vessel_count; i++)
    {
        st_vessel_t *vessel = &vessel_list[i];

        if (!vessel->enabled)
            continue;

        enabled++;

        /* Do not load an object twice. */

        if (vessel->object_ref)
            continue;

        int n = snprintf(
            path,
            sizeof(path),
            "%s%s",
            relative_path,
            vessel->model
        );

        if (n < 0 || (size_t)n >= sizeof(path))
        {
            failed++;

            snprintf(
                message,
                sizeof(message),
                "%s: model path too long.",
                vessel->ship_id
            );

            vessel_log(message);
            continue;
        }

        vessel->object_ref = loadobject(path);

        if (!vessel->object_ref)
        {
            failed++;

            snprintf(
                message,
                sizeof(message),
                "%s: failed to load %s.",
                vessel->ship_id,
                vessel->model
            );

            vessel_log(message);
            continue;
        }

        snprintf(
            message,
            sizeof(message),
            "%s: loaded %s.",
            vessel->ship_id,
            vessel->name
        );

        vessel_log(message);
    }

    /* Stage 54F.4a: optional individual side wakes. */

    size_t side_loaded = 0;
    size_t side_fallback = 0;

    size_t stern_loaded = 0;
    size_t stern_unavailable = 0;

    size_t bow_loaded = 0;
    size_t bow_fallback = 0;

    size_t ripple_loaded = 0;
    size_t ripple_unavailable = 0;

    for (size_t i = 0; i < vessel_count; i++)
    {
        st_vessel_t *vessel = &vessel_list[i];

        if (!vessel->enabled || !vessel->object_ref)
            continue;

        vessel_load_side_wake(
            vessel,
            relative_path,
            absolute_path
        );

        if (vessel->side_wake_ref)
            side_loaded++;
        else
            side_fallback++;

        if (vessel->wake_enabled)
        {
            vessel_load_bow_wake(
                vessel,
                relative_path,
                absolute_path
            );

            if (vessel->bow_wake_ref)
                bow_loaded++;
            else
                bow_fallback++;

            vessel_load_stern_wake(
                vessel,
                relative_path,
                absolute_path
            );

            if (vessel->stern_wake_ref)
                stern_loaded++;
            else
                stern_unavailable++;

            vessel_load_ripple_wakes(
                vessel,
                relative_path,
                absolute_path
            );

            if (vessel_ripple_wakes_ready(vessel))
                ripple_loaded++;
            else
                ripple_unavailable++;
        }
    }

    snprintf(
        message,
        sizeof(message),
        "Individual side wakes loaded: %zu available, "
        "%zu using category fallback.",
        side_loaded,
        side_fallback
    );

    vessel_log(message);

    snprintf(
        message,
        sizeof(message),
        "Individual stern infills loaded: %zu available, "
        "%zu retaining historical wake only.",
        stern_loaded,
        stern_unavailable
    );

    vessel_log(message);

    snprintf(
        message,
        sizeof(message),
        "Individual bow wakes loaded: %zu available, "
        "%zu using category fallback.",
        bow_loaded,
        bow_fallback
    );

    vessel_log(message);

    snprintf(
        message,
        sizeof(message),
        "Individual ripple wakes loaded: %zu available, "
        "%zu retaining existing wakes only.",
        ripple_loaded,
        ripple_unavailable
    );

    vessel_log(message);

    snprintf(
        message,
        sizeof(message),
        "Custom models loaded: %zu/%zu (%zu failed).",
        vessels_loaded_count(),
        enabled,
        failed
    );

    vessel_log(message);
}


void vessels_unload_models(void)
{

    /*
     * Stage 54F.4b:
     * Ripple instances must be destroyed by the wake
     * system before vessel resources are unloaded.
     */

    if (vessel_list)
    {
        for (size_t ripple_i = 0;
             ripple_i < vessel_count;
             ripple_i++)
        {
            vessel_unload_ripple_wakes(
                &vessel_list[ripple_i]
            );
        }
    }

    size_t released = 0;
    char message[128];

    if (!vessel_list)
        return;

    for (size_t i = 0; i < vessel_count; i++)
    {
        st_vessel_t *vessel = &vessel_list[i];

        /* Stage 54F.4a: wake instances have already
         * been destroyed by the plugin lifecycle.
         */

        if (vessel->side_wake_ref)
        {
            XPLMUnloadObject(vessel->side_wake_ref);
            vessel->side_wake_ref = NULL;
        }

        if (vessel->stern_wake_ref)
        {
            XPLMUnloadObject(vessel->stern_wake_ref);
            vessel->stern_wake_ref = NULL;
        }

        if (vessel->bow_wake_ref)
        {
            XPLMUnloadObject(vessel->bow_wake_ref);
            vessel->bow_wake_ref = NULL;
        }

        if (vessel->object_ref)
        {
            XPLMUnloadObject(vessel->object_ref);

            vessel->object_ref = NULL;
            released++;
        }
    }

    if (released)
    {
        snprintf(
            message,
            sizeof(message),
            "Custom models released: %zu.",
            released
        );

        vessel_log(message);
    }
}


/*
 * Stage 54B.2
 * Select a loaded custom vessel by route category.
 *
 * Object ownership remains with the vessel module.
 */

st_vessel_t *vessels_select_model(ship_kind_t category)
{
    size_t matches = 0;

    for (size_t i = 0; i < vessel_count; i++)
    {
        st_vessel_t *vessel = &vessel_list[i];

        if (vessel->enabled &&
            vessel->object_ref &&
            vessel->category == category)
        {
            matches++;
        }
    }

    if (!matches)
        return NULL;

    size_t selected = (size_t)rand() % matches;

    for (size_t i = 0; i < vessel_count; i++)
    {
        st_vessel_t *vessel = &vessel_list[i];

        if (vessel->enabled &&
            vessel->object_ref &&
            vessel->category == category)
        {
            if (selected == 0)
                return vessel;

            selected--;
        }
    }

    return NULL;
}
