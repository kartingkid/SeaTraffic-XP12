#include "traffic_speed.h"
#include <math.h>
#include <string.h>

int st_k4_motion_project(const st_k4_motion_t *m,double seconds,st_k4_motion_result_t *out)
{
    if(!m||!out||!isfinite(seconds)||seconds<0||
       !isfinite(m->speed_mps)||!isfinite(m->target_mps)||
       !isfinite(m->acceleration_mps2)||!isfinite(m->deceleration_mps2)||
       m->speed_mps<0||m->target_mps<0||m->acceleration_mps2<0||m->deceleration_mps2<0)return 0;
    double v=m->speed_mps,target=m->target_mps;
    if(seconds==0) {*out=(st_k4_motion_result_t){v,0};return 1;}
    double rate=target>=v?m->acceleration_mps2:m->deceleration_mps2;
    if(rate==0||v==target) {*out=(st_k4_motion_result_t){target,target*seconds};return 1;}
    double ramp=fmin(seconds,fabs(target-v)/rate);
    double end=target>=v?fmin(target,v+rate*ramp):fmax(target,v-rate*ramp);
    double distance=(v+end)*0.5*ramp+target*(seconds-ramp);
    if(!isfinite(distance)||distance<0)return 0;
    *out=(st_k4_motion_result_t){end,distance};
    return 1;
}

int st_k4_clock_step(st_k4_motion_t *m,double cruise,double seconds,
                     double *advanced,double *delay)
{
    if(!m||!advanced||!delay||!isfinite(cruise)||cruise<=0||
       !isfinite(seconds)||seconds<0||m->speed_mps>cruise+1e-6||m->target_mps>cruise+1e-6)return 0;
    st_k4_motion_result_t r;
    if(!st_k4_motion_project(m,seconds,&r))return 0;
    *advanced=fmax(0,fmin(seconds,r.distance_m/cruise));
    *delay=seconds-*advanced;
    m->speed_mps=r.speed_mps;
    return 1;
}

int st_k4_profile_step(const st_motion_profile_t *p,double elapsed,
    st_k4_motion_t *m,double dt,double *advance)
{
    if(!p||!p->valid||!m||!advance||!isfinite(elapsed)||elapsed<0||
       elapsed>p->total_time_sec||!isfinite(dt)||dt<0)return 0;
    st_k4_motion_result_t r;
    if(!st_k4_motion_project(m,dt,&r))return 0;
    double start=st_motion_distance_at_time(p,elapsed);
    double nominal=st_motion_distance_at_time(p,elapsed+dt);
    double end=fmin(nominal,start+r.distance_m);
    double next=st_motion_time_at_distance(p,end);
    if(!isfinite(next))return 0;
    *advance=fmax(0,fmin(dt,next-elapsed));
    if(end>=p->distance_m-1e-6)*advance=dt;
    m->speed_mps=fmin(r.speed_mps,st_motion_speed_at_time(p,elapsed+*advance));
    return 1;
}

int st_k4_trip_step(st_k4_trip_t *t,double utc,double departure,
    double nominal_phase,int allowed,double cycle,double extra,int reset,st_k4_trip_result_t *out)
{
    if(!t||!out||!isfinite(utc)||!isfinite(departure)||!isfinite(nominal_phase)||
       !isfinite(cycle)||cycle<=0||nominal_phase<0||!isfinite(extra)||extra<0)return 0;
    memset(out,0,sizeof(*out));
    if(reset)memset(t,0,sizeof(*t));
    int different=t->valid&&fabs(t->departure_utc-departure)>0.01;
    /* A currently visible, delayed previous trip owns its fleet slot.
     * The latest nominal departure is recorded as missed, if applicable. */
    if(different&&t->allowed&&!t->skipped_current&&(t->delay_sec>0||extra>0)) {
        double previous_phase=utc-t->departure_utc-t->delay_sec-extra;
        if(previous_phase>=-0.01&&previous_phase<cycle) {
            t->delay_sec+=extra;
            if(allowed&&nominal_phase<cycle) {t->skipped_valid=1;t->skipped_utc=departure;}
            *out=(st_k4_trip_result_t){t->departure_utc,fmax(0,previous_phase),
                t->delay_sec,1,1,t->skipped_valid};
            return 1;
        }
        /* Old trip completes now. A subsequent already-started departure
         * cannot be entered mid-cycle merely to catch up to the schedule. */
        if(previous_phase>=cycle&&allowed&&nominal_phase<cycle&&nominal_phase>0.01) {
            t->skipped_valid=1;t->skipped_utc=departure;
        }
    }
    if(!t->valid||different) {
        int skip=t->skipped_valid&&fabs(t->skipped_utc-departure)<=0.01;
        t->valid=1;t->departure_utc=departure;t->allowed=!!allowed;
        t->delay_sec=0;t->skipped_current=skip;
        if(!skip)t->skipped_valid=0;
        extra=0; /* no inherited slowdown on a newly allocated departure */
    }
    if(!t->skipped_current&&t->allowed&&nominal_phase-t->delay_sec<cycle)
        t->delay_sec+=fmin(extra,fmax(0,nominal_phase-t->delay_sec));
    double phase=fmax(0,nominal_phase-t->delay_sec);
    *out=(st_k4_trip_result_t){t->departure_utc,phase,t->delay_sec,
        t->allowed&&!t->skipped_current&&phase<cycle,0,t->skipped_current};
    return 1;
}

static int preview_valid(const st_ca_vessel_t *v)
{
    return isfinite(v->lat)&&fabs(v->lat)<89&&isfinite(v->lon)&&fabs(v->lon)<=180&&
        isfinite(v->heading_deg)&&isfinite(v->length_m)&&v->length_m>0&&v->length_m<=1900&&
        isfinite(v->beam_m)&&v->beam_m>0&&v->beam_m<=v->length_m&&
        isfinite(v->deceleration_mps2)&&v->deceleration_mps2>=0;
}

int st_k4_preview_clear(st_k4_preview_fn af,const void *a,double acap,
                        st_k4_preview_fn bf,const void *b,double bcap,
                        double horizon,double step,double *entry)
{
    if(entry)*entry=INFINITY;
    if(!af||!bf||!isfinite(horizon)||horizon<=0||horizon>900||
       !isfinite(step)||step<0.25||step>3||
       !isfinite(acap)||acap<0||!isfinite(bcap)||bcap<0)return -1;
    st_ca_vessel_t av,bv;
    if(!af(a,acap,0,&av)||!bf(b,bcap,0,&bv)||!preview_valid(&av)||!preview_valid(&bv))return -1;
    for(double time=0;time<horizon;) {
        double dt=fmin(step,horizon-time),e,n;
        st_ca_vessel_t an,bn;
        if(!af(a,acap,time+dt,&an)||!bf(b,bcap,time+dt,&bn)||!preview_valid(&an)||!preview_valid(&bn))return -1;
        if(!st_ca_displacement(av.lat,av.lon,an.lat,an.lon,&e,&n))return -1;
        av.east_mps=e/dt;av.north_mps=n/dt;
        if(!st_ca_displacement(bv.lat,bv.lon,bn.lat,bn.lon,&e,&n))return -1;
        bv.east_mps=e/dt;bv.north_mps=n/dt;
        if(hypot(av.east_mps,av.north_mps)>150||hypot(bv.east_mps,bv.north_mps)>150)return -1;
        /* Small allowance for sampled curvature; test both end headings. */
        av.length_m+=10;av.beam_m+=10;bv.length_m+=10;bv.beam_m+=10;
        st_ca_prediction_t p;
        if(st_ca_predict_window(&av,&bv,dt,&p)) {
            if(entry)*entry=time+p.entry_sec;
            return 0;
        }
        av.heading_deg=an.heading_deg;bv.heading_deg=bn.heading_deg;
        if(st_ca_predict_window(&av,&bv,dt,&p)) {
            if(entry)*entry=time+p.entry_sec;
            return 0;
        }
        av=an;bv=bn;time+=dt;
    }
    return 1;
}

int st_k4_yield_choice(const st_ca_vessel_t *a,unsigned aid,int ea,int pa,
                        const st_ca_vessel_t *b,unsigned bid,int eb,int pb,
                        int same_route_opposing,const st_ca_prediction_t *p)
{
    if(!a||!b||!p||!aid||!bid||aid==bid||same_route_opposing)return 0;
    /* A committed pass is not a candidate for an independent speed change. */
    if(pa&&pb)return 0;
    if(pa)return eb?2:0;
    if(pb)return ea?1:0;
    double as=hypot(a->east_mps,a->north_mps),bs=hypot(b->east_mps,b->north_mps);
    if(p->kind==ST_CA_STATIONARY) {
        if(as<0.25&&bs>=0.25)return eb?2:0;
        if(bs<0.25&&as>=0.25)return ea?1:0;
        return 0;
    }
    if(p->kind==ST_CA_FOLLOWING) {
        double e,n;
        if(as<0.25||bs<0.25||!st_ca_displacement(a->lat,a->lon,b->lat,b->lon,&e,&n))return 0;
        double ahead=(e*a->east_mps+n*a->north_mps)/as;
        if(ahead>0)return ea?1:0; /* the vessel behind yields */
        if(ahead<0)return eb?2:0;
        return 0;
    }
    if(p->kind==ST_CA_CROSSING||p->kind==ST_CA_OTHER) {
        int preferred=p->give_way==1?1:p->give_way==2?2:aid>bid?1:2;
        if(preferred==1)return ea?1:eb?2:0;
        return eb?2:ea?1:0;
    }
    return 0; /* head-on normally remains K3's responsibility */
}
int st_k4_choose_cap(double cruise,st_k4_cap_check_fn check,const void *context,double *selected)
{
    if(!check||!selected||!isfinite(cruise)||cruise<=0)return -1;
    /* Largest explicitly verified cap; slower is not always safer. */
    const double fractions[]={1,.95,.9,.85,.8,.75,.7,.65,.6,.55,.5,.4,.3,.2,.1,0};
    for(size_t i=0;i<sizeof(fractions)/sizeof(fractions[0]);i++) {
        double cap=cruise*fractions[i];
        int result=check(context,cap);
        if(result<0)return -1;
        if(result==1){*selected=cap;return 1;}
    }
    return 0;
}
