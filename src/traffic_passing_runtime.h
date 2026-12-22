/*
 * Macro K3 integration adapter, included once by seatraffic.c after its
 * nominal movement engine. Only this adapter uses X-Plane and private
 * route engine helpers. No independent compilation or public ABI.
 */
#define K3_SCAN_SEC 2.0
#define K3_RETRY_SEC 12.0
#define K3_NARROW_SEC 240.0
#define K3_PROBE_STATIONS_PER_FRAME 2
#define K3_MINDIST_TERMINAL 400.0

typedef struct {
    active_route_t *a;
    st_ca_vessel_t v;
    double reported_speed;
    int measured,route_valid;
    double route_m,route_departure_m,route_end_m,route_cruise_end_m;
} st_k3_track_t;
typedef struct {
    int active;
    unsigned id[2];
    st_ca_vessel_t original[2];
    st_pass_plan_t plan[2];
    double phase[2], route_m[2], duration, next_t, stride;
    int side;
    unsigned probes;
} st_k3_pending_t;
static st_k3_pending_t st_k3_pending;
static double st_k3_suspended_utc=NAN;
static double st_k3_last_scan=-1, st_k3_last_now=NAN, st_k3_last_utc=NAN;
static st_k3_track_t st_k3_tracks[ST_CA_MAX_VESSELS];
static size_t st_k3_n;
static double st_k3_summary=-1;
static unsigned st_k3_early,st_k3_late,st_k3_ready;
static char st_k3_clearance_reason[128];
/* Failure detail only; no additional terrain sampling or retries. */
static char st_k6_water_failure[192];
static unsigned st_k3_head_on,st_k3_local_head_on,st_k3_gated,st_k3_no_plan;
static unsigned st_k6_remote_head_on,st_k6_outside_tracks;
static XPLMProbeRef st_k6_probe;
static void st_k6_release_probe(void)
{
    if(st_k6_probe){XPLMDestroyProbe(st_k6_probe);st_k6_probe=NULL;}
}
/* A tracked vessel outside the rendering circle may be a candidate. A
 * missing local probe INSIDE that circle is still a local SDK failure.
 * This is eligibility for verification, never presumption of wet scenery. */
static int st_k6_remote_candidate(const active_route_t *a)
{
    if(!st_tracking_km||!st_track_visible(a))return 0;
    double x,y,z;
    XPLMWorldToLocal(a->loc.lat,a->loc.lon,0,&x,&y,&z);
    return isfinite(x)&&isfinite(y)&&isfinite(z)&&
        !indrawrange((float)(x-XPLMGetDataf(ref_view_x)),(float)(z-XPLMGetDataf(ref_view_z)));
}
static int st_k6_commitment(const active_route_t *a)
{
    return a->k3_plan.peer||a->k4_active||a->k5_held;
}
static double st_k3_pair_log_time=-INFINITY;
static const char *st_k3_eligibility(const st_k3_track_t *t,double now,int route_follow);

static void st_k3_log(const char *event,unsigned id,unsigned peer,const char *detail)
{
    char msg[384];
    snprintf(msg,sizeof(msg),"SeaTraffic K3: %s ST-%03u ST-%03u %s\n",event,id,peer,detail?detail:"");
    XPLMDebugString(msg);
}
static void st_k3_restore_nominal(void)
{
    for(active_route_t *a=active_routes;a;a=a->next) {
        if(a->k3_applied) {
            a->loc=a->k3_nominal_loc;
            a->drawinfo=a->k3_nominal_drawinfo;
            a->k3_applied=0;
        }
    }
}
static void st_k3_reset(const char *reason)
{
    int changed=st_k3_pending.active;
    st_k3_pending.active=0;
    st_k6_release_probe();
    for(active_route_t *a=active_routes;a;a=a->next) {
        if(a->k3_plan.peer) {
            changed=1;
            for(int i=0;i<ST_TRAIL_ROUTES;i++)
                if(st_trails[i].owner==a)st_trail_clear(&st_trails[i]);
        }
        memset(&a->k3_plan,0,sizeof(a->k3_plan));
        a->k3_retry_time=0; a->k3_state=0;a->k3_peer_missing=0;a->k6_left_tracking=0;
        a->k3_narrow_peer=0;a->k3_narrow_until=0;
        a->k3_sample_valid=a->k3_sample_ready=0;
        a->k5_request_valid=a->k5_owner=a->k5_log_state=a->k5_held=0;
        a->k5_hold_until=a->k5_order_until=0; a->k5_order_peer=0;
    }
    st_k3_last_scan=-1; st_k3_summary=-1; st_k3_last_now=NAN; st_k3_last_utc=NAN;
    st_k3_pair_log_time=-INFINITY;
    if(changed)st_k3_log("RESET",0,0,reason);
}
static double st_k3_utc(void)
{
    if(ref_schedule_day&&ref_schedule_time) {
        int day=XPLMGetDatai(ref_schedule_day);
        double sec=XPLMGetDataf(ref_schedule_time);
        if(day>=0&&day<=365&&isfinite(sec)&&sec>=0&&sec<86400)
            return day*86400.0+sec;
    }
    return NAN;
}
static int st_k3_nominal(const active_route_t *a,st_ca_vessel_t *v)
{
    if(!a||!a->runtime_id||a->schedule_hidden||!a->ship||!a->route||
       !a->route->path||a->last_node<0||a->last_node>=a->route->pathlen||
       !isfinite(a->loc.lat)||fabs(a->loc.lat)>=89||
       !isfinite(a->loc.lon)||fabs(a->loc.lon)>180) return 0;
    if(st_tracking_km&&!st_track_visible(a)&&!st_k6_commitment(a))return 0;
    if(!(a->settings&&a->settings->schedule_mode)&&!st_tracking_km&&
       !inrange(current_tile,a->route->path[a->last_node]))return 0;
    double length=2*st_vessel_semilen_m(a);
    double beam=a->vessel?a->vessel->beam_m:0;
    if(!isfinite(length)||length<1||length>1900)return 0;
    if(!isfinite(beam)||beam<=0||beam>length)beam=fmax(1,length*0.30);
    double heading=a->journey_profile.valid?a->heading_target:a->drawinfo.heading;
    if(!isfinite(heading)||!isfinite(a->drawinfo.heading))return 0;
    double speed=st_vessel_nominal_speed_mps(a), h=heading*M_PI/180;
    *v=(st_ca_vessel_t){a->loc.lat,a->loc.lon,speed*sin(h),speed*cos(h),
                        a->drawinfo.heading,length,beam,st_effective_deceleration(a)};
    return isfinite(speed)&&speed>=0&&speed<100;
}
static int st_k3_waiting(const active_route_t *a)
{
    return a->journey_waiting||
           (a->last_node==0&&a->direction==-1)||
           (a->last_node==a->route->pathlen-1&&a->direction==1);
}
/* Reconstruct nominal course from positions using the same validated
 * velocity helper as K2. Sample AFTER restoring nominal geometry and
 * updating the route: never feed the starboard excursion back to planning. */
static void st_k3_measure(st_k3_track_t *t,double now)
{
    active_route_t *a=t->a;
    t->reported_speed=hypot(t->v.east_mps,t->v.north_mps);
    t->measured=0;
    if(!a->k3_sample_valid||a->k3_sample_route!=a->route||
       a->k3_sample_direction!=a->direction||now<a->k3_sample_time||
       now-a->k3_sample_time>5) {
        a->k3_sample_valid=a->k3_sample_ready=0;
    }
    if(!a->k3_sample_valid||now-a->k3_sample_time>=K3_SCAN_SEC) {
        double e=0,n=0;
        a->k3_sample_ready=a->k3_sample_valid&&
            st_ca_velocity(a->k3_sample_lat,a->k3_sample_lon,t->v.lat,t->v.lon,
                           now-a->k3_sample_time,
                           fmax(t->reported_speed,a->k3_sample_speed),&e,&n);
        a->k3_sample_east=e;a->k3_sample_north=n;
        a->k3_sample_lat=t->v.lat;a->k3_sample_lon=t->v.lon;
        a->k3_sample_time=now;a->k3_sample_speed=t->reported_speed;
        a->k3_sample_route=a->route;a->k3_sample_direction=a->direction;
        a->k3_sample_valid=1;
    }
    if(a->k3_sample_ready) {
        t->v.east_mps=a->k3_sample_east;t->v.north_mps=a->k3_sample_north;
        t->measured=1;
    }
}
static const char *st_k3_eligibility(const st_k3_track_t *t,double now,int route_follow)
{
    const active_route_t *a=t->a;
    double speed=hypot(t->v.east_mps,t->v.north_mps),cruise=st_vessel_speed_mps(a);
    if(st_tracking_km&&!st_track_visible(a))return "OUTSIDE_TRACKING";
    if(!a->ref_probe&&!st_k6_remote_candidate(a))return "NO_LOCAL_PROBE";
    if(a->k3_plan.peer)return "ENGAGED";
    if(a->k4_active)return "K4_SPEED_CONTROL";
    if(a->k3_retry_time>now)return "RETRY";
    if(st_k3_waiting(a)||a->direction==0)return "WAITING";
    if(!t->measured)return "NO_MEASUREMENT";
    if(speed<2||t->reported_speed<2||t->reported_speed<0.90*cruise)
        return "NOT_CRUISING";
    if(speed<(route_follow?0.65:0.85)*t->reported_speed||speed>1.15*t->reported_speed)
        return "SPEED_MISMATCH";
    double course=atan2(t->v.east_mps,t->v.north_mps)*180/M_PI;
    if(!route_follow&&fabs(remainder(t->v.heading_deg-course,360))>3)return "TURNING";
    return "OK";
}
static int st_k3_eligible(const st_k3_track_t *t,double now,int route_follow)
{
    return strcmp(st_k3_eligibility(t,now,route_follow),"OK")==0;
}
#include "traffic_passing_route.h"
/* Confirm a sufficiently straight remaining route corridor, without
 * crossing a terminal or depending on extrapolating a turn. */
static int st_k3_straight_room(const st_k3_track_t *t,double seconds)
{
    const active_route_t *a=t->a; const route_t *r=a->route;
    const st_ca_vessel_t *v=&t->v;
    double speed=hypot(v->east_mps,v->north_mps);
    if(speed<2)return 0;
    double se=v->east_mps/speed,sn=v->north_mps/speed;
    double needed=speed*seconds+0.5*v->length_m+K3_MINDIST_TERMINAL;
    int end=a->journey_multi_terminal?a->journey_terminal_node:
        (a->direction>0?r->pathlen-1:0);
    if(end<0||end>=r->pathlen)return 0;
    /* Also protect departures. Do not initiate in a terminal's immediate area. */
    for(int i=0;i<2;i++) {
        int n=i?end:(a->direction>0?0:r->pathlen-1);
        double e,q;
        if(!st_ca_displacement(v->lat,v->lon,r->path[n].lat,r->path[n].lon,&e,&q)||
           hypot(e,q)<K3_MINDIST_TERMINAL+0.5*v->length_m)return 0;
    }
    if(a->journey_multi_terminal) {
        size_t tc=route_terminals_count_for_route(r->route_id);
        for(size_t j=0;j<tc;j++) {
            const st_route_terminal_t *term=route_terminals_get_for_route(r->route_id,j);
            if(term&&term->waypoint_index<(unsigned)r->pathlen) {
                int n=(int)term->waypoint_index;double e,q;
                if(!st_ca_displacement(v->lat,v->lon,r->path[n].lat,r->path[n].lon,&e,&q)||
                   hypot(e,q)<K3_MINDIST_TERMINAL+0.5*v->length_m)return 0;
            }
        }
    }
    double previous=0,side_previous=0;
    for(int n=a->last_node+a->direction,steps=0;steps<r->pathlen;steps++,n+=a->direction) {
        if(n<0||n>=r->pathlen)return 0;
        double e,q;
        if(!st_ca_displacement(v->lat,v->lon,r->path[n].lat,r->path[n].lon,&e,&q))return 0;
        double forward=e*se+q*sn,side=e*sn-q*se;
        if(forward<previous-2)return 0;
        /* Interpolate lateral deviation at the end of the proposed corridor. */
        if(forward>=needed&&forward>previous) {
            double blend=(needed-previous)/(forward-previous);
            return fabs(side_previous+(side-side_previous)*blend)<=12;
        }
        if(fabs(side)>12)return 0;
        previous=forward;side_previous=side;
        if(n==end)return 0;
    }
    return 0;
}
/* Report the exact rejection and sample location. A dry hit is the SDK
 * surface classification, not proof that the visible water texture is land. */
static int st_k6_water_reject(const active_route_t *a,const char *reason,
        double lat,double lon,const char *probe_kind,int sdk_result)
{
    snprintf(st_k6_water_failure,sizeof(st_k6_water_failure),
        "%s vessel=ST-%03u lat=%.6f lon=%.6f probe=%s sdk_result=%d",
        reason,a->runtime_id,lat,lon,probe_kind,sdk_result);
    return 0;
}
static int st_k3_wet_point(active_route_t *a,double lat,double lon)
{
    double x,y,z;
    XPLMWorldToLocal(lat,lon,0,&x,&y,&z);
    double viewx=XPLMGetDataf(ref_view_x),viewz=XPLMGetDataf(ref_view_z);
    if(!isfinite(x)||!isfinite(y)||!isfinite(z))
        return st_k6_water_reject(a,"INVALID_COORDINATES",lat,lon,"NONE",-1);
    if(!st_k6_geo_in_tracking(lat,lon))
        return st_k6_water_reject(a,"CORRIDOR_OUTSIDE_TRACKING",lat,lon,"NONE",-1);
    int local=indrawrange((float)(x-viewx),(float)(z-viewz));
    XPLMProbeRef probe=local?a->ref_probe:NULL;
    int independent=!probe;
    const char *kind=independent?"SHARED":"LOCAL";
    if(independent) {
        /* Only the in-coverage corridor may use the one shared,
         * on-demand SDK handle. No new instancing or render probes. */
        if(!st_tracking_km||!st_k6_geo_in_tracking(lat,lon)||
           (!a->ref_probe&&!st_k6_remote_candidate(a)))
            return st_k6_water_reject(a,"PROBE_NOT_ELIGIBLE",lat,lon,"NONE",-1);
        if(!st_k6_probe)st_k6_probe=XPLMCreateProbe(xplm_ProbeY);
        if(!st_k6_probe)
            return st_k6_water_reject(a,"PROBE_CREATE_FAILED",lat,lon,kind,-1);
        probe=st_k6_probe;
    }
    XPLMProbeInfo_t info={0};info.structSize=sizeof(info);
    int result=XPLMProbeTerrainXYZ(probe,(float)x,(float)(y+500),(float)z,&info);
    if(result!=xplm_ProbeHitTerrain)
        return st_k6_water_reject(a,result==xplm_ProbeMissed?"PROBE_MISSED":
            result==xplm_ProbeError?"PROBE_ERROR":"PROBE_UNKNOWN_RESULT",lat,lon,kind,result);
    if(!info.is_wet)
        return st_k6_water_reject(a,"DRY_TERRAIN_HIT",lat,lon,kind,result);
    /* Preserve the existing independent-probe validation exactly. */
    if(independent&&(!isfinite(info.locationX)||!isfinite(info.locationY)||!isfinite(info.locationZ)))
        return st_k6_water_reject(a,"INVALID_PROBE_HIT",lat,lon,kind,result);
    if(independent&&hypot(info.locationX-x,info.locationZ-z)>5)
        return st_k6_water_reject(a,"PROBE_POSITION_MISMATCH",lat,lon,kind,result);
    return 1;
}
/* Five footprint samples: centre and four buffered corners. This is a
 * scenery-water check, not bathymetry or a guarantee of a navigable hull. */
static int st_k3_wet_hull(active_route_t *a,const st_ca_vessel_t *v)
{
    if(!st_k3_wet_point(a,v->lat,v->lon))return 0;
    double h=v->heading_deg*M_PI/180,fe=sin(h),fn=cos(h);
    for(int k=-1;k<=1;k+=2)for(int m=-1;m<=1;m+=2) {
        double f=k*(v->length_m*0.5+12),s=m*(v->beam_m*0.5+12),lat,lon;
        if(!st_pass_translate(v->lat,v->lon,f*fe+s*fn,f*fn-s*fe,&lat,&lon))
            return st_k6_water_reject(a,"HULL_SAMPLE_TRANSLATION_FAILED",v->lat,v->lon,"NONE",-1);
        if(!st_k3_wet_point(a,lat,lon))return 0;
    }
    return 1;
}
static st_k3_track_t *st_k3_find(unsigned id)
{
    for(size_t i=0;i<st_k3_n;i++)if(st_k3_tracks[i].a->runtime_id==id)return &st_k3_tracks[i];
    return NULL;
}
static int st_k3_room(const st_k3_track_t *t,const st_pass_plan_t *p,double seconds)
{
    return p->route_follow?st_k3_path_room(t,seconds):st_k3_straight_room(t,seconds);
}
static int st_k3_pair_clear(const st_k3_track_t *a,const st_pass_plan_t *pa,double pha,
    const st_k3_track_t *b,const st_pass_plan_t *pb,double phb,double seconds,double *minimum)
{
    if((pa&&pa->route_follow)||(pb&&pb->route_follow)||a->a->k4_active||b->a->k4_active)
        return st_k3_path_clear(a,pa,pha,b,pb,phb,seconds,minimum);
    return st_pass_trajectories_clear(&a->v,pa,pha,&b->v,pb,phb,seconds,minimum);
}
#include "traffic_speed_runtime.h"
#ifndef ST_K5_LEGACY_TEST
#include "traffic_berth_runtime.h"
#endif
/* Conservative moving-envelope validation for all current traffic, including
 * stationary vessels and any already-engaged passing plans. */
static int st_k3_validate_traffic(const st_k3_track_t *a,const st_pass_plan_t *pa,double ph_a,
    const st_k3_track_t *b,const st_pass_plan_t *pb,double ph_b,double duration,double *minimum)
{
    if(!st_k3_pair_clear(a,pa,ph_a,b,pb,ph_b,duration,minimum)) {
        snprintf(st_k3_clearance_reason,sizeof(st_k3_clearance_reason),"paired hull/path clearance not verified");
        return 0;
    }
    for(size_t i=0;i<st_k3_n;i++) {
        st_k3_track_t *t=&st_k3_tracks[i];
        if(t==a||t==b)continue;
        const st_pass_plan_t *other=t->a->k3_plan.peer?&t->a->k3_plan:NULL;
        double phase=other?st_k3_path_phase(t,other):0;
        if(!st_k3_pair_clear(a,pa,ph_a,t,other,phase,duration,NULL)||
           !st_k3_pair_clear(b,pb,ph_b,t,other,phase,duration,NULL)) {
            if(st_k4_yield_for_pass(t,a,pa,b,pb,duration,st_k3_last_now)&&
               st_k3_pair_clear(a,pa,ph_a,t,other,phase,duration,NULL)&&
               st_k3_pair_clear(b,pb,ph_b,t,other,phase,duration,NULL))continue;
            snprintf(st_k3_clearance_reason,sizeof(st_k3_clearance_reason),
                "third-vessel clearance not verified: ST-%03u[%.8s]",t->a->runtime_id,t->a->route->route_id);
            return 0;
        }
    }
    return 1;
}
static void st_k3_block(st_k3_track_t *a,st_k3_track_t *b,double now,const char *reason)
{
    if(a)a->a->k3_retry_time=now+K3_RETRY_SEC;
    if(b)b->a->k3_retry_time=now+K3_RETRY_SEC;
    st_k3_log("BLOCKED",a?a->a->runtime_id:st_k3_pending.id[0],
               b?b->a->runtime_id:st_k3_pending.id[1],reason);
    st_k3_pending.active=0;
    st_k6_release_probe();
}
static int st_k3_narrow_requested(const st_k3_track_t *a,const st_k3_track_t *b,double now)
{
    return a->a->k3_narrow_peer==b->a->runtime_id&&a->a->k3_narrow_until>now&&
           b->a->k3_narrow_peer==a->a->runtime_id&&b->a->k3_narrow_until>now;
}
/* A larger unverified plan must never be executed. Allow one return to the
 * K3c target for this pair only, with complete independent clearance tests. */
static int st_k3_retry_narrow(st_k3_track_t *a,st_k3_track_t *b,
                             const st_pass_plan_t *p,double now,const char *reason)
{
    if(!a||!b||!p->route_follow||p->target<=st_k3_route_min_target(a,b)+0.1||
       st_k3_narrow_requested(a,b,now))return 0;
    a->a->k3_narrow_peer=b->a->runtime_id;b->a->k3_narrow_peer=a->a->runtime_id;
    a->a->k3_narrow_until=b->a->k3_narrow_until=now+K3_NARROW_SEC;
    a->a->k3_retry_time=b->a->k3_retry_time=now+K3_SCAN_SEC;
    char detail[288];
    snprintf(detail,sizeof(detail),"wide=%.1fm retry=%.1fm reason=%s; reverify required",
        p->target,st_k3_route_min_target(a,b),reason);
    st_k3_log("FALLBACK",a->a->runtime_id,b->a->runtime_id,detail);
    st_k3_pending.active=0;
    st_k6_release_probe();
    return 1;
}
/* Conservative lower bound on the gap between the two actual oriented
 * rectangular hull envelopes. It is a projected gap, not model-mesh
 * distance: max of gaps on all four separating axes, clamped at zero. */
static double st_k3_hull_gap(const st_k3_track_t *a,const st_k3_track_t *b,double e,double n)
{
    double ha=a->a->drawinfo.heading*M_PI/180,hb=b->a->drawinfo.heading*M_PI/180;
    double ah[2]={sin(ha),cos(ha)},ar[2]={cos(ha),-sin(ha)};
    double bh[2]={sin(hb),cos(hb)},br[2]={cos(hb),-sin(hb)};
    const double *axes[4]={ah,ar,bh,br};
    double gap=0;
    for(int i=0;i<4;i++) {
        double x=axes[i][0],y=axes[i][1];
        double extent=0.5*(a->v.length_m*fabs(x*ah[0]+y*ah[1])+
                           a->v.beam_m*fabs(x*ar[0]+y*ar[1])+
                           b->v.length_m*fabs(x*bh[0]+y*bh[1])+
                           b->v.beam_m*fabs(x*br[0]+y*br[1]));
        gap=fmax(gap,fabs(e*x+n*y)-extent);
    }
    return gap;
}
static void st_k3_pending_step(double now)
{
    if(!st_k3_pending.active)return;
    st_k3_pending_t *p=&st_k3_pending;
    st_k3_track_t *a=st_k3_find(p->id[0]),*b=st_k3_find(p->id[1]);
    if(!a||!b||!st_k3_eligible(a,now,p->plan[0].route_follow)||!st_k3_eligible(b,now,p->plan[1].route_follow)) {
        char detail[192];
        snprintf(detail,sizeof(detail),"CANDIDATE_CHANGED gate=%s/%s",
            a?st_k3_eligibility(a,now,p->plan[0].route_follow):"TRACK_UNAVAILABLE",
            b?st_k3_eligibility(b,now,p->plan[1].route_follow):"TRACK_UNAVAILABLE");
        st_k3_block(a,b,now,detail);return;
    }
    double pha=st_k3_path_phase(a,&p->plan[0]),
           phb=st_k3_path_phase(b,&p->plan[1]);
    if(!isfinite(pha)||!isfinite(phb)||pha> -0.2||phb> -0.2) {
        st_k3_block(a,b,now,"verification did not finish before manoeuvre start");return;
    }
    /* Bound terrain-query work per flight-loop invocation. */
    for(int k=0;k<K3_PROBE_STATIONS_PER_FRAME&&p->side<2;k++) {
        st_ca_vessel_t v;
        st_k3_track_t *t=p->side?b:a;
        st_k3_track_t original=*t;
        original.v=p->original[p->side];original.route_m=p->route_m[p->side];
        original.reported_speed=p->plan[p->side].speed;
        int predicted=st_k3_predict_pose(&original,&p->plan[p->side],
                           p->phase[p->side],p->next_t,&v);
        if(!predicted||!st_k3_wet_hull(t->a,&v)) {
            if(!predicted)snprintf(st_k6_water_failure,sizeof(st_k6_water_failure),
                "PREDICTED_POSE_FAILED vessel=ST-%03u future=%.1fs",t->a->runtime_id,p->next_t);
            if(!st_k3_retry_narrow(a,b,&p->plan[0],now,st_k6_water_failure))
                st_k3_block(a,b,now,st_k6_water_failure);
            return;
        }
        p->probes+=5;
        if(p->next_t>=p->duration) {p->side++;p->next_t=0;}
        else p->next_t=fmin(p->duration,p->next_t+p->stride);
    }
    if(p->side<2)return;
    double minimum;
    double remaining=fmax(p->plan[0].release+p->plan[0].ramp-pha,
                          p->plan[1].release+p->plan[1].ramp-phb);
    if((!p->plan[0].route_follow&&fabs(remainder(a->v.heading_deg-p->plan[0].heading,360))>3)||
       (!p->plan[1].route_follow&&fabs(remainder(b->v.heading_deg-p->plan[1].heading,360))>3)||
       !st_k3_room(a,&p->plan[0],remaining)||!st_k3_room(b,&p->plan[1],remaining)) {
        if(!st_k3_retry_narrow(a,b,&p->plan[0],now,"route or cruise corridor changed during verification"))
            st_k3_block(a,b,now,"route or cruise corridor changed during verification");
        return;
    }
    if(!st_k3_validate_traffic(a,&p->plan[0],pha,b,&p->plan[1],phb,remaining,&minimum)) {
        if(!st_k3_retry_narrow(a,b,&p->plan[0],now,st_k3_clearance_reason))
            st_k3_block(a,b,now,st_k3_clearance_reason);
        return;
    }
    a->a->k3_plan=p->plan[0];b->a->k3_plan=p->plan[1];
    a->a->k3_plan.peer=b->a->runtime_id;b->a->k3_plan.peer=a->a->runtime_id;
    a->a->k3_state=b->a->k3_state=0;
    a->a->k6_left_tracking=b->a->k6_left_tracking=0;
    a->a->k3_peer_missing=b->a->k3_peer_missing=0;
    a->a->k3_min_range=b->a->k3_min_range=INFINITY;
    a->a->k3_min_hull_gap=b->a->k3_min_hull_gap=INFINITY;
    char detail[256];
    double preferred=p->plan[0].route_follow?st_k3_route_preferred_target(a,b):p->plan[0].target;
    const char *clearance=p->plan[0].route_follow?
        st_k3_route_clearance_label(p->plan[0].target,preferred,st_k3_narrow_requested(a,b,now)):"STRAIGHT";
    snprintf(detail,sizeof(detail),"starboard=%.1fm each predicted_min=%.1fm ramp=%.1fs water_samples=%u same_route=%d mode=%s clearance=%s preferred=%.1fm recover_in=%.1fs coverage=%s",
        p->plan[0].target,minimum,p->plan[0].ramp,p->probes,a->a->route==b->a->route,p->plan[0].route_follow?"ROUTE":"STRAIGHT",
        clearance,preferred,remaining,(a->a->ref_probe&&b->a->ref_probe)?"LOCAL":"TRACKED");
    a->a->k3_narrow_peer=b->a->k3_narrow_peer=0;
    a->a->k3_narrow_until=b->a->k3_narrow_until=0;
    st_k3_log("COMMITTED",a->a->runtime_id,b->a->runtime_id,detail);
    p->active=0;
    st_k6_release_probe();
}
static void st_k3_scan(double now)
{
    if(st_k3_pending.active)return;
    st_k3_early=st_k3_late=st_k3_ready=0;
    st_k3_head_on=st_k3_local_head_on=st_k3_gated=st_k3_no_plan=st_k6_remote_head_on=0;
    int best_local=0;
    st_k3_track_t *a=NULL,*b=NULL;
    st_pass_plan_t pa={0},pb={0};
    st_ca_prediction_t best={0}; best.entry_sec=INFINITY;
    int log_pairs=now-st_k3_pair_log_time>=10, budget=8;
    if(log_pairs)st_k3_pair_log_time=now;
    /* Detect first, then evaluate manoeuvre eligibility. Report exactly
     * why a measured head-on encounter cannot be passed. */
    for(size_t i=0;i<st_k3_n;i++)if(st_k3_tracks[i].measured) {
        for(size_t j=i+1;j<st_k3_n;j++)if(st_k3_tracks[j].measured) {
            st_k3_track_t *x=&st_k3_tracks[i],*y=&st_k3_tracks[j];
            st_ca_prediction_t p;
            int route_follow=st_k3_route_encounter(x,y,&p);
            if(!route_follow&&(!st_ca_predict(&x->v,&y->v,&p)||p.kind!=ST_CA_HEAD_ON))continue;
            ++st_k3_head_on;
            if(x->a->ref_probe||y->a->ref_probe)++st_k3_local_head_on;
            else {
                ++st_k6_remote_head_on;
                if(!st_tracking_km)continue;
            }
            const char *gx=st_k3_eligibility(x,now,route_follow),*gy=st_k3_eligibility(y,now,route_follow);
            st_pass_plan_t xp,yp;
            st_pass_result_t result=ST_PASS_NO;
            const char *status="GATED";
            if(strcmp(gx,"OK")||strcmp(gy,"OK"))++st_k3_gated;
            else {
                result=route_follow?st_k3_route_make(x,y,&p,st_k3_narrow_requested(x,y,now),&xp,&yp):st_pass_make(&x->v,&y->v,&p,&xp,&yp);
                st_k3_early+=result==ST_PASS_EARLY;st_k3_late+=result==ST_PASS_LATE;
                st_k3_ready+=result==ST_PASS_READY;st_k3_no_plan+=result==ST_PASS_NO;
                status=result==ST_PASS_EARLY?"EARLY":result==ST_PASS_LATE?"LATE":
                       result==ST_PASS_READY?"READY":"PLANNER_REJECTED";
            }
            if(log_pairs&&budget>0&&(st_collision_diagnostics||
                result==ST_PASS_LATE||!strcmp(status,"PLANNER_REJECTED"))) {
                char detail[256];
                char distance[50];
                if(route_follow)snprintf(distance,sizeof(distance),"along_gap=%.1fm",x->a->direction*(y->route_m-x->route_m));
                else snprintf(distance,sizeof(distance),"CPA=%.1fm",p.cpa_m);
                snprintf(detail,sizeof(detail),"%.8s/%.8s %s mode=%s gate=%s/%s range=%.1fm %s entry=%.1fs speed=%.2f/%.2fkn heading=%.1f/%.1f",
                    x->a->route->route_id,y->a->route->route_id,status,route_follow?"ROUTE":"STRAIGHT",gx,gy,p.range_m,distance,p.entry_sec,
                    hypot(x->v.east_mps,x->v.north_mps)*3600/1852,
                    hypot(y->v.east_mps,y->v.north_mps)*3600/1852,x->v.heading_deg,y->v.heading_deg);
                st_k3_log("PAIR",x->a->runtime_id,y->a->runtime_id,detail);
                --budget;
            }
            int local=x->a->ref_probe&&y->a->ref_probe;
            if(result==ST_PASS_READY&&(!a||local>best_local||
                (local==best_local&&p.entry_sec<best.entry_sec))) {
                a=x;b=y;pa=xp;pb=yp;best=p;best_local=local;
            }
        }
    }
    if(!a||!b)return;
    double pha=st_k3_path_phase(a,&pa),phb=st_k3_path_phase(b,&pb);
    double duration=fmax(pa.release+pa.ramp-pha,pb.release+pb.ramp-phb);
    unsigned ai=a->a->runtime_id,bi=b->a->runtime_id;
    st_k3_pending.id[0]=ai;st_k3_pending.id[1]=bi;
    if(!isfinite(duration)||duration>450||!st_k3_room(a,&pa,duration)||!st_k3_room(b,&pb,duration)) {
        const char *reason=pa.route_follow?"insufficient route-following cruise corridor":"insufficient straight non-terminal route corridor";
        if(!st_k3_retry_narrow(a,b,&pa,now,reason))st_k3_block(a,b,now,reason);
        return;
    }
    if(!st_k3_validate_traffic(a,&pa,pha,b,&pb,phb,duration,NULL)) {
        if(!st_k3_retry_narrow(a,b,&pa,now,st_k3_clearance_reason))
            st_k3_block(a,b,now,st_k3_clearance_reason);
        return;
    }
    st_k3_pending=(st_k3_pending_t){
        .active=1,.id={ai,bi},.original={a->v,b->v},.plan={pa,pb},.phase={pha,phb},
        .route_m={a->route_m,b->route_m},.duration=duration,
        .stride=pa.route_follow?fmin(3.0,20/fmax(pa.speed,pb.speed)):fmin(10,125/fmax(pa.speed,pb.speed)),.side=0,.next_t=0};
}
/* One exit event per vessel/committed pass, using the actual adjusted
 * geographic pose used by telemetry. No new tracking or probe work. */
static void st_k6_note_coverage_exit(active_route_t *a)
{
    if(!st_tracking_km||!a->k3_plan.peer||a->k6_left_tracking||st_track_visible(a))return;
    a->k6_left_tracking=1;
    char detail[128];
    snprintf(detail,sizeof(detail),"tracking_km=%d pos=%.6f,%.6f committed recovery retained",
        st_tracking_km,a->loc.lat,a->loc.lon);
    st_k3_log("COVERAGE_EXIT",a->runtime_id,a->k3_plan.peer,detail);
}
static void st_k3_tick(void)
{
    double now=XPLMGetDataf(ref_monotonic),utc=st_k3_utc();
    if(!isfinite(now))return;
    double dt=now-st_k3_last_now,du=utc-st_k3_last_utc;
    if(isfinite(du)&&fabs(du)>364*86400.0)du=remainder(du,365*86400.0);
    if(isfinite(st_k3_last_now)&&(dt<0||dt>5||
        (isfinite(utc)!=isfinite(st_k3_last_utc))||(isfinite(du)&&fabs(du-dt)>5)))
        st_k3_reset("clock discontinuity or flight-loop gap");
    st_k3_last_now=now;st_k3_last_utc=utc;
    st_k3_n=0;st_k6_outside_tracks=0;
    for(active_route_t *a=active_routes;a&&st_k3_n<ST_CA_MAX_VESSELS;a=a->next) {
        if(st_k3_nominal(a,&st_k3_tracks[st_k3_n].v)) {
            st_k3_tracks[st_k3_n].a=a;
            st_k3_measure(&st_k3_tracks[st_k3_n],now);
            st_k3_route_current(&st_k3_tracks[st_k3_n],now);
            st_k3_n++;
        } else {
            if(st_tracking_km&&!a->schedule_hidden&&!st_track_visible(a))++st_k6_outside_tracks;
            a->k3_sample_valid=a->k3_sample_ready=0;
            if(a->k3_plan.peer) {
                st_k3_log("ABORTED",a->runtime_id,a->k3_plan.peer,"nominal track unavailable or hidden");
                memset(&a->k3_plan,0,sizeof(a->k3_plan));a->k3_state=0;
            }
        }
    }
    if(st_k3_last_scan<0||now-st_k3_last_scan>=K3_SCAN_SEC) {
        st_k3_scan(now);st_k3_last_scan=now;
    }
    if(st_collision_diagnostics&&(st_k3_summary<0||now-st_k3_summary>=30)) {
        unsigned eligible=0,engaged=0,local=0,measured=0;
        for(size_t i=0;i<st_k3_n;i++) {
            eligible+=st_k3_eligible(&st_k3_tracks[i],now,st_k3_tracks[i].route_valid)!=0;
            engaged+=st_k3_tracks[i].a->k3_plan.peer!=0;
            local+=st_k3_tracks[i].a->ref_probe!=NULL;
            measured+=st_k3_tracks[i].measured!=0;
        }
        char msg[384];
        snprintf(msg,sizeof(msg),"SeaTraffic K3: SUMMARY tracks=%zu measured=%u local_probes=%u eligible=%u engaged=%u head_on=%u local_head_on=%u gated=%u planner_no=%u early=%u late=%u ready=%u pending=%d remote_head_on=%u outside_tracks=%u\n",
           st_k3_n,measured,local,eligible,engaged,st_k3_head_on,st_k3_local_head_on,
           st_k3_gated,st_k3_no_plan,st_k3_early,st_k3_late,st_k3_ready,st_k3_pending.active,st_k6_remote_head_on,st_k6_outside_tracks);
        XPLMDebugString(msg);st_k3_summary=now;
    }
    st_k3_pending_step(now);
    st_k4_scan(now);
    st_k5_scan(now);
    /* Execute the already-validated trajectory from geographic progress,
     * never from the prior adjusted pose. Restore nominal inputs next frame. */
    for(size_t i=0;i<st_k3_n;i++) {
        st_k3_track_t *t=&st_k3_tracks[i];active_route_t *a=t->a;
        st_pass_plan_t *p=&a->k3_plan;
        if(!p->peer)continue;
        double ph=st_k3_path_phase(t,p);
        if(!isfinite(ph)||ph< -20||st_k3_waiting(a)) {
            st_k3_log("RESET",a->runtime_id,p->peer,"journey changed or reached terminal");
            memset(p,0,sizeof(*p));a->k3_state=0;continue;
        }
        if(ph>=p->release+p->ramp) {
            st_k6_note_coverage_exit(a);
            const char *coverage=!st_tracking_km?"LEGACY":st_track_visible(a)?"TRACKED":"OUTSIDE_TRACKING";
            char detail[200];
            if(isfinite(a->k3_min_range)&&isfinite(a->k3_min_hull_gap))
                snprintf(detail,sizeof(detail),"original route recovered min_centre=%.1fm hull_gap_lb=%.1fm peer_track_lost=%d coverage=%s left_tracking=%d",
                    a->k3_min_range,a->k3_min_hull_gap,a->k3_peer_missing,coverage,a->k6_left_tracking);
            else snprintf(detail,sizeof(detail),"original route recovered min_centre=unavailable hull_gap_lb=unavailable peer_track_lost=%d coverage=%s left_tracking=%d",
                    a->k3_peer_missing,coverage,a->k6_left_tracking);
            st_k3_log("COMPLETE",a->runtime_id,p->peer,detail);
            memset(p,0,sizeof(*p));a->k3_state=0;continue;
        }
        int state=ph<=0?0:ph<p->ramp?1:ph<=p->release?2:3;
        if(state!=a->k3_state) {
            char detail[128];const char *info=NULL;
            if(state==3) {
                if(isfinite(a->k3_min_range)&&isfinite(a->k3_min_hull_gap))
                    snprintf(detail,sizeof(detail),"observed_min_centre=%.1fm hull_gap_lb=%.1fm return_in=%.1fs peer_track_lost=%d",
                        a->k3_min_range,a->k3_min_hull_gap,fmax(0,p->release+p->ramp-ph),a->k3_peer_missing);
                else snprintf(detail,sizeof(detail),"observed_min_centre=unavailable hull_gap_lb=unavailable peer_track_lost=%d",a->k3_peer_missing);
                info=detail;
            }
            st_k3_log(state==1?"DEVIATING":state==2?"PASSING":"RECOVERING",
                      a->runtime_id,p->peer,info);a->k3_state=state;
        }
        if(ph<=0)continue;
        st_ca_vessel_t v, nominal=t->v;
        double measured_speed=hypot(nominal.east_mps,nominal.north_mps);
        if(measured_speed>0.1) {
            nominal.east_mps*=t->reported_speed/measured_speed;
            nominal.north_mps*=t->reported_speed/measured_speed;
        }
        double nominal_course=atan2(nominal.east_mps,nominal.north_mps)*180/M_PI;
        if(p->route_follow) {
            if(!st_k3_path_pose(t,p,t->route_m,t->reported_speed,&v,&nominal_course))continue;
        } else if(!st_pass_apply(&nominal,p,ph,&v))continue;
        a->k3_nominal_loc=a->loc;a->k3_nominal_drawinfo=a->drawinfo;
        a->loc.lat=v.lat;a->loc.lon=v.lon;
        double x,y,z;
        XPLMWorldToLocal(v.lat,v.lon,a->altmsl,&x,&y,&z);
        if(!isfinite(x)||!isfinite(y)||!isfinite(z)){a->loc=a->k3_nominal_loc;continue;}
        a->drawinfo.x=x;a->drawinfo.y=y;a->drawinfo.z=z;
        /* Preserve existing smoothed nominal visual yaw, add continuous
         * tangent correction from the lateral velocity. */
        double corr=remainder(v.heading_deg-nominal_course,360);
        a->drawinfo.heading=(float)remainder(a->drawinfo.heading+corr+360,360);
        if(a->drawinfo.heading<0)a->drawinfo.heading+=360;
        a->k3_adjusted_speed_mps=hypot(v.east_mps,v.north_mps);
        a->k3_applied=1;
    }

    for(size_t i=0;i<st_k3_n;i++) {
        active_route_t *a=st_k3_tracks[i].a;
        if(!a->k3_plan.peer)continue;
        st_k6_note_coverage_exit(a);
        st_k3_track_t *other=st_k3_find(a->k3_plan.peer);
        if(!other) {
            if(!a->k3_peer_missing)st_k3_log("PEER_LOST",a->runtime_id,a->k3_plan.peer,"separation measurement incomplete; continue verified route recovery");
            a->k3_peer_missing=1;
            continue;
        }
        double e,n;
        if(st_ca_displacement(a->loc.lat,a->loc.lon,other->a->loc.lat,other->a->loc.lon,&e,&n)) {
            a->k3_min_range=fmin(a->k3_min_range,hypot(e,n));
            a->k3_min_hull_gap=fmin(a->k3_min_hull_gap,st_k3_hull_gap(&st_k3_tracks[i],other,e,n));
        }
    }
}
