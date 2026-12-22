/* K5 private terminal geometry, movement projection and origin admission.
 * Included after the nominal journey engine, before the shared speed clock.
 * Never changes route geometry, terminal settings, or visible vessel position. */
#define K5_REQUEST_SEC 600.0
#define K5_SCAN_SEC 3.0
#define K5_MAX_SWEEPS 24
#define K5_MAX_HORIZON 600.0
#define K5_LEASE_SEC (4*K5_SCAN_SEC)
#define K5_ORDER_MAX_SEC 180.0

static int st_k5_waiting(const active_route_t *a)
{
    return a->journey_multi_terminal?a->journey_waiting:
        ((a->last_node==0&&a->direction==-1)||
         (a->last_node==a->route->pathlen-1&&a->direction==1));
}
static int st_k5_node(const active_route_t *a,int departure)
{
    if(!a->journey_multi_terminal)return (departure?(a->direction>0):(a->direction<0))?0:a->route->pathlen-1;
    if(!departure)return a->journey_terminal_node;
    for(int i=0;i<a->route->pathlen;i++)
        if(fabs(a->journey_distances_m[i]-a->journey_leg.start_m)<0.01)return i;
    return -1;
}
static int st_k5_berth_at(const active_route_t *a,int node,st_k5_berth_t *b)
{
    if(!a||!a->route||node<0||node>=a->route->pathlen||!a->journey_profile.valid)return 0;
    const route_t *r=a->route;
    loc_t anchor=r->path[node];
    double length=2*st_vessel_semilen_m(a),beam=a->vessel?a->vessel->beam_m:0;
    if(beam<=0||beam>length)beam=length*.30;
    if(!isfinite(length)||length<1||length>1900||!isfinite(beam)||beam<=0)return 0;
    active_route_t q=*a;double h=0;
    if(a->journey_multi_terminal) {
        int prev=node-1;
        if(node==0&&a->journey_circular)prev=r->pathlen-2;
        if(prev<0)prev=1;
        h=headingto(r->path[prev],anchor)*180/M_PI;
        q.loc=(dloc_t){anchor.lat,anchor.lon};
        const st_route_terminal_t *t=route_terminals_find(r->route_id,(unsigned)node);
        if(t) {
            if(t->has_berth_heading)h=t->berth_heading_deg;
            q.journey_waiting=1;q.journey_terminal_node=node;
            st_berth_position(&q,0,t);
        }
        *b=(st_k5_berth_t){anchor.lat,anchor.lon,q.loc.lat,q.loc.lon,h,length,beam,
            t&&t->has_berth_heading&&(t->berth_forward_m!=0||t->berth_starboard_m!=0)};
    } else {
        if(node!=0&&node!=r->pathlen-1)return 0;
        q.direction=node==0?-1:1;
        int start,end;
        if(!st_journey_position(&q,q.journey_profile.distance_m,&start,&end))return 0;
        *b=(st_k5_berth_t){anchor.lat,anchor.lon,q.loc.lat,q.loc.lon,q.drawinfo.heading,length,beam,0};
    }
    return 1;
}
static double st_k5_range(double lat,double lon,const st_k5_berth_t *b)
{
    double e,n;
    return st_ca_displacement(lat,lon,b->centre_lat,b->centre_lon,&e,&n)?hypot(e,n):INFINITY;
}
static double st_k5_gate(const st_k5_berth_t *b,const st_motion_profile_t *p)
{
    return st_k5_approach_distance(b->length_m,p->distance_m);
}
static double st_k5_depart_radius(const st_k5_berth_t *b,const st_motion_profile_t *p)
{
    return st_k5_departure_distance(b->length_m,p->distance_m);
}
static double st_k5_wait_sec(const active_route_t *a,int node)
{
    const st_route_terminal_t *t=route_terminals_find(a->route->route_id,(unsigned)node);
    return a->journey_multi_terminal&&t&&t->has_wait?t->wait_sec:LINGER_TIME;
}
static void st_k5_log_event(const active_route_t *a,const char *event,unsigned peer,
                          const char *reason,double cap)
{
    /* Ordinary berth occupancy changes are verbose diagnostics. Keep
     * holds, yields, releases, unresolved and actual conflicts visible. */
    if(!st_collision_diagnostics&&(!strcmp(event,"OCCUPIED")||
        (!strcmp(event,"RELEASED")&&!strcmp(reason,"outside terminal protection"))))return;
    char msg[400];
    snprintf(msg,sizeof(msg),"SeaTraffic K5: %s ST-%03u[%.8s] ST-%03u %s cap=%.2fkn pos=%.6f,%.6f coverage=%s\n",
        event,a->runtime_id,a->route->route_id,peer,reason,cap*3600/1852,
        a->loc.lat,a->loc.lon,a->ref_probe?"LOCAL":"TRACKED");
    XPLMDebugString(msg);
}
/* Actual loop positions are checked as well as resource anchors. A departing
 * vessel remains an owner until it is physically outside the gate. */
static int st_k5_physical_block(const active_route_t *a,const st_k5_berth_t *b)
{
    double len=2*st_vessel_semilen_m(a),beam=a->vessel?a->vessel->beam_m:0;
    if(beam<=0||beam>len)beam=len*.30;
    if(!isfinite(len)||len<1||len>1900||!isfinite(beam)||beam<=0)return 1;
    if(!isfinite(a->loc.lat)||!isfinite(a->loc.lon))return 0;
    if(st_k5_range(a->loc.lat,a->loc.lon,b)>b->length_m+len+100)return 0;
    st_k5_berth_t pose={a->loc.lat,a->loc.lon,a->loc.lat,a->loc.lon,
        a->drawinfo.heading,len,beam,1};
    st_k5_berth_t slot=*b;slot.explicitly_offset=1;
    return st_k5_berths_conflict(&slot,&pose)!=0;
}
static unsigned st_k5_origin_blocker(active_route_t *a,const st_k5_berth_t *origin,double now)
{
    for(active_route_t *b=active_routes;b;b=b->next) {
        if(b==a||!b->runtime_id||!b->ship||!b->route)continue;
        if(b->schedule_hidden) {
            if(b->k5_spawn_pending&&(b->k5_spawn_ticket<a->k5_spawn_ticket||
                (b->k5_spawn_ticket==a->k5_spawn_ticket&&b->runtime_id<a->runtime_id))) {
                st_k5_berth_t other;
                if(st_k5_berth_at(b,st_schedule_origin(b),&other)&&
                   st_k5_berths_conflict(origin,&other)!=0)return b->runtime_id;
            }
            continue;
        }
        if(!b->schedule_clock_valid&&b->settings&&b->settings->schedule_mode)continue;
        if(st_k5_physical_block(b,origin))return b->runtime_id;
        if(!b->journey_profile.valid)continue;
        int target=st_k5_node(b,0),source=st_k5_node(b,1);
        st_k5_berth_t other;
        double elapsed=fmax(0,now-b->journey_start_time);
        if(st_k5_berth_at(b,target,&other)&&st_k5_berths_conflict(origin,&other)!=0) {
            double eta=b->journey_profile.total_time_sec-elapsed;
            /* Reserve a little more than a full departure-clearance time
             * so a new origin departure cannot race an imminent arrival. */
            double clear=st_k5_departure_clearance_sec(st_k5_depart_radius(origin,&a->journey_profile),
                a->journey_profile.peak_speed_mps,a->journey_profile.acceleration_mps2);
            if(st_k5_waiting(b)||eta<=clear+30)return b->runtime_id;
        }
        if(st_k5_berth_at(b,source,&other)&&st_k5_berths_conflict(origin,&other)!=0&&
           (st_k5_range(b->loc.lat,b->loc.lon,&other)<=st_k5_depart_radius(&other,&b->journey_profile)||
            st_k5_physical_block(b,&other)))return b->runtime_id;
    }
    return 0;
}
/* Only an invisible scheduled slot can be queued at its origin. Existing
 * traffic is never removed or shifted to force admission. */
static int st_k5_origin_gate(active_route_t *a,double now,double utc,double *phase)
{
    if(!a->k5_spawn_pending&&*phase>5.0)return 0;
    st_k5_berth_t origin;
    if(!st_k5_berth_at(a,st_schedule_origin(a),&origin))return 0;
    if(!a->k5_spawn_pending&&!st_k6_geo_in_tracking(origin.anchor_lat,origin.anchor_lon))return 0;
    if(!a->k5_spawn_pending){a->k5_spawn_ticket=utc;a->k5_spawn_retry=now;}
    unsigned peer=a->k5_spawn_pending&&now<a->k5_spawn_retry?a->k5_spawn_peer:
        st_k5_origin_blocker(a,&origin,now);
    if(peer) {
        if(!a->k5_spawn_pending||peer!=a->k5_spawn_peer)st_k5_log_event(a,"ORIGIN_QUEUE",peer,"physical berth or approaching traffic",0);
        if(now>=a->k5_spawn_retry)a->k5_spawn_retry=now+K5_SCAN_SEC;
        a->k5_spawn_pending=1;a->k5_spawn_peer=peer;
        /* Trip clock remains at phase zero and retains the departure slot.
         * The vessel has not materialised, so no artificial braking occurs. */
        a->k4_trip.delay_sec+=*phase;*phase=0;
        return 1;
    }
    if(a->k5_spawn_pending)st_k5_log_event(a,"ORIGIN_ADMIT",a->k5_spawn_peer,"berth and departure area clear",0);
    a->k5_spawn_pending=0;a->k5_spawn_peer=0;
    return 0;
}
/* Full-cycle preview including terminal wait, reversal and explicit wrapped
 * legs. This uses existing geometry and berth offsets on a scratch copy.
 * All paths are forecasts, not a guarantee of future traffic decisions. */
typedef struct {
    const active_route_t *a;
    st_ca_vessel_t current;
    double now,phase,cycle,elapsed,extra_hold,remaining_wait;
    int moving;
} st_k5_preview_t;
static int st_k5_preview_init(const active_route_t *a,double now,const st_ca_vessel_t *v,st_k5_preview_t *p)
{
    if(!a->journey_profile.valid||a->schedule_hidden||!a->journey_distances_m||
       !st_continuous_phase((active_route_t *)a,now,&p->phase,&p->cycle)||p->cycle<=0)return 0;
    p->a=a;p->now=now;p->current=*v;
    p->elapsed=fmax(0,now-a->journey_start_time);
    p->moving=!st_k5_waiting(a)&&p->elapsed<a->journey_profile.total_time_sec;
    p->remaining_wait=p->moving?0:fmax(0,a->next_time-now);
    p->extra_hold=!p->moving&&a->k5_held?fmax(0,a->k5_hold_until-now-p->remaining_wait):0;
    return 1;
}
static int st_k5_preview_pose(const void *context,double cap,double seconds,st_ca_vessel_t *out)
{
    const st_k5_preview_t *p=context;const active_route_t *a=p->a;
    if(seconds==0){*out=p->current;return 1;}
    double advance=seconds;
    if(!p->moving)advance-=fmin(p->extra_hold,fmax(0,seconds-p->remaining_wait));
    if(p->moving) {
        const st_motion_profile_t *profile=&a->journey_profile;
        st_k4_motion_t motion={a->journey_speed_mps,cap,profile->acceleration_mps2,profile->deceleration_mps2};
        double d0=st_motion_distance_at_time(profile,p->elapsed);
        st_k4_motion_result_t m;
        if(!st_k4_motion_project(&motion,seconds,&m))return 0;
        double remaining=profile->distance_m-d0;
        if(m.distance_m>=remaining&&p->elapsed+seconds>=profile->total_time_sec) {
            double lo=0,hi=seconds;
            for(int k=0;k<24;k++){
                double mid=(lo+hi)*.5;
                if(!st_k4_motion_project(&motion,mid,&m))return 0;
                if(m.distance_m>=remaining)hi=mid;else lo=mid;
            }
            double arrival=fmax(hi,profile->total_time_sec-p->elapsed);
            advance=seconds-fmax(0,arrival-(profile->total_time_sec-p->elapsed));
        } else if(!st_k4_profile_step(profile,p->elapsed,&motion,seconds,&advance))return 0;
    }
    double phase=fmod(p->phase+advance,p->cycle);
    if(!isfinite(phase)||phase<0)return 0;
    active_route_t q=*a;
    if(st_schedule_walk(&q,phase,p->now+seconds,1)<=0)return 0;
    const st_route_terminal_t *berth=q.journey_multi_terminal?
        route_terminals_find(q.route->route_id,(unsigned)q.journey_terminal_node):NULL;
    if(berth&&berth->has_berth_heading&&(q.journey_waiting||
       q.journey_profile.total_time_sec-fmax(0,p->now+seconds-q.journey_start_time)<=berth->align_sec))
        q.drawinfo.heading=(float)berth->berth_heading_deg;
    if(q.journey_multi_terminal)st_berth_position(&q,p->now+seconds,berth);
    *out=p->current;out->lat=q.loc.lat;out->lon=q.loc.lon;out->heading_deg=q.drawinfo.heading;
    return 1;
}
static int st_k5_control_pose(const active_route_t *a,double cap,double dt,st_ca_vessel_t *out)
{
    double len=2*st_vessel_semilen_m(a),beam=a->vessel?a->vessel->beam_m:0;
    if(beam<=0||beam>len)beam=len*.30;
    st_ca_vessel_t v={.lat=a->loc.lat,.lon=a->loc.lon,.heading_deg=a->drawinfo.heading,
        .length_m=len,.beam_m=beam,.deceleration_mps2=st_effective_deceleration(a)};
    st_k5_preview_t p;
    return st_k5_preview_init(a,XPLMGetDataf(ref_monotonic),&v,&p)&&st_k5_preview_pose(&p,cap,dt,out);
}

/* The dispatcher may extend an already stationary berth dwell for a short
 * verified window. Continuous movement shifts the next-time only just far
 * enough to remain berthed. Scheduled motion adds the exact excess time to
 * its existing delay clock; no position re-anchor or mid-journey teleport. */
static double st_k5_departure_delay(active_route_t *a,double now,int scheduled)
{
    if(!a->k5_held||a->schedule_hidden||!st_k5_waiting(a)||now>=a->k5_hold_until)return 0;
    if(!scheduled) {
        if(now>=a->next_time-.05)a->next_time=now+.10;
        return 0;
    }
    if(!a->schedule_clock_valid||now<a->schedule_last_now)return 0;
    double dt=now-a->schedule_last_now;
    return fmax(0,fmin(dt,now-fmax(a->schedule_last_now,a->next_time-.05)));
}
