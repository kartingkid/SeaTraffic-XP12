#include "route_schedule.h"
#include <math.h>
#include <string.h>
#include <stdlib.h>
static int number(const char *s, int lo, int hi, int *out) {
    int n=0; if (!s || !*s) return 0;
    for (; *s; ++s) { if (*s<'0'||*s>'9'||n>hi/10) return 0; n=n*10+*s-'0'; if(n>hi)return 0; }
    if(n<lo)return 0;
    *out=n; return 1;
}
static int pair(const char *s, char sep, int *a, int *b) {
    if(strlen(s)!=5||s[2]!=sep)return 0;
    for(int i=0;i<5;i++)if(i!=2&&(s[i]<'0'||s[i]>'9'))return 0;
    *a=(s[0]-'0')*10+s[1]-'0'; *b=(s[3]-'0')*10+s[4]-'0'; return 1;
}
static int days(int m,int leap){static const int d[]={31,28,31,30,31,30,31,31,30,31,30,31};return d[m-1]+(m==2&&leap);}
static int timeval(const char*s,int*out){int h,m;if(!*s){*out=-1;return 1;}if(!pair(s,':',&h,&m)||h>23||m>59)return 0;*out=h*60+m;return 1;}
static int dateval(const char*s,int*out){int m,d;if(!*s){*out=0;return 1;}if(!pair(s,'-',&m,&d)||m<1||m>12||d<1||d>days(m,1))return 0;*out=m*100+d;return 1;}
int st_schedule_parse(st_route_settings_t*r,const char*count,const char*mode,const char*interval,const char*start,const char*end,const char*ss,const char*se){
    st_route_settings_t t=*r;
    if(!*mode||!strcmp(mode,"continuous")){r->schedule_mode=0;return 1;}
    if(strcmp(mode,"scheduled"))return 0;
    if(*count&&!number(count,1,64,&t.vessel_count))return 0;
    if(!number(interval,1,1440,&t.departure_interval_min)||!timeval(start,&t.operating_start)||!timeval(end,&t.operating_end)||!dateval(ss,&t.season_start)||!dateval(se,&t.season_end))return 0;
    if((t.operating_start<0)!=(t.operating_end<0)||(t.season_start==0)!=(t.season_end==0))return 0;
    t.schedule_mode=1;*r=t;return 1;
}
static int within(int x,int a,int b){return a<=b?(x>=a&&x<=b):(x>=a||x<=b);}
int st_schedule_day_allowed(const st_route_settings_t*r,int day,int leap){if(day<0||day>=365+!!leap)return 0;if(!r->season_start)return 1;int m=1;while(day>=days(m,!!leap)){day-=days(m,!!leap);m++;}return within(m*100+day+1,r->season_start,r->season_end);}
int st_schedule_hour_allowed(const st_route_settings_t*r,int minute){return minute>=0&&minute<1440&&(r->operating_start<0||within(minute,r->operating_start,r->operating_end));}
double st_schedule_interval(const st_route_settings_t*r,double cycle){if(!r||!r->schedule_mode||r->vessel_count<1||r->departure_interval_min<1||!isfinite(cycle)||cycle<=0)return 0;return fmax(r->departure_interval_min*60.0,ceil(cycle/r->vessel_count));}
int st_schedule_slot(const st_route_settings_t*r,double cycle,double utc,int slot,double*departure,double*elapsed){double interval=st_schedule_interval(r,cycle);if(!interval||!isfinite(utc)||slot<0||slot>=r->vessel_count||!departure||!elapsed)return 0;if(r->operating_start>=0){
        /* Daily anchor; overnight windows belong to their starting day.
         * Rotate slots across days, preserving deterministic fleet identity. */
        double anchor=r->operating_start*60.0;
        double span=(r->operating_end-r->operating_start)*60.0;
        if(span<0)span+=86400.0;
        int n=(int)floor(span/interval)+1;
        double day=floor((utc-anchor)/86400.0);
        /* Search enough days to cover a full fleet rotation and journey. */
        int lookback=(int)ceil(cycle/86400.0)+r->vessel_count+2;
        for(int back=0;back<=lookback;back++){
            double d=day-back, base=d*86400.0+anchor;
            int k=(int)fmin(n-1,floor((utc-base)/interval));
            for(;k>=0;k--){
                double ordinal=d*n+k;
                int assigned=(int)fmod(fmod(ordinal,r->vessel_count)+r->vessel_count,r->vessel_count);
                if(assigned!=slot)continue;
                double candidate=base+k*interval;
                if(!st_schedule_departure_allowed(r,candidate))continue;
                /* Reject nominal departures that could overlap the preceding
                 * allocation of this slot across a daily boundary. */
                double prev=ordinal-r->vessel_count;
                double pd=floor(prev/n), pk=prev-pd*n;
                double prior=pd*86400.0+anchor+pk*interval;
                if(candidate-prior<cycle && st_schedule_departure_allowed(r,prior))continue;
                *departure=candidate;*elapsed=utc-candidate;return 1;
            }
        }
        /* No recent eligible departure: return an expired phase. */
        *departure=utc-cycle-1;*elapsed=cycle+1;return 1;
    }
    double period=interval*r->vessel_count,offset=interval*slot;*departure=floor((utc-offset)/period)*period+offset;*elapsed=utc-*departure;return 1;}

/* Simulator exposes no year: fixed 365-day calendar, day 365 treated as Dec 31
 * rather than silently treating it as Jan 1. Negative departures wrap. */
int st_schedule_departure_allowed(const st_route_settings_t *r,double departure){
    if(!r||!isfinite(departure))return 0;
    double d=floor(departure/86400.0);
    int minute=(int)floor((departure-d*86400.0)/60.0);
    int day=d==365.0?364:(int)fmod(fmod(d,365.0)+365.0,365.0);
    return st_schedule_day_allowed(r,day,0)&&st_schedule_hour_allowed(r,minute);
}
