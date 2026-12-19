#include "seatraffic.h"
#include "vessel_smoke.h"
#include "vessels.h"
#include <stdio.h>
#include <string.h>
#include <math.h>
#define LIMIT 32
#define CONFIG_LIMIT 512
static const char *profiles[]={"light_diesel","marine_diesel","heavy_diesel","steam"};
#define LEVELS 3
static const int suffixes[]={10,50,100};
static XPLMObjectRef objects[4][LEVELS];
static struct {char ship[64]; int funnel,profile; float x,y,z,normal,idle;} config[CONFIG_LIMIT];
static int count,attempted;
static struct {unsigned id; int row,seen,level; XPLMInstanceRef ref;} slots[LIMIT];
static const char *refs[]={NULL};
static struct {unsigned id; int row,level; float distance; XPLMDrawInfo_t pos;} wanted[LIMIT];
static int wanted_count;

void st_smoke_begin(const char *path){
 char file[PATH_MAX],line[512],ship[64],profile[64]; int i,j,f,en,n,used; float x,y,z,normal,idle; FILE *fp;
 wanted_count=0;
 for(i=0;i<LIMIT;i++) slots[i].seen=0;
 if (attempted)
     return;
 attempted = 1;
 if(snprintf(file,sizeof file,"%svessel_smoke.csv",path)>=(int)sizeof file) return;
 fp=fopen(file,"r"); if(!fp) return;
 if(!fgets(line,sizeof line,fp)||strncmp(line,"vessel_id,funnel_id,enabled,x,y,z,profile,intensity,idle_intensity",strlen("vessel_id,funnel_id,enabled,x,y,z,profile,intensity,idle_intensity"))){fclose(fp);return;}
 while(fgets(line,sizeof line,fp)){
  used=0;
  if(!strchr(line,'\n')&&!feof(fp)){while((n=fgetc(fp))!='\n'&&n!=EOF){} continue;}
  if(sscanf(line,"%63[^,],%d,%d,%f,%f,%f,%63[^,],%f,%f %n",ship,&f,&en,&x,&y,&z,profile,&normal,&idle,&used)!=9||!used||line[used]||f<1||f>64||en!=1||!isfinite(x)||!isfinite(y)||!isfinite(z)||!isfinite(normal)||!isfinite(idle)||fabsf(x)>500||fabsf(y)>500||fabsf(z)>1000||normal<0||normal>1||idle<0||idle>normal){continue;}
  for(i=0;i<4;i++) if(!strcmp(profile,profiles[i])) break;
  if(i==4||count==CONFIG_LIMIT) continue;
  for(n=0;n<count;n++) if(config[n].funnel==f&&!strcmp(config[n].ship,ship)) break;
  if(n<count) continue;
  strcpy(config[count].ship,ship); config[count].funnel=f;config[count].profile=i;config[count].x=x;config[count].y=y;config[count].z=z;config[count].normal=normal;config[count].idle=idle;count++;
 }
 fclose(fp); if(!count)return;
 for(i=0;i<4;i++) for(j=0;j<LEVELS;j++){
  if(snprintf(file,sizeof file,"%ssmoke/%s_%02d.obj",path,profiles[i],suffixes[j])>=(int)sizeof file)continue;
  objects[i][j]=XPLMLoadObject(file);
  if(!objects[i][j]) XPLMDebugString("SeaTraffic J4.1b smoke: level object load failed\n");
 }
 XPLMDebugString("SeaTraffic J2 smoke: configuration loaded\n");
}
void st_smoke_update(const active_route_t *a,float speed,float distance){
 int row,i,level; float value,angle,c,s; XPLMDrawInfo_t pos;
 if(!a->vessel||!isfinite(speed)||speed<0.0514444f||!isfinite(distance))return;
 for(row=0;row<count;row++){
  if(strcmp(config[row].ship,a->vessel->ship_id))continue;
  value=config[row].normal; if(value<=0)continue;
  level=value<0.3f?0:value<0.75f?1:2;
  if(!objects[config[row].profile][level])continue;
  for(i=0;i<wanted_count;i++)if(wanted[i].id==a->runtime_id&&wanted[i].row==row)break;
  if(i==wanted_count){
   if(wanted_count<LIMIT)wanted_count++;
   else {int j; i=0; for(j=1;j<LIMIT;j++)if(wanted[j].distance>wanted[i].distance)i=j;
    if(distance>=wanted[i].distance)continue;}
  }
  pos=a->drawinfo; angle=pos.heading*0.017453292519943295f;c=cosf(angle);s=sinf(angle);
  pos.x+=config[row].x*c-config[row].z*s;pos.z+=config[row].x*s+config[row].z*c;pos.y+=config[row].y;
  wanted[i].id=a->runtime_id;wanted[i].row=row;wanted[i].level=level;wanted[i].distance=distance;wanted[i].pos=pos;
 }
}
void st_smoke_end(void){
 int i,j;
 for(i=0;i<LIMIT;i++)if(slots[i].ref){
  for(j=0;j<wanted_count;j++)if(slots[i].id==wanted[j].id&&slots[i].row==wanted[j].row&&slots[i].level==wanted[j].level)break;
  if(j==wanted_count){XPLMDestroyInstance(slots[i].ref);slots[i].ref=NULL;}
 }
 for(j=0;j<wanted_count;j++){
  int free_slot=-1;
  for(i=0;i<LIMIT;i++){if(slots[i].ref&&slots[i].id==wanted[j].id&&slots[i].row==wanted[j].row)break;if(!slots[i].ref&&free_slot<0)free_slot=i;}
  if(i==LIMIT){if(free_slot<0)continue;i=free_slot;slots[i].ref=XPLMCreateInstance(objects[config[wanted[j].row].profile][wanted[j].level],refs);if(!slots[i].ref)continue;slots[i].id=wanted[j].id;slots[i].row=wanted[j].row;slots[i].level=wanted[j].level;}
  XPLMInstanceSetPosition(slots[i].ref,&wanted[j].pos,NULL);
 }
 wanted_count=0;
}
void st_smoke_shutdown(void){int i,j;wanted_count=0;st_smoke_end();for(i=0;i<4;i++)for(j=0;j<LEVELS;j++){if(objects[i][j])XPLMUnloadObject(objects[i][j]);objects[i][j]=NULL;}attempted=0;count=0;}
