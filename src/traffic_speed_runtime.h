/* K4 speed-only coordination. Included by the K3 adapter after pose helpers.
 * Local initiation; tracked remote ships may remain in an existing slowdown.
 * No terrain probing or lateral offset is introduced by this controller. */
#define K4_SCAN_SEC 4.0
#define K4_HORIZON 330.0
#define K4_STEP 3.0
#define K4_MAX_SWEEPS 64
typedef struct {
    const st_k3_track_t *t;
    const st_pass_plan_t *plan;
    double phase;
} st_k4_preview_t;
typedef struct {
    const st_k3_track_t *subject,*pair_a,*pair_b;
    const st_pass_plan_t *plan_a,*plan_b;
    double duration;
    unsigned peer;
    int *budget;
} st_k4_context_t;
static double st_k4_last_scan=-INFINITY,st_k4_last_summary=-INFINITY;
static unsigned st_k4_cursor,st_k4_unresolved,st_k4_sweeps;
static double st_k4_last_unresolved=-INFINITY;
static int st_k4_reserved(const st_k3_track_t *t)
{
    unsigned id=t->a->runtime_id;
    if(t->a->k5_control || t->a->k3_plan.peer || (st_k3_pending.active&&
        (id==st_k3_pending.id[0]||id==st_k3_pending.id[1])))return 1;
    /* Give an approaching local K3 pair priority even before the water
     * probe reservation is created. Do not lock a previously speed-limited
     * vessel out of its own recovery. */
    if(t->a->k4_active||(!t->a->ref_probe&&!st_k6_remote_candidate(t->a))||!t->route_valid||!t->measured)return 0;
    for(size_t i=0;i<st_k3_n;i++) {
        const st_k3_track_t *other=&st_k3_tracks[i];
        st_ca_prediction_t p;
        if(other!=t&&(other->a->ref_probe||st_k6_remote_candidate(other->a))&&!other->a->k4_active&&other->measured&&
           st_k3_route_encounter(t,other,&p)&&p.entry_sec<K4_HORIZON&&
           t->reported_speed>=0.9*st_vessel_speed_mps(t->a)&&
           other->reported_speed>=0.9*st_vessel_speed_mps(other->a))return 1;
    }
    return 0;
}
static int st_k4_opposing(const st_k3_track_t *a,const st_k3_track_t *b)
{
    return a->a->route==b->a->route&&a->a->direction==-b->a->direction;
}
static int st_k4_eligible(const st_k3_track_t *t)
{
    const active_route_t *a=t->a;
    if(a->k5_control||!t->route_valid||!t->measured||st_k4_reserved(t)||st_k3_waiting(a))return 0;
    if(a->k4_active)return 1;
    if(!st_track_visible(a)||(!a->ref_probe&&!st_tracking_km))return 0;
    double speed=st_vessel_speed_mps(a), buffer=K3_MINDIST_TERMINAL+t->v.length_m*0.5;
    return t->reported_speed>=0.995*speed&&speed>=2&&
        a->direction*(t->route_m-t->route_departure_m)>buffer&&
        a->direction*(t->route_cruise_end_m-t->route_m)>buffer;
}
static st_k4_preview_t st_k4_preview(const st_k3_track_t *t,const st_k4_context_t *c)
{
    const st_pass_plan_t *p=t->a->k3_plan.peer?&t->a->k3_plan:NULL;
    if(c&&t==c->pair_a)p=c->plan_a;
    if(c&&t==c->pair_b)p=c->plan_b;
    if(!p&&st_k3_pending.active)for(int i=0;i<2;i++)
        if(t->a->runtime_id==st_k3_pending.id[i])p=&st_k3_pending.plan[i];
    return (st_k4_preview_t){t,p,p?st_k3_path_phase(t,p):0};
}
static double st_k4_current_cap(const st_k3_track_t *t)
{
    return t->a->k4_active?t->a->k4_cap:st_vessel_speed_mps(t->a);
}
static int st_k4_preview_cb(const void *v,double cap,double seconds,st_ca_vessel_t *out)
{
    const st_k4_preview_t *p=v;
    if(p->t->a->k5_control)return st_k5_control_pose(p->t->a,cap,seconds,out);
    if(p->plan)return st_k3_predict_pose(p->t,p->plan,p->phase,seconds,out);
    if(!p->t->route_valid)return st_k3_predict_pose(p->t,NULL,0,seconds,out);
    return st_k4_route_pose(p->t,cap,seconds,out);
}
static int st_k4_near(const st_k3_track_t *a,const st_k3_track_t *b,double duration)
{
    double reach=(fmax(a->reported_speed,st_vessel_speed_mps(a->a))+
        fmax(b->reported_speed,st_vessel_speed_mps(b->a)))*duration+
        a->v.length_m+b->v.length_m+400;
    if(fabs(a->v.lat-b->v.lat)*111319.63>reach)return 0;
    double e,n;
    return st_ca_displacement(a->v.lat,a->v.lon,b->v.lat,b->v.lon,&e,&n)&&hypot(e,n)<=reach;
}
static int st_k4_clear(const st_k3_track_t *a,double cap,const st_k3_track_t *b,
    const st_k4_context_t *c,double *entry)
{
    if(entry)*entry=INFINITY;
    double horizon=c->duration;
    if(!st_k4_near(a,b,horizon))return 1;
    if(*c->budget<=0)return -1;
    --*c->budget;++st_k4_sweeps;
    st_k4_preview_t av=st_k4_preview(a,c),bv=st_k4_preview(b,c);
    return st_k4_preview_clear(st_k4_preview_cb,&av,cap,st_k4_preview_cb,&bv,
        st_k4_current_cap(b),horizon,K4_STEP,entry);
}
static int st_k4_all_clear(const void *context,double cap)
{
    const st_k4_context_t *c=context;
    /* Test the principal encounter first, then all relevant third vessels. */
    st_k3_track_t *peer=st_k3_find(c->peer);
    if(peer&&peer!=c->subject) {
        int r=st_k4_clear(c->subject,cap,peer,c,NULL);
        if(r!=1)return r;
    }
    for(size_t i=0;i<st_k3_n;i++) {
        const st_k3_track_t *t=&st_k3_tracks[i];
        if(t==c->subject||t==peer)continue;
        int r=st_k4_clear(c->subject,cap,t,c,NULL);
        if(r!=1)return r;
    }
    return 1;
}
static int st_k4_set_cap(st_k4_context_t *c,double now,const char *reason)
{
    const st_k3_track_t *t=c->subject;active_route_t *a=t->a;
    double cruise=st_vessel_speed_mps(a),selected;
    if(!st_k4_eligible(t))return 0;
    int result=st_k4_choose_cap(cruise,st_k4_all_clear,c,&selected);
    if(result!=1) {
        ++st_k4_unresolved;
        if(now<st_k4_last_unresolved||now-st_k4_last_unresolved>=15) {
            char msg[200];
            snprintf(msg,sizeof(msg),"SeaTraffic K4: UNRESOLVED ST-%03u[%.8s] ST-%03u reason=%s status=%s\n",
                a->runtime_id,a->route->route_id,c->peer,reason,result<0?"PREVIEW_OR_BUDGET":"NO_VERIFIED_CAP");
            XPLMDebugString(msg);st_k4_last_unresolved=now;
        }
        return 0;
    }
    if(!a->k4_active&&selected>=cruise-0.01)return 1;
    int releasing=selected>=cruise-0.01;
    if(!a->k4_active||fabs(selected-a->k4_cap)>0.01||releasing!=a->k4_releasing) {
        char msg[240];
        snprintf(msg,sizeof(msg),"SeaTraffic K4: %s ST-%03u[%.8s] ST-%03u cap=%.2fkn actual=%.2fkn cruise=%.2fkn reason=%s horizon=%.0fs\n",
            releasing?"RESUME":"YIELD",a->runtime_id,a->route->route_id,c->peer,
            selected*3600/1852,t->reported_speed*3600/1852,cruise*3600/1852,reason,c->duration);
        XPLMDebugString(msg);
    }
    if(!a->k4_active) {
        a->k4_speed=t->reported_speed;a->k4_last_now=now;a->k4_last_utc=st_k3_utc();
    }
    a->k4_active=1;a->k4_cap=selected;a->k4_releasing=releasing;a->k4_peer=c->peer;
    return 1;
}
/* Negotiate a third vessel before K3's pending water validation. Both
 * proposed passing paths remain fixed, and all speed candidates are
 * checked against BOTH of them and the other tracked traffic. */
static int st_k4_yield_for_pass(st_k3_track_t *t,const st_k3_track_t *a,
    const st_pass_plan_t *pa,const st_k3_track_t *b,const st_pass_plan_t *pb,
    double seconds,double now)
{
    if(st_k4_opposing(t,a)||st_k4_opposing(t,b))return 0;
    int budget=K4_MAX_SWEEPS;
    st_k4_context_t c={t,a,b,pa,pb,fmax(K4_HORIZON,seconds),a->a->runtime_id,&budget};
    return st_k4_set_cap(&c,now,"PROTECT_PASS");
}
static void st_k4_scan(double now)
{
    if(now<st_k4_last_scan)st_k4_last_scan=st_k4_last_summary=-INFINITY;
    if(now-st_k4_last_scan<K4_SCAN_SEC)return;
    st_k4_last_scan=now;st_k4_sweeps=st_k4_unresolved=0;
    int budget=K4_MAX_SWEEPS,changes=0;
    unsigned active=0;
    /* Re-evaluate held caps against all traffic. A hold is retained unless
     * a new, including cruise, trajectory is actually verified. */
    for(size_t i=0;i<st_k3_n;i++)if(st_k3_tracks[i].a->k4_active)++active;
    for(size_t k=0;k<st_k3_n&&budget>0&&changes<2;k++) {
        size_t i=(k+st_k4_cursor)%st_k3_n;
        st_k3_track_t *a=&st_k3_tracks[i];
        if(!a->a->k4_active||!st_k4_eligible(a))continue;
        st_k4_context_t c={a,NULL,NULL,NULL,NULL,K4_HORIZON,a->a->k4_peer,&budget};
        st_k4_set_cap(&c,now,"RECHECK");++changes;
    }
    /* Use actual route curves for nearby crossings, even if straight-line
     * CPA misses a convergence hidden behind the next turn. */
    for(size_t k=0;k<st_k3_n&&budget>0&&changes<3;k++) {
        size_t i=(k+st_k4_cursor)%st_k3_n;
        st_k3_track_t *a=&st_k3_tracks[i];
        for(size_t j=i+1;j<st_k3_n&&budget>0&&changes<3;j++) {
            st_k3_track_t *b=&st_k3_tracks[j];
            if((!st_tracking_km&&!a->a->ref_probe&&!b->a->ref_probe)||st_k4_opposing(a,b)||
               (!a->measured||!b->measured)||!st_k4_near(a,b,K4_HORIZON))continue;
            int ea=st_k4_eligible(a),eb=st_k4_eligible(b),pa=st_k4_reserved(a),pb=st_k4_reserved(b);
            if(!ea&&!eb)continue;
            st_ca_prediction_t p;
            int straight=st_ca_predict(&a->v,&b->v,&p);
            if(straight&&p.kind==ST_CA_HEAD_ON&&!pa&&!pb)continue;
            st_k4_context_t c={a,NULL,NULL,NULL,NULL,K4_HORIZON,b->a->runtime_id,&budget};
            double entry;
            if(st_k4_clear(a,st_k4_current_cap(a),b,&c,&entry)!=0)continue;
            if(!straight) {
                double align=cos(remainder(a->v.heading_deg-b->v.heading_deg,360)*M_PI/180);
                p.kind=align>0.866?ST_CA_FOLLOWING:ST_CA_CROSSING;
                p.give_way=0;
                if(a->reported_speed<0.25||b->reported_speed<0.25)p.kind=ST_CA_STATIONARY;
            }
            int who=st_k4_yield_choice(&a->v,a->a->runtime_id,ea,pa,
                &b->v,b->a->runtime_id,eb,pb,0,&p);
            if(!who){++st_k4_unresolved;continue;}
            c.subject=who==1?a:b;c.peer=(who==1?b:a)->a->runtime_id;
            if(!st_k4_set_cap(&c,now,pa||pb?"PROTECT_PASS":st_ca_kind_name(p.kind))) {
                /* If the geometric crossing preference is infeasible,
                 * try the other vessel, never a protected passing vessel
                 * or the leader of a following encounter. */
                if(p.kind==ST_CA_CROSSING&&ea&&eb&&!pa&&!pb&&budget>0) {
                    c.subject=who==1?b:a;c.peer=(who==1?a:b)->a->runtime_id;
                    st_k4_set_cap(&c,now,"CROSSING_ALTERNATIVE");
                }
            }
            ++changes;
        }
    }
    if(st_k3_n)st_k4_cursor=(st_k4_cursor+1)%st_k3_n;
    if(st_collision_diagnostics&&(now-st_k4_last_summary>=30||!isfinite(st_k4_last_summary))) {
        char msg[180];
        snprintf(msg,sizeof(msg),"SeaTraffic K4: SUMMARY controlled=%u unresolved=%u swept_checks=%u budget_left=%d\n",
            active,st_k4_unresolved,st_k4_sweeps,budget);
        XPLMDebugString(msg);st_k4_last_summary=now;
    }
}
