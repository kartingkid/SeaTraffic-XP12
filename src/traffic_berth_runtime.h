/* Bounded K5 terminal scan. Runs after K3/K4; shares the K4 physical
 * longitudinal clock. Existing K3 plans and K4 limits are never overwritten. */
typedef struct {
    st_k3_track_t *track;
    int node;
    double gate,elapsed;
} st_k5_live_request_t;
static st_k5_request_t st_k5_requests[ST_K5_MAX_REQUESTS];
static st_k5_reservation_t st_k5_reservations[ST_K5_MAX_REQUESTS];
static st_k5_live_request_t st_k5_live[ST_K5_MAX_REQUESTS];
static double st_k5_last_scan=-INFINITY,st_k5_summary=-INFINITY;
static unsigned st_k5_cursor;
static unsigned st_k5_renewed,st_k5_ordered;
static void st_k5_note(active_route_t *a,double now,int state,unsigned peer,const char *event,const char *detail,double cap)
{
    if(a->k5_log_state!=state||a->k5_log_peer!=peer||now-a->k5_log_time>=60) {
        char context[220];st_k5_berth_t b;st_k3_track_t *other=st_k3_find(peer);
        if(st_k5_berth_at(a,a->k5_request_node,&b))
            snprintf(context,sizeof(context),"%s berth=%.6f,%.6f other=%.8s scope=%s",
                detail,b.anchor_lat,b.anchor_lon,other?other->a->route->route_id:"UNKNOWN",a->ref_probe?"LOCAL":"TRACKED");
        else snprintf(context,sizeof(context),"%s scope=%s",detail,a->ref_probe?"LOCAL":"TRACKED");
        st_k5_log_event(a,event,peer,context,cap);
        a->k5_log_state=state;a->k5_log_peer=peer;a->k5_log_time=now;
    }
}
static int st_k5_live_request(st_k3_track_t *t,double now,st_k5_request_t *r,st_k5_live_request_t *live)
{
    active_route_t *a=t->a;
    if(!st_track_visible(a)&&!a->k5_control&&!a->k5_held)return 0;
    if(!a->journey_profile.valid||!a->journey_distances_m||(a->direction!=1&&a->direction!=-1))return 0;
    int dest=st_k5_node(a,0),source=st_k5_node(a,1),node=dest;
    st_k5_berth_t berth,depart;
    if(!st_k5_berth_at(a,dest,&berth))return 0;
    const st_motion_profile_t *p=&a->journey_profile;
    double elapsed=fmax(0,now-a->journey_start_time),gate=st_k5_gate(&berth,p);
    double distance=st_motion_distance_at_time(p,elapsed);
    int waiting=st_k5_waiting(a);
    int departure=!waiting&&st_k5_berth_at(a,source,&depart)&&
        (st_k5_range(a->loc.lat,a->loc.lon,&depart)<=st_k5_depart_radius(&depart,p)||
         st_k5_physical_block(a,&depart));
    if(departure) {node=source;berth=depart;gate=st_k5_gate(&berth,p);}
    /* Crossing an approach gate does NOT make a vessel a physical owner.
     * Short crossings used to be classified occupied at both ends. */
    int owner=waiting||departure||st_k5_physical_block(a,&berth);
    double gate_time=st_motion_time_at_distance(p,fmax(0,p->distance_m-gate));
    double eta=fmax(0,gate_time-elapsed);
    if(!owner&&eta>K5_REQUEST_SEC&&!a->k5_control){a->k5_request_valid=0;return 0;}
    if(!a->k5_request_valid||a->k5_request_node!=node||a->k5_ticket>now) {
        a->k5_request_valid=1;a->k5_request_node=node;a->k5_ticket=now;
    }
    double clearance=st_k5_departure_clearance_sec(st_k5_depart_radius(&berth,p),
        p->peak_speed_mps,p->acceleration_mps2);
    double service=st_k5_wait_sec(a,node)+clearance+fmax(0,p->total_time_sec-gate_time);
    double clear=INFINITY;
    if(owner) {
        if(waiting)clear=fmax(now,fmax(a->next_time,a->k5_held?a->k5_hold_until:0))+clearance;
        else if(departure)clear=now+st_k5_departure_clearance_sec(
            fmax(0,st_k5_depart_radius(&berth,p)-distance),p->peak_speed_mps,p->acceleration_mps2);
        else clear=now+fmax(0,p->total_time_sec-elapsed)+st_k5_wait_sec(a,node)+clearance;
        if(a->k4_active&&!a->k4_releasing)clear=INFINITY;
        /* Unknown or very slow departures are never released by forecast. */
        if(!waiting&&departure&&t->reported_speed<.1&&elapsed>10)clear=INFINITY;
    }
    *r=(st_k5_request_t){.vessel_id=a->runtime_id,.berth=berth,
       .request_sec=a->k5_ticket,.earliest_entry_sec=now+eta,
       .service_sec=fmin(86400,fmax(1,service)),.occupied=owner,.clear_estimate_sec=clear};
    *live=(st_k5_live_request_t){t,node,gate,elapsed};
    if(owner&&!a->k5_owner)st_k5_log_event(a,"OCCUPIED",0,"physical berth envelope or departure protection",0);
    if(!owner&&a->k5_owner)st_k5_log_event(a,"RELEASED",0,"departing hull clear",0);
    a->k5_owner=owner;
    return 1;
}
static int st_k5_parked_pose(const void *context,double cap,double seconds,st_ca_vessel_t *out)
{
    const st_k5_preview_t *p=context;(void)cap;(void)seconds;
    *out=p->current;out->east_mps=out->north_mps=0;
    return 1;
}
/* Verify the principal blocker first, then every geographically reachable
 * track; no new terrain probes for speed-only or stationary-at-berth control. */
static int st_k5_trajectory_clear_ex(st_k3_track_t *subject,const st_k5_preview_t *p,
    st_k4_preview_fn preview,double cap,double now,double horizon,int *budget,unsigned *blocker,
    const st_k3_track_t *override, const st_k5_preview_t *override_pose,
    st_k4_preview_fn override_fn,double override_cap)
{
    unsigned principal=*blocker;*blocker=0;
    for(int priority=0;priority<2;priority++)for(size_t i=0;i<st_k3_n;i++) {
        st_k3_track_t *other=&st_k3_tracks[i];
        if(other==subject||(priority==0)!=(other->a->runtime_id==principal)||
           !st_k4_near(subject,other,horizon))continue;
        if(*budget<=0)return -1;
        --*budget;
        if(other==override) {
            int r=st_k4_preview_clear(preview,p,cap,override_fn,override_pose,
                override_cap,horizon,K4_STEP,NULL);
            if(r!=1){*blocker=other->a->runtime_id;return r;}
            continue;
        }
        st_k4_preview_t fallback=st_k4_preview(other,NULL);
        st_k5_preview_t q;
        int exact=!fallback.plan&&st_k5_preview_init(other->a,now,&other->v,&q);
        if(!exact&&!fallback.plan&&other->a->journey_profile.valid){*blocker=other->a->runtime_id;return -1;}
        int r=st_k4_preview_clear(preview,p,cap,
            exact?st_k5_preview_pose:st_k4_preview_cb,exact?(void *)&q:(void *)&fallback,
            st_k4_current_cap(other),horizon,K4_STEP,NULL);
        if(r!=1){*blocker=other->a->runtime_id;return r;}
    }
    return 1;
}
static int st_k5_trajectory_clear(st_k3_track_t *subject,const st_k5_preview_t *p,
    st_k4_preview_fn preview,double cap,double now,double horizon,int *budget,unsigned *blocker)
{
    return st_k5_trajectory_clear_ex(subject,p,preview,cap,now,horizon,budget,blocker,NULL,NULL,NULL,0);
}
static int st_k5_cap_clear(st_k3_track_t *subject,double cap,double now,double horizon,int *budget,unsigned *peer)
{
    st_k5_preview_t p;
    if(!st_k5_preview_init(subject->a,now,&subject->v,&p))return -1;
    return st_k5_trajectory_clear(subject,&p,st_k5_preview_pose,cap,now,horizon,budget,peer);
}
/* A bounded lease is a VERIFIED stationary window, not permission to
 * stay indefinitely or to depart without clearance. Renew existing leases
 * before any new departure attempts. */
static int st_k5_dispatchable(const st_k3_track_t *t)
{
    const active_route_t *a=t->a;
    return st_k5_waiting(a)&&!a->schedule_hidden&&(st_track_visible(a)||a->k5_held)&&t->measured&&
        !a->k4_active&&!st_k4_reserved(t);
}
static void st_k5_clear_hold(active_route_t *a)
{
    a->k5_held=0;a->k5_hold_until=a->k5_order_until=0;a->k5_order_peer=0;
}
static void st_k5_update_estimates(double now,size_t n)
{
    for(size_t i=0;i<n;i++) {
        active_route_t *a=st_k5_live[i].track->a;
        if(st_k5_requests[i].occupied&&st_k5_waiting(a)&&isfinite(st_k5_requests[i].clear_estimate_sec)) {
            const st_motion_profile_t *p=&a->journey_profile;
            double clear=st_k5_departure_clearance_sec(st_k5_depart_radius(&st_k5_requests[i].berth,p),
                p->peak_speed_mps,p->acceleration_mps2);
            st_k5_requests[i].clear_estimate_sec=fmax(now,fmax(a->next_time,a->k5_held?a->k5_hold_until:0))+clear;
        }
    }
}
static void st_k5_hold(st_k3_track_t *t,double now,double until,unsigned peer,const char *detail)
{
    active_route_t *a=t->a;
    if(!a->k5_held) {
        a->k5_hold_due=a->next_time;
        st_k5_log_event(a,"DEPARTURE_HOLD",peer,detail,0);
    }
    a->k5_held=1;
    a->k5_hold_until=fmax(a->k5_hold_until,until);
    a->k5_hold_peer=peer;
}
/* Stable ordering: renewal by expiry, then dispatch by original due time
 * and identity. A moving or protected K3/K4 ship is never assigned a hold. */
static int st_k5_before(const active_route_t *a,const active_route_t *b,int renew)
{
    if(renew&&a->k5_hold_until!=b->k5_hold_until)return a->k5_hold_until<b->k5_hold_until;
    if(!renew&&a->k5_held!=b->k5_held)return a->k5_held>b->k5_held;
    double at=a->k5_held?a->k5_hold_due:a->next_time,bt=b->k5_held?b->k5_hold_due:b->next_time;
    return at<bt||(at==bt&&a->runtime_id<b->runtime_id);
}
static size_t st_k5_dispatch_order(size_t *indices,double now,int renew)
{
    size_t n=0;
    for(size_t i=0;i<st_k3_n;i++) {
        active_route_t *a=st_k3_tracks[i].a;
        if(!st_k5_waiting(a)||a->schedule_hidden) {
            if(a->k5_held)st_k5_log_event(a,"DEPARTURE_LEASE_EXPIRED",a->k5_hold_peer,"dwell extension expired; not a verified clearance",0);
            st_k5_clear_hold(a);continue;
        }
        if(renew?(!a->k5_held||a->k5_hold_until-now>2*K5_SCAN_SEC):
                 (!a->k5_held&&a->next_time-now>2*K5_SCAN_SEC))continue;
        size_t j=n++;
        while(j&&st_k5_before(a,st_k3_tracks[indices[j-1]].a,renew)){indices[j]=indices[j-1];--j;}
        indices[j]=i;
    }
    return n;
}
static void st_k5_renew(double now,int *budget,unsigned *unresolved,unsigned *deferred)
{
    size_t order[sizeof(st_k3_tracks)/sizeof(st_k3_tracks[0])];
    size_t n=st_k5_dispatch_order(order,now,1);
    for(size_t i=0;i<n;i++) {
        st_k3_track_t *t=&st_k3_tracks[order[i]];active_route_t *a=t->a;
        if(!st_k5_dispatchable(t)) {
            ++*unresolved;st_k5_note(a,now,20,a->k5_hold_peer,"UNRESOLVED","departure measurement or protected control",0);continue;
        }
        st_k5_preview_t p;
        if(!st_k5_preview_init(a,now,&t->v,&p))continue;
        unsigned peer=a->k5_hold_peer;
        int safe=st_k5_trajectory_clear(t,&p,st_k5_parked_pose,0,now,K5_LEASE_SEC,budget,&peer);
        if(safe==1) {
            st_k5_hold(t,now,now+K5_LEASE_SEC,a->k5_hold_peer,"verified renewed berth wait");
            ++st_k5_renewed;
        } else if(safe<0&&*budget<=0) {
            ++*deferred;st_k5_note(a,now,21,a->k5_hold_peer,"DEFERRED_BUDGET","priority berth lease recheck pending",0);
        }
        /* No unverified extension: retain only the earlier verified window.
         * Dispatch may still find a safe exit if staying becomes unsafe. */
    }
}
static int st_k5_next_departure(st_k3_track_t *t,double now,st_k5_preview_t *p,active_route_t *next,double *horizon)
{
    active_route_t *a=t->a;
    if(!st_k5_dispatchable(t)||!st_k5_preview_init(a,now,&t->v,p)||p->moving)return 0;
    double phase=p->phase+p->remaining_wait+.10;
    if(a->settings&&a->settings->schedule_mode&&phase>=p->cycle)return 0;
    *next=*a;
    if(st_schedule_walk(next,fmod(phase,p->cycle),now+p->remaining_wait+.10,1)<=0||st_k5_waiting(next))return 0;
    if(next->journey_profile.distance_m>fmax(600,fmin(1200,4*t->v.length_m)))return 0;
    *horizon=fmax(12,p->remaining_wait+next->journey_profile.total_time_sec+12);
    if(*horizon>K5_MAX_HORIZON)return 0;
    p->extra_hold=0;
    return 1;
}
/* A due, stationary peer can be deliberately held at ITS existing berth
 * while an older request departs. Commit only after BOTH complete swept
 * trajectories (including third vessels) are clear for the same window.
 * Never order a peer whose berth is the winner's destination. */
static int st_k5_try_order(st_k3_track_t *t,const st_k5_preview_t *p,const active_route_t *next,
    const st_k5_berth_t *destination,double now,double horizon,int *budget,unsigned conflict)
{
    if(horizon>K5_ORDER_MAX_SEC||horizon<K5_LEASE_SEC||*budget<=0)return 0;
    st_k3_track_t *peer=st_k3_find(conflict);
    if(!peer||peer==t||!st_k5_dispatchable(peer))return 0;
    active_route_t *b=peer->a;
    if(b->k5_order_until>now||(!b->k5_held&&b->next_time-now>2*K5_SCAN_SEC))return 0;
    st_k5_preview_t q;active_route_t peer_next;double peer_horizon;
    if(!st_k5_next_departure(peer,now,&q,&peer_next,&peer_horizon))return 0;
    st_k5_berth_t source;
    if(!destination||!st_k5_berth_at(b,st_k5_node(b,0),&source)||
       st_k5_berths_conflict(destination,&source)!=0)return 0;
    unsigned blocking=conflict;
    if(st_k5_trajectory_clear_ex(t,p,st_k5_preview_pose,next->journey_profile.peak_speed_mps,
        now,horizon,budget,&blocking,peer,&q,st_k5_parked_pose,0)!=1)return 0;
    blocking=t->a->runtime_id;
    if(st_k5_trajectory_clear_ex(peer,&q,st_k5_parked_pose,0,now,horizon,budget,&blocking,
        t,p,st_k5_preview_pose,next->journey_profile.peak_speed_mps)!=1)return 0;
    st_k5_hold(peer,now,now+horizon,t->a->runtime_id,"verified ordered departure: wait at existing berth");
    b->k5_order_until=now+horizon;b->k5_order_peer=t->a->runtime_id;
    st_k5_log_event(t->a,"DEPARTURE_ORDERED",b->runtime_id,"verified one-at-a-time departure; peer held at berth",0);
    ++st_k5_ordered;
    return 1;
}
static void st_k5_dispatch(double now,size_t n,int *budget,unsigned *unresolved,unsigned *deferred)
{
    size_t order[sizeof(st_k3_tracks)/sizeof(st_k3_tracks[0])];
    size_t count=st_k5_dispatch_order(order,now,0);
    for(size_t j=0;j<count;j++) {
        st_k3_track_t *t=&st_k3_tracks[order[j]];active_route_t *a=t->a;
        if(a->k5_order_until>now)continue;
        a->k5_order_until=0;a->k5_order_peer=0;
        st_k5_preview_t p;active_route_t next;double horizon;
        if(!st_k5_next_departure(t,now,&p,&next,&horizon))continue;
        unsigned peer=a->k5_hold_peer;
        st_k5_berth_t destination;
        int resource_block=0,valid_destination=st_k5_berth_at(&next,st_k5_node(&next,0),&destination);
        if(valid_destination) {
            double gate=st_k5_gate(&destination,&next.journey_profile);
            double entry=now+p.remaining_wait+st_motion_time_at_distance(&next.journey_profile,
                fmax(0,next.journey_profile.distance_m-gate));
            for(size_t k=0;k<n;k++) {
                const st_k5_request_t *r=&st_k5_requests[k];
                if(r->vessel_id==a->runtime_id||st_k5_berths_conflict(&destination,&r->berth)!=1)continue;
                if((r->occupied&&r->clear_estimate_sec+2*K5_SCAN_SEC>entry)||
                   (!r->occupied&&r->earliest_entry_sec<=entry&&r->earliest_entry_sec+r->service_sec>entry)) {
                    peer=r->vessel_id;resource_block=1;break;
                }
            }
        }
        if(*budget<=0) {
            ++*deferred;
            if(a->k5_held)st_k5_note(a,now,21,peer,"DEFERRED_BUDGET","departure forecast pending",0);
            continue;
        }
        int clear=resource_block?0:st_k5_trajectory_clear(t,&p,st_k5_preview_pose,
            next.journey_profile.peak_speed_mps,now,horizon,budget,&peer);
        unsigned conflict=peer;
        int safe=-1;
        double verified_until=a->k5_hold_until;
        if(clear==0) {
            /* Fund the subject's short stationary check BEFORE speculative
             * ordering, so a failed ordering cannot consume its reserve. */
            if(a->k5_held&&a->k5_hold_until>=now+2*K5_SCAN_SEC)safe=1;
            else {
                safe=st_k5_trajectory_clear(t,&p,st_k5_parked_pose,0,now,K5_LEASE_SEC,budget,&peer);
                if(safe==1)verified_until=now+K5_LEASE_SEC;
            }
            /* When departure paths conflict, attempt a jointly checked
             * ordering, but never against an occupied destination. */
            if(!resource_block&&valid_destination&&
               st_k5_try_order(t,&p,&next,&destination,now,horizon,budget,conflict))clear=1;
        }
        if(clear==1) {
            if(a->k5_held)st_k5_log_event(a,"DEPARTURE_READY",a->k5_hold_peer,"verified short-leg departure",0);
            st_k5_clear_hold(a);
            st_k5_update_estimates(now,n);
            continue;
        }
        if(clear<0) {
            if(*budget<=0){++*deferred;st_k5_note(a,now,21,peer,"DEFERRED_BUDGET","departure sweep budget",0);}
            else {++*unresolved;st_k5_note(a,now,22,peer,"UNRESOLVED","short departure forecast unavailable",0);}
            continue;
        }
        if(safe==1) {
            char detail[125];
            if(valid_destination)snprintf(detail,sizeof(detail),"verified extension at existing berth destination=%.6f,%.6f",destination.anchor_lat,destination.anchor_lon);
            else snprintf(detail,sizeof(detail),"verified short extension at existing berth");
            st_k5_hold(t,now,verified_until,conflict,detail);
            st_k5_update_estimates(now,n);
            if(now-a->k5_hold_due>600) {
                ++*unresolved;st_k5_note(a,now,24,conflict,"UNRESOLVED","extended berth wait; possible shared-approach deadlock",0);
            }
        } else if(safe<0&&*budget<=0) {
            ++*deferred;st_k5_note(a,now,21,conflict,"DEFERRED_BUDGET","stationary berth extension not verified",0);
        } else {
            ++*unresolved;st_k5_note(a,now,23,peer,"UNRESOLVED","departure and continued berth occupancy conflict",0);
        }
    }
}
static void st_k5_set_control(st_k3_track_t *t,double cap,unsigned peer,double now,int release)
{
    active_route_t *a=t->a;
    if(!a->k4_active) {
        a->k4_speed=a->journey_speed_mps;a->k4_last_now=now;a->k4_last_utc=st_k3_utc();
    }
    if(!a->k5_control||fabs(a->k4_cap-cap)>.05||a->k4_releasing!=release)
        st_k5_log_event(a,release?"RESUME":"YIELD",peer,release?"verified approach clear":"reserved berth; verified moving approach",cap);
    a->k4_active=a->k5_control=1;a->k4_releasing=release;a->k4_cap=cap;a->k4_peer=peer;
}
static void st_k5_scan(double now)
{
    if(now<st_k5_last_scan)st_k5_last_scan=st_k5_summary=-INFINITY;
    if(now-st_k5_last_scan<K5_SCAN_SEC)return;
    st_k5_last_scan=now;
    size_t n=0;unsigned owners=0,queued=0,controlled=0,unresolved=0;
    unsigned remote=0,held=0,reservation_conflicts=0,hull_overlaps=0,deferred=0;
    for(size_t i=0;i<st_k3_n&&n<ST_K5_MAX_REQUESTS;i++) {
        active_route_t *a=st_k3_tracks[i].a;
        if(st_k5_live_request(&st_k3_tracks[i],now,&st_k5_requests[n],&st_k5_live[n]))++n;
        else if(a->k5_owner) {a->k5_owner=0;st_k5_log_event(a,"RELEASED",0,"outside terminal protection",0);}
        
    }
    st_k5_renewed=st_k5_ordered=0;
    int budget=K5_MAX_SWEEPS;
    st_k5_renew(now,&budget,&unresolved,&deferred);
    st_k5_update_estimates(now,n);
    int has_control=0,has_approach=0;
    for(size_t i=0;i<n;i++) {
        has_control|=st_k5_live[i].track->a->k5_control!=0;
        has_approach|=!st_k5_requests[i].occupied;
    }
    /* Existing holds have first priority. Preserve up to half the original
     * budget for new moving approaches and existing speed controls. */
    int reserved=(has_control||has_approach)?(int)fmin(K5_MAX_SWEEPS/2,budget):0;
    int dispatch_budget=budget-reserved;
    st_k5_dispatch(now,n,&dispatch_budget,&unresolved,&deferred);
    budget=reserved+dispatch_budget;
    st_k5_update_estimates(now,n);
    if(!st_k5_plan(now,st_k5_requests,n,st_k5_reservations)) {
        XPLMDebugString("SeaTraffic K5: UNRESOLVED invalid terminal request set\n");return;
    }
    /* Count owners once; give existing longitudinal controls priority over
     * new requests within the remaining sweep allowance. */
    for(int priority=0;priority<2;priority++)for(size_t j=0;j<n;j++) {
        size_t i=(j+st_k5_cursor)%n;
        st_k5_request_t *r=&st_k5_requests[i];
        st_k5_reservation_t *reservation=&st_k5_reservations[i];
        st_k5_live_request_t *l=&st_k5_live[i];st_k3_track_t *t=l->track;active_route_t *a=t->a;
        if((priority==0)!=(a->k5_control!=0))continue;
        if(r->occupied) {
            ++owners;
            if(reservation->status==ST_K5_OWNER_CONFLICT) {
                ++unresolved;
                st_k3_track_t *peer=st_k3_find(reservation->blocking_vessel);
                int overlap=peer?st_k5_hulls_overlap(&t->v,&peer->v):-1;
                if(overlap==1){++hull_overlaps;st_k5_note(a,now,30,reservation->blocking_vessel,"HULL_OVERLAP","current oriented hull envelopes overlap",0);}
                else {++reservation_conflicts;st_k5_note(a,now,31,reservation->blocking_vessel,"RESERVATION_CONFLICT",
                    overlap==0?"shared protected berth, current hull rectangles separate":"shared protected berth; hull geometry unknown",0);}
                continue;
            }
            /* Continue ordinary departure/arrival; K5 cap belongs only to
             * a moving approach before the gate. Release after verification. */
        }
        int delayed=!r->occupied&&reservation->entry_sec>r->earliest_entry_sec+K5_SCAN_SEC;
        /* The release estimate is not admission. If a slowed vessel is
         * still waiting on a physical owner or an earlier ticket, retain
         * its current cap rather than alternating between cruise and yield. */
        int blocked=0;unsigned physical_peer=0;
        if(!r->occupied)for(size_t k=0;k<n;k++)if(k!=i&&
           st_k5_berths_conflict(&r->berth,&st_k5_requests[k].berth)==1&&
           (st_k5_requests[k].occupied||
            st_k5_requests[k].request_sec<r->request_sec||
            (st_k5_requests[k].request_sec==r->request_sec&&
             (st_k5_requests[k].earliest_entry_sec<r->earliest_entry_sec||
              (st_k5_requests[k].earliest_entry_sec==r->earliest_entry_sec&&
               st_k5_requests[k].vessel_id<r->vessel_id))))) {
            blocked=1;physical_peer=st_k5_requests[k].vessel_id;break;
        }
        if(delayed)++queued;
        if(!delayed&&!a->k5_control)continue;
        if(!t->measured||a->k3_plan.peer||st_k3_waiting(a)||
           (a->k4_active&&!a->k5_control)||(!a->k5_control&&st_k4_reserved(t))) {
            if(delayed){++unresolved;st_k5_note(a,now,4,reservation->blocking_vessel,"UNRESOLVED",
                !t->measured?"track measurement unavailable":"protected K3/K4 or stationary",0);}
            continue;
        }
        const st_motion_profile_t *p=&a->journey_profile;
        double cap=p->peak_speed_mps,horizon=K4_HORIZON;
        if(delayed) {
            /* Forecast expiry is not admission. Give the scan and actual
             * occupied check another interval of margin. Never stop on the
             * centreline without an independently verified holding corridor. */
            double wait=reservation->entry_sec-now+2*K5_SCAN_SEC;
            if(!isfinite(wait)||wait>K5_MAX_HORIZON) {
                ++unresolved;st_k5_note(a,now,5,reservation->blocking_vessel,"UNRESOLVED","clearance unknown or beyond verified moving horizon",0);continue;
            }
            double gate=p->distance_m-l->gate;
            st_k5_cap_result_t result=st_k5_gate_cap(p,l->elapsed,a->journey_speed_mps,gate,wait,
                fmin(p->peak_speed_mps,fmin(2.0,fmax(.25,.20*p->peak_speed_mps))),0,&cap);
            if(result!=ST_K5_CAP_LIMIT&&result!=ST_K5_CAP_UNCHANGED) {
                ++unresolved;st_k5_note(a,now,6,reservation->blocking_vessel,"UNRESOLVED","no safe moving cap; stop on shared approach prohibited",0);continue;
            }
            horizon=fmax(horizon,wait);
        }
        if(a->k5_control&&blocked)cap=fmin(cap,a->k4_cap);
        if(!a->k5_control&&cap>=p->peak_speed_mps-.01)continue;
        if(budget<=0) {++deferred;continue;}
        unsigned sweep_peer=reservation->blocking_vessel?reservation->blocking_vessel:physical_peer;
        int safe=st_k5_cap_clear(t,cap,now,horizon,&budget,&sweep_peer);
        if(safe!=1) {
            if(safe<0&&budget<=0){++deferred;st_k5_note(a,now,8,sweep_peer,"DEFERRED_BUDGET","moving approach sweep budget",cap);}
            else {++unresolved;st_k5_note(a,now,7,sweep_peer,"UNRESOLVED",safe==0?
                "outgoing/third-vessel swept path conflict":"moving trajectory forecast unavailable",cap);}
            continue;
        }
        st_k5_set_control(t,cap,reservation->blocking_vessel?reservation->blocking_vessel:physical_peer,now,!delayed&&!blocked);
        a->k5_log_state=0;
    }
    if(n)st_k5_cursor=(st_k5_cursor+1)%n;
    for(size_t i=0;i<st_k3_n;i++) {
        const active_route_t *a=st_k3_tracks[i].a;
        controlled+=a->k5_control!=0;remote+=a->k5_control&&!a->ref_probe;
        held+=a->k5_held&&now<a->k5_hold_until&&st_k5_waiting(a);
    }
    if(st_collision_diagnostics&&(now<st_k5_summary||now-st_k5_summary>=30||!isfinite(st_k5_summary))) {
        char msg[360];snprintf(msg,sizeof(msg),
            "SeaTraffic K5: SUMMARY requests=%zu occupied=%u queued=%u controlled=%u remote=%u departures_held=%u reservation_conflicts=%u hull_overlaps=%u unresolved=%u deferred=%u swept_checks=%d renewed=%u ordered=%u\n",
            n,owners,queued,controlled,remote,held,reservation_conflicts,hull_overlaps,unresolved,deferred,K5_MAX_SWEEPS-budget,st_k5_renewed,st_k5_ordered);
        XPLMDebugString(msg);st_k5_summary=now;
    }
}
