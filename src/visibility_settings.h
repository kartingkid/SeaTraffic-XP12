#ifndef ST_VISIBILITY_SETTINGS_H
#define ST_VISIBILITY_SETTINGS_H
#include <stdio.h>
#include <string.h>
/* Exactly two integer settings, in order. Existing presets remain valid. Invalid input falls back atomically. */
static int st_visibility_read(FILE *f, int *draw, int *tracking)
{
    char line[128], extra;
    int d=0, t=0;
    *draw=20; *tracking=0;
    if (!fgets(line,sizeof line,f) || !strchr(line,'\n') ||
        sscanf(line,"render_km=%d %c",&d,&extra)!=1) return 0;
    if (!fgets(line,sizeof line,f) ||
        sscanf(line,"tracking_km=%d %c",&t,&extra)!=1) return 0;
    while (fgets(line,sizeof line,f))
        if (line[strspn(line," \t\r\n")]) return 0;
    if (ferror(f) || (d!=10 && d!=20 && d!=30) ||
        (t!=0 && t!=30 && t!=75 && t!=125 && t!=250 && t!=500)) return 0;
    *draw=d; *tracking=t; return 1;
}
#endif
