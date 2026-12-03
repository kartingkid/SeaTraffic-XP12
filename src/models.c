/*
 * SeaTraffic
 *
 * (c) Jonathan Harris 2015
 *
 */

#include "seatraffic.h"

/* X-Plane 12: load synchronously so model-reference slots remain stable. */
static void libraryloadimmediate(const char *inFilePath, void *inRef);

/* Globals */
static ship_models_t default_models[ship_kind_count] = { 0 };
static ship_models_t *model_cache[180][360] = { 0 };
static int model_allocation_failed = 0;

typedef struct
{
    ship_kind_t kind;
    char *name;
} ship_library_t;

/* default objects */
static const ship_library_t default_library[] =          // nst0022: adjusted openscenery paths
{
    { leisure,	"opensceneryx/objects/vehicles/boats_ships/power/1.obj" },
    { tourist,	"opensceneryx/objects/vehicles/boats_ships/tour/1.obj" },
    { cruise,	"opensceneryx/objects/vehicles/boats_ships/cruise/1.obj" },
    { ped_sml,	"Damen_2006_Green.obj" },
    { ped_sml,	"Damen_2006_Red.obj" },
    { ped_sml,	"Damen_2006_Sky.obj" },
    { ped_sml,	"Damen_2006_White.obj" },
    { ped_med,	"Damen_4212_Blue.obj" },
    { ped_med,	"Damen_4212_Green.obj" },
    { ped_med,	"Damen_4212_Orange.obj" },
    { ped_med,	"Damen_4212_Sky.obj" },
    { veh_sml,	"Damen_2010.obj" },
    { veh_med,	"River_crossing.obj" },
    { veh_big,	"opensceneryx/objects/vehicles/boats_ships/ferries/1.obj" },
    { cargo,	"opensceneryx/objects/vehicles/boats_ships/container/1.obj" },
    { tanker,	"Aframax_tanker_Black.obj" },
    { tanker,	"Aframax_tanker_Blue.obj" },
    { tanker,	"Aframax_tanker_Grey.obj" },
    { tanker,	"Aframax_tanker_Sky.obj" },
};


XPLMObjectRef loadobject(const char *path)
{
    XPLMObjectRef ref = XPLMLoadObject(path);
    if (!ref)
    {
        XPLMDebugString("SeaTraffic: Can't load object \"");
        XPLMDebugString(path);
        XPLMDebugString("\"\n");
    }
    return ref;
}


/* Callback from XPLMLookupObjects used to count objects */
static void libraryloaddummy(const char *inFilePath, void *inRef)
{}

/* All entries created by this function own their filename and object load.
 * Arrays are grown separately, but obj_n is incremented only on success. */
static int append_model(ship_models_t *models, const char *path)
{
    char *name;
    XPLMObjectRef ref;
    XPLMObjectRef *new_refs;
    char **new_names;
    size_t n;

    if (!models || !path)
        return 0;

    name = strdup(path);
    if (!name)
        goto out_of_memory;

    ref = loadobject(name);
    if (!ref)
    {
        free(name);
        return 0;
    }

    n = (size_t)models->obj_n + 1;
    new_refs = realloc(models->refs, n * sizeof(*new_refs));
    if (!new_refs)
    {
        XPLMUnloadObject(ref);
        free(name);
        goto out_of_memory;
    }
    models->refs = new_refs;

    new_names = realloc(models->names, n * sizeof(*new_names));
    if (!new_names)
    {
        XPLMUnloadObject(ref);
        free(name);
        goto out_of_memory;
    }
    models->names = new_names;

    models->refs[models->obj_n] = ref;
    models->names[models->obj_n] = name;
    models->obj_n++;
    return 1;

out_of_memory:
    model_allocation_failed = 1;
    XPLMDebugString("SeaTraffic: Out of memory loading ship model\n");
    return 0;
}

static void libraryloadimmediate(const char *inFilePath, void *inRef)
{
    const char *base;
    if (!inFilePath || !inRef)
        return;

    base = strrchr(inFilePath, '/');
    if (base && strcmp(base, "/placeholder.obj") == 0)
        return;

    append_model((ship_models_t *)inRef, inFilePath);
}

/* Unload one model set. Only call for independently owned arrays. */
static void free_model_set(ship_models_t *models)
{
    int i;
    if (!models)
        return;

    for (i = 0; i < models->obj_n; i++)
    {
        if (models->refs && models->refs[i])
            XPLMUnloadObject(models->refs[i]);
        if (models->names)
            free(models->names[i]);
    }
    free(models->refs);
    free(models->names);
    memset(models, 0, sizeof(*models));
}

/* Call only after destroying all ship instances. */
void models_cleanup(void)
{
    int south, west, kind;

    for (south = 0; south < 180; south++)
    {
        for (west = 0; west < 360; west++)
        {
            ship_models_t *tile = model_cache[south][west];
            if (tile && tile != default_models)
            {
                for (kind = 0; kind < ship_kind_count; kind++)
                {
                    /* Uncustomized kinds borrow the default arrays. */
                    if (tile[kind].refs != default_models[kind].refs ||
                        tile[kind].names != default_models[kind].names)
                        free_model_set(&tile[kind]);
                }
                free(tile);
            }
            model_cache[south][west] = NULL;
        }
    }

    for (kind = 0; kind < ship_kind_count; kind++)
        free_model_set(&default_models[kind]);

    model_allocation_failed = 0;
    XPLMDebugString("SeaTraffic: Model cleanup complete\n");
}

/* Are there custom models for this tile in the library? */
static int hascustommodels(int south, int west, int errorme)
{
    int i, found = 0;
    char name[sizeof(LIBRARY_PREFIX) + LIBRARY_TOKEN_MAX + 4] = LIBRARY_PREFIX;

    for (i=0; i<ship_kind_count; i++)
    {
        strcpy(name + sizeof(LIBRARY_PREFIX) - 1, ships[i].token);
        strcat(name, ".obj");
        if (XPLMLookupObjects(name, south, west, libraryloaddummy, NULL))
        {
            if (errorme)
            {
                XPLMDebugString("SeaTraffic: Missing REGION statement for customization of ship \"");
                XPLMDebugString(name);
                XPLMDebugString("\"\n");
                found = -1;
            }
            else
            {
                return -1;
            }
        }
    }
    return found;
}


ship_models_t *models_for_tile(int south, int west)
{
    if (south < -90 || south > 89 || west < -180 || west > 179) return default_models;
    if (!model_cache[south+90][west+180])
    {
        model_cache[south+90][west+180] = default_models;
        if (hascustommodels(south, west, 0))
        {
            /* Initiate load of custom models for this tile */
            ship_models_t *models = calloc(ship_kind_count, sizeof(ship_models_t));
            if (models)
            {
                int i;
                char name[sizeof(LIBRARY_PREFIX) + LIBRARY_TOKEN_MAX + 4] = LIBRARY_PREFIX;

                model_cache[south+90][west+180] = models;
                for (i=0; i<ship_kind_count; i++)
                {
                    strcpy(name + sizeof(LIBRARY_PREFIX) - 1, ships[i].token);
                    strcat(name, ".obj");
                    if (!(XPLMLookupObjects(name, south, west, libraryloadimmediate, models + i)))
                    {
                        /* This particular kind is not customized - copy from default */
                        memcpy(models + i, default_models + i, sizeof(ship_models_t));
                    }
                }
            }
        }
    }
    return model_cache[south+90][west+180];
}


/* Initialisation - load default models. Called after scenery library has been scanned. */
int models_init(char *respath)
{
    int i;

    /* First check attempt to replace models outwith a region by looking at the poles */
    if (hascustommodels(89, 179, -1) || hascustommodels(-90, -180, -1))
        return 0;

    /* Keep immediate loading: asynchronous callbacks cannot safely target
       slots inside reallocatable arrays. */
    model_allocation_failed = 0;
#ifdef DEBUG
    XPLMDebugString("SeaTraffic: Using safe immediate model loading\n");
#endif

    for (i=0; i<sizeof(default_library)/sizeof(ship_library_t); i++)
    {
        ship_kind_t kind = default_library[i].kind;
        char *name = default_library[i].name;
        ship_models_t *models = &default_models[kind];
        if (!strchr(name, '/'))
        {
            size_t len = strlen(respath) + strlen(name) + 1;
            char *fullpath = malloc(len);
            if (!fullpath)
            {
                model_allocation_failed = 1;
                XPLMDebugString("SeaTraffic: Out of memory\n");
                return 0;
            }
            strcpy(fullpath, respath);
            strcat(fullpath, name);
            append_model(models, fullpath);
            free(fullpath);
        }
        else
        {
            XPLMLookupObjects(name, 0.0f, 0.0f, libraryloadimmediate, models);
        }
        if (model_allocation_failed)
            return 0;
        if (models->obj_n <= 0)
        {
            XPLMDebugString("SeaTraffic: Can't find object \"");
            XPLMDebugString(name);
            XPLMDebugString("\"\n");
            return 0;
        }
    }
    return -1;
}
