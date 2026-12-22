#include "traffic_observer.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PAIR_CAP ((ST_CA_MAX_VESSELS*(ST_CA_MAX_VESSELS-1))/2)
#define SAMPLE_SEC 2.0
#define SUMMARY_SEC 30.0
#define EVENT_BUDGET 8

typedef struct { uint64_t key; st_ca_kind_t kind; int overlap; } pair_t;
static st_ca_sample_t previous[ST_CA_MAX_VESSELS];
static st_ca_sample_t current[ST_CA_MAX_VESSELS];
static pair_t old_pairs[PAIR_CAP], new_pairs[PAIR_CAP];
static unsigned char measured[ST_CA_MAX_VESSELS];
static size_t previous_n, old_n;
static int started;
static double last_time, last_utc, last_summary, budget_start;
static int budget;

void st_ca_observer_reset(void)
{
    started=0; previous_n=0; old_n=0;
}
int st_ca_observer_due(double now)
{
    return isfinite(now) && (!started || now<last_time || now-last_time>=SAMPLE_SEC);
}
static int cmp_sample(const void *a,const void *b)
{
    unsigned x=((const st_ca_sample_t*)a)->id,y=((const st_ca_sample_t*)b)->id;
    return (x>y)-(x<y);
}
static const pair_t *old_find(uint64_t key)
{
    size_t lo=0,hi=old_n;
    while(lo<hi) {
        size_t mid=lo+(hi-lo)/2;
        if(old_pairs[mid].key<key) lo=mid+1; else hi=mid;
    }
    return lo<old_n&&old_pairs[lo].key==key?&old_pairs[lo]:NULL;
}
static void log_pair(st_ca_log_fn log,const char *tag,
                     const st_ca_sample_t *a,const st_ca_sample_t *b,
                     const st_ca_prediction_t *p)
{
    char msg[512];
    snprintf(msg,sizeof(msg),
      "SeaTraffic K2: %s %s ST-%03u[%.8s] ST-%03u[%.8s] same_route=%d range=%.1fm CPA=%.1fm TCPA=%.1fs envelope_entry=%.1fs horizon=%.0fs overlap=%d speed=%.2f/%.2fkn berth_wait=%d/%d estimated_beam=%d/%d give_way=%u\n",
      tag,st_ca_kind_name(p->kind),a->id,a->route_id,b->id,b->route_id,
      a->route_key!=0&&a->route_key==b->route_key,p->range_m,p->cpa_m,
      p->tcpa_sec,p->entry_sec,p->horizon_sec,p->envelope_overlap,
      hypot(a->vessel.east_mps,a->vessel.north_mps)*3600.0/1852.0,
      hypot(b->vessel.east_mps,b->vessel.north_mps)*3600.0/1852.0,
      a->berth_waiting,b->berth_waiting,a->estimated_beam,b->estimated_beam,
      p->give_way==1?a->id:p->give_way==2?b->id:0);
    log(msg);
}
void st_ca_observer_update(double now,double utc,const st_ca_sample_t *samples,
                           size_t count,st_ca_log_fn log)
{
    if (!log || !st_ca_observer_due(now) || (count && !samples)) return;
    if(count>ST_CA_MAX_VESSELS) count=ST_CA_MAX_VESSELS;
    if(count) memcpy(current,samples,count*sizeof(*samples));
    qsort(current,count,sizeof(*current),cmp_sample);
    double dt=now-last_time;
    double utc_delta=utc-last_utc;
    /* Preserve normal year rollover in the simulator's yearless UTC clock. */
    if(isfinite(utc_delta) && fabs(utc_delta)>364.0*86400.0)
        utc_delta=remainder(utc_delta,365.0*86400.0);
    int clock_changed=started && (dt<0.5 || dt>5.0 ||
          (isfinite(utc)!=isfinite(last_utc)) ||
          (isfinite(utc_delta)&&fabs(utc_delta-dt)>5.0));
    if(!started||clock_changed) {
        log(started?"SeaTraffic K2: observation reset (clock discontinuity or sample gap)\n":
                    "SeaTraffic K2: observation-only detector active; no movement control\n");
        started=1; previous_n=0; old_n=0;
        last_summary=now-SUMMARY_SEC; budget_start=now; budget=EVENT_BUDGET;
    }
    if(now-budget_start>=10.0){budget_start=now;budget=EVENT_BUDGET;}
    size_t idx=0, ready=0, skipped=0;
    memset(measured,0,count);
    for(size_t i=0;i<count;i++) {
        st_ca_sample_t *s=&current[i];
        while(idx<previous_n&&previous[idx].id<s->id) ++idx;
        if(!s->id || (i&&current[i-1].id==s->id) || idx==previous_n ||
           previous[idx].id!=s->id || previous[idx].route_key!=s->route_key) {
            ++skipped; continue;
        }
        st_ca_sample_t *p=&previous[idx];
        double max_speed=fmax(s->reported_speed_mps,p->reported_speed_mps);
        if(!st_ca_velocity(p->vessel.lat,p->vessel.lon,s->vessel.lat,
                           s->vessel.lon,dt,max_speed,
                           &s->vessel.east_mps,&s->vessel.north_mps)) {
            ++skipped; continue;
        }
        measured[i]=1; ++ready;
    }
    size_t n=0, compared=0, counts[ST_CA_OTHER+1]={0}, overlapping=0, suppressed=0;
    size_t best_i=0,best_j=0;
    st_ca_prediction_t best={0};
    for(size_t i=0;i<count;i++) if(measured[i]) {
        for(size_t j=i+1;j<count;j++) if(measured[j]) {
            ++compared;
            st_ca_prediction_t p;
            if(!st_ca_predict(&current[i].vessel,&current[j].vessel,&p)) continue;
            uint64_t key=((uint64_t)current[i].id<<32)|current[j].id;
            if(n<PAIR_CAP) new_pairs[n++]=(pair_t){key,p.kind,p.envelope_overlap};
            ++counts[p.kind]; overlapping+=p.envelope_overlap!=0;
            if(!best.kind||p.entry_sec<best.entry_sec||
               (p.entry_sec==best.entry_sec&&p.cpa_m<best.cpa_m)) {
                best=p;best_i=i;best_j=j;
            }
            const pair_t *old=old_find(key);
            if(!old||old->kind!=p.kind||old->overlap!=p.envelope_overlap) {
                if(budget>0) { log_pair(log,"ENCOUNTER",&current[i],&current[j],&p); --budget; }
                else ++suppressed;
            }
        }
    }
    if(now-last_summary>=SUMMARY_SEC) {
        char msg[384];
        snprintf(msg,sizeof(msg),
          "SeaTraffic K2: SUMMARY tracked=%zu measured=%zu skipped=%zu pairs=%zu conflicts=%zu head_on=%zu crossing=%zu following=%zu stationary=%zu other=%zu overlap=%zu event_logs_suppressed_this_sample=%zu\n",
          count,ready,skipped,compared,n,counts[ST_CA_HEAD_ON],
          counts[ST_CA_CROSSING],counts[ST_CA_FOLLOWING],
          counts[ST_CA_STATIONARY],counts[ST_CA_OTHER],overlapping,suppressed);
        log(msg);
        if(best.kind)log_pair(log,"NEXT_EVENT",&current[best_i],&current[best_j],&best);
        last_summary=now;
    }
    if(count)memcpy(previous,current,count*sizeof(*current));
    if(n)memcpy(old_pairs,new_pairs,n*sizeof(*new_pairs));
    previous_n=count; old_n=n; last_time=now; last_utc=utc;
}
