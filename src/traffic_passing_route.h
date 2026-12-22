/* K3c shared-route preview. Private adapter, uses existing journey geometry
 * and motion functions without changing the source waypoints or live state. */
#define K3_ROUTE_LEAD 10.0
#define K3_ROUTE_HORIZON 360.0
#define K3_ROUTE_TANGENT 100.0

static void st_k3_route_current(st_k3_track_t *t,double now)
{
    const active_route_t *a=t->a;
    t->route_valid=0;
    if(!a->journey_profile.valid||!a->journey_distances_m||
       a->journey_circular||st_k3_waiting(a)||(a->direction!=1&&a->direction!=-1)||
       !isfinite(a->journey_length_m)||a->journey_length_m<=0)return;
    const st_motion_profile_t *profile=&a->journey_profile;
    double origin=a->direction>0?a->journey_clearance_m:
        a->journey_length_m-a->journey_clearance_m;
    if(a->journey_multi_terminal) {
        if(!a->journey_leg.valid||a->journey_leg.wrap_length_m>0||
           a->journey_leg.direction!=a->direction)return;
        profile=&a->journey_leg.profile;
        origin=a->journey_leg.start_m;
    }
    double elapsed=now-a->journey_start_time;
    if(!isfinite(elapsed)||elapsed<0||elapsed>=profile->total_time_sec)return;
    double travelled=st_motion_distance_at_time(profile,elapsed);
    double end=origin+a->direction*profile->distance_m;
    t->route_m=origin+a->direction*travelled;
    t->route_departure_m=origin;t->route_end_m=end;
    t->route_cruise_end_m=end-a->direction*profile->deceleration_distance_m;
    t->route_valid=isfinite(t->route_m)&&isfinite(end)&&t->route_m>=0&&
        t->route_m<=a->journey_length_m;
}

/* Exact existing rounded nominal geometry at an arbitrary route distance,
 * evaluated on a stack copy. This has no clock, terminal or object effects. */
static int st_k3_route_nominal_heading(const active_route_t *a,double s,dloc_t *out,double *heading)
{
    if(!a->journey_distances_m||!isfinite(s)||s<0||s>a->journey_length_m)return 0;
    size_t start,end; double offset;
    if(!st_journey_leg_locate(a->journey_distances_m,a->route->pathlen,s,
                            a->direction,&start,&end,&offset))return 0;
    double length=fabs(a->journey_distances_m[end]-a->journey_distances_m[start]);
    if(length<=0)return 0;
    active_route_t q=*a;
    q.last_hdg=headingto(a->route->path[start],a->route->path[end]);
    displaced(a->route->path[start],q.last_hdg,offset,&q.loc);
    float h=q.last_hdg;
    if(heading&&length-offset>1) {
        loc_t current={(float)q.loc.lat,(float)q.loc.lon};
        float current_heading=headingto(current,a->route->path[end]);
        if(isfinite(current_heading))h=current_heading;
    }
    q.drawinfo.heading=(float)(h*180/M_PI);
    st_round_segment(&q,(int)start,(int)end,offset,length);
    *out=q.loc;
    if(heading)*heading=q.drawinfo.heading;
    return isfinite(out->lat)&&fabs(out->lat)<89&&isfinite(out->lon);
}
static int st_k3_route_nominal_at(const active_route_t *a,double s,dloc_t *out)
{
    return st_k3_route_nominal_heading(a,s,out,NULL);
}
static double st_k3_path_phase(const st_k3_track_t *t,const st_pass_plan_t *p)
{
    if(!p->route_follow)return st_pass_phase(p,t->v.lat,t->v.lon);
    if(!t->route_valid||p->direction!=t->a->direction||p->speed<2)return NAN;
    return p->direction*(t->route_m-p->route_start_m)/p->speed;
}
/* Smoothed path normal: use a chord around the nominal waypoint distance
 * instead of rotating the offset abruptly through the existing short turn.
 * Both directions use this same geometric corridor and opposite normals. */
static int st_k3_path_point(const active_route_t *a,double s,double offset,dloc_t *out)
{
    if(!st_k3_route_nominal_at(a,s,out))return 0;
    if(fabs(offset)<1e-9)return 1;
    dloc_t lo,hi;double e,n;
    if(!st_k3_route_nominal_at(a,fmax(0,s-K3_ROUTE_TANGENT),&lo)||
       !st_k3_route_nominal_at(a,fmin(a->journey_length_m,s+K3_ROUTE_TANGENT),&hi)||
       !st_ca_displacement(lo.lat,lo.lon,hi.lat,hi.lon,&e,&n))return 0;
    double len=hypot(e,n);
    if(len<1)return 0;
    return st_pass_translate(out->lat,out->lon,offset*a->direction*n/len,
                             -offset*a->direction*e/len,&out->lat,&out->lon);
}
/* Preview the actual offset path and its tangent at a canonical distance.
 * Central finite differences smooth the heading across waypoint joins.
 * Return nominal tangent separately for a continuous visual yaw correction. */
static int st_k3_path_pose(const st_k3_track_t *t,const st_pass_plan_t *p,
                           double s,double speed,st_ca_vessel_t *out,double *nominal_course)
{
    const active_route_t *a=t->a;
    double lo=fmax(0,s-8),hi=fmin(a->journey_length_m,s+8);
    if(!isfinite(s)||s<0||s>a->journey_length_m||hi-lo<0.1)return 0;
    double phase=p?p->direction*(s-p->route_start_m)/p->speed:0;
    double off=p?st_pass_offset(p,phase,NULL):0;
    double offlo=p?st_pass_offset(p,p->direction*(lo-p->route_start_m)/p->speed,NULL):0;
    double offhi=p?st_pass_offset(p,p->direction*(hi-p->route_start_m)/p->speed,NULL):0;
    dloc_t actual,l,h;
    double e,n;
    if(!st_k3_path_point(a,s,off,&actual)||
       !st_k3_path_point(a,lo,offlo,&l)||!st_k3_path_point(a,hi,offhi,&h)||
       !st_ca_displacement(l.lat,l.lon,h.lat,h.lon,&e,&n))return 0;
    double ae=e*a->direction,an=n*a->direction;
    double len=hypot(ae,an),raw_heading;
    dloc_t base;
    if(len<0.1||!st_k3_route_nominal_heading(a,s,&base,&raw_heading)||
       !st_k3_route_nominal_at(a,lo,&l)||!st_k3_route_nominal_at(a,hi,&h)||
       !st_ca_displacement(l.lat,l.lon,h.lat,h.lon,&e,&n)||hypot(e,n)<0.1)return 0;
    /* The nominal engine smooths visual heading independently of its
     * position. Do not turn a tiny segment-position discontinuity into a
     * spurious hull yaw: add only the offset's change of tangent. */
    double base_heading=atan2(e*a->direction,n*a->direction)*180/M_PI;
    double actual_heading=atan2(ae,an)*180/M_PI;
    double correction=remainder(actual_heading-base_heading,360);
    double visual_heading=raw_heading+correction;
    double ratio=len/hypot(e,n);
    *out=t->v;
    out->lat=actual.lat;out->lon=actual.lon;
    out->heading_deg=visual_heading;
    /* Keep ordinary displayed cruise speed plus the offset's relative
     * effect; the swept predictor uses positions, not this reported speed. */
    double display_speed=speed*fmax(0.75,fmin(1.25,ratio));
    out->east_mps=display_speed*sin(visual_heading*M_PI/180);
    out->north_mps=display_speed*cos(visual_heading*M_PI/180);
    if(nominal_course)*nominal_course=raw_heading;
    return 1;
}
/* Candidate timing follows along-route distance, not the intersection of
 * extrapolated current courses. A bend does not hide two approaching shuttles. */
static int st_k3_route_encounter(const st_k3_track_t *a,const st_k3_track_t *b,
                                 st_ca_prediction_t *p)
{
    if(!a->route_valid||!b->route_valid||a->a->route!=b->a->route||
       a->a->direction!=-b->a->direction||a->reported_speed<2||b->reported_speed<2)return 0;
    double gap=a->a->direction*(b->route_m-a->route_m);
    double closing=a->reported_speed+b->reported_speed;
    double hull=0.5*(a->v.length_m+b->v.length_m)+
        fmax(15,0.25*(a->v.beam_m+b->v.beam_m))+20;
    if(gap< -hull||gap/closing>K3_ROUTE_HORIZON)return 0;
    double e,n;
    if(!st_ca_displacement(a->v.lat,a->v.lon,b->v.lat,b->v.lon,&e,&n))return 0;
    *p=(st_ca_prediction_t){.kind=ST_CA_HEAD_ON,.range_m=hypot(e,n),
        .tcpa_sec=fmax(0,gap/closing),.entry_sec=fmax(0,(gap-hull)/closing),
        .exit_sec=fmax(0,(gap+hull)/closing),.horizon_sec=K3_ROUTE_HORIZON,
        .envelope_overlap=gap<=hull};
    return 1;
}
/* Preserve K3c's previously verified clearance as the minimum candidate.
 * Preference scales with combined hull length and beam, not route identity.
 * Approx. 135–145m centre spacing for a pair of 170–180m RoPax ferries. */
static double st_k3_route_min_target(const st_k3_track_t *a,const st_k3_track_t *b)
{
    double margin=fmax(15,0.25*(a->v.beam_m+b->v.beam_m));
    return fmax(42,(0.5*(a->v.beam_m+b->v.beam_m)+margin+45)/1.9);
}
static double st_k3_route_preferred_target(const st_k3_track_t *a,const st_k3_track_t *b)
{
    double minimum=st_k3_route_min_target(a,b);
    double scale=0.185*(a->v.length_m+b->v.length_m)+0.1*(a->v.beam_m+b->v.beam_m);
    return fmax(minimum,fmin(140,scale));
}
static const char *st_k3_route_clearance_label(double target,double preferred,int fallback)
{
    if(fallback)return "VERIFIED_MIN_FALLBACK";
    return target>=preferred-0.1?"PREFERRED":"TIME_LIMITED";
}
static st_pass_result_t st_k3_route_make(const st_k3_track_t *a,const st_k3_track_t *b,
                                        const st_ca_prediction_t *p,int fallback,
                                        st_pass_plan_t *pa,st_pass_plan_t *pb)
{
    double as=a->reported_speed,bs=b->reported_speed;
    double minimum=st_k3_route_min_target(a,b),preferred=st_k3_route_preferred_target(a,b);
    if(!isfinite(minimum)||minimum>140||!isfinite(as)||!isfinite(bs)||fmin(as,bs)<2)return ST_PASS_NO;
    double rate=fmin(as,bs)*tan(10*M_PI/180)/1.875;
    double min_ramp=fmax(40,minimum/rate);
    double desired=fallback?minimum:preferred;
    double desired_ramp=fmax(40,desired/rate);
    if(p->entry_sec>desired_ramp+K3_ROUTE_LEAD+60)return ST_PASS_EARLY;
    if(p->entry_sec<min_ramp+K3_ROUTE_LEAD+5||p->envelope_overlap)return ST_PASS_LATE;
    /* Late local detection may leave time for K3c's ramp but not a wider
     * one. Never reduce below that minimum or exceed the existing rate. */
    double target=fmax(minimum,fmin(desired,(p->entry_sec-K3_ROUTE_LEAD-5)*rate));
    double ramp=fmax(40,target/rate);
    double release=fmax(ramp,p->exit_sec-K3_ROUTE_LEAD+18);
    *pa=(st_pass_plan_t){.speed=as,.target=target,.ramp=ramp,.release=release,
        .route_follow=1,.direction=a->a->direction,.route_start_m=a->route_m+a->a->direction*as*K3_ROUTE_LEAD};
    *pb=(st_pass_plan_t){.speed=bs,.target=target,.ramp=ramp,.release=release,
        .route_follow=1,.direction=b->a->direction,.route_start_m=b->route_m+b->a->direction*bs*K3_ROUTE_LEAD};
    return ST_PASS_READY;
}
static int st_k3_path_room(const st_k3_track_t *t,double seconds)
{
    if(!t->route_valid||!isfinite(seconds)||seconds<0)return 0;
    int dir=t->a->direction;
    double buffer=K3_MINDIST_TERMINAL+0.5*t->v.length_m;
    double end=t->route_m+dir*t->reported_speed*seconds;
    if(dir*(t->route_m-t->route_departure_m)<buffer||
       dir*(t->route_end_m-end)<buffer||dir*(t->route_cruise_end_m-end)<0)return 0;
    /* Validate exact current nominal pose, so a timetable/berth transform
     * cannot be mistaken for canonical route progress. */
    dloc_t nominal;double e,n;
    if(!st_k3_route_nominal_at(t->a,t->route_m,&nominal)||
       !st_ca_displacement(t->v.lat,t->v.lon,nominal.lat,nominal.lon,&e,&n)||
       hypot(e,n)>3)return 0;
    return 1;
}
/* Preview a nominal speed cap along the same rounded route and original
 * motion profile as the live movement engine; no lateral change. */
static int st_k4_route_pose(const st_k3_track_t *t,double cap,double dt,st_ca_vessel_t *out)
{
    const active_route_t *a=t->a;
    if(!t->route_valid)return st_pass_future(&t->v,NULL,0,dt,out);
    const st_motion_profile_t *p=&a->journey_profile;
    double distance=a->direction*(t->route_m-t->route_departure_m);
    double elapsed=st_motion_time_at_distance(p,distance), advance;
    st_k4_motion_t m={t->reported_speed,cap,st_effective_acceleration(a),st_effective_deceleration(a)};
    if(!st_k4_profile_step(p,elapsed,&m,dt,&advance))return 0;
    double s=t->route_departure_m+a->direction*st_motion_distance_at_time(p,elapsed+advance);
    s=fmax(0,fmin(a->journey_length_m,s));
    dloc_t pos;double heading;
    if(!st_k3_route_nominal_heading(a,s,&pos,&heading))return 0;
    *out=t->v;out->lat=pos.lat;out->lon=pos.lon;out->heading_deg=heading;
    out->east_mps=m.speed_mps*sin(heading*M_PI/180);
    out->north_mps=m.speed_mps*cos(heading*M_PI/180);
    return 1;
}
static int st_k3_predict_pose(const st_k3_track_t *t,const st_pass_plan_t *p,
                              double phase,double dt,st_ca_vessel_t *out)
{
    if(!p&&t->a->k5_control)return st_k5_control_pose(t->a,t->a->k4_cap,dt,out);
    if(!p&&t->a->k4_active)return st_k4_route_pose(t,t->a->k4_cap,dt,out);
    if(p&&!p->route_follow)return st_pass_future(&t->v,p,phase,dt,out);
    if(!t->route_valid)return p?0:st_pass_future(&t->v,NULL,phase,dt,out);
    if(!p) {
        dloc_t base;double e,n;
        if(!st_k3_route_nominal_at(t->a,t->route_m,&base)||
           !st_ca_displacement(t->v.lat,t->v.lon,base.lat,base.lon,&e,&n)||
           hypot(e,n)>3)return st_pass_future(&t->v,NULL,phase,dt,out);
    }
    double s=t->route_m+t->a->direction*t->reported_speed*dt;
    double speed=t->reported_speed;
    if(t->a->direction*(s-t->route_end_m)>0) {s=t->route_end_m;speed=0;}
    return st_k3_path_pose(t,p,s,speed,out,NULL);
}
/* Swept short segments on the same route preview used by the live offset.
 * Third vessels retain their route progress preview when available. */
static int st_k3_path_clear(const st_k3_track_t *a,const st_pass_plan_t *pa,double pha,
                            const st_k3_track_t *b,const st_pass_plan_t *pb,double phb,
                            double seconds,double *minimum)
{
    if(minimum)*minimum=INFINITY;
    if(!isfinite(seconds)||seconds<=0||seconds>450)return 0;
    double e,n;
    if(!st_ca_displacement(a->v.lat,a->v.lon,b->v.lat,b->v.lon,&e,&n))return 0;
    double reach=(fmax(st_vessel_speed_mps(a->a),fmax(a->reported_speed,hypot(a->v.east_mps,a->v.north_mps)))+
                  fmax(st_vessel_speed_mps(b->a),fmax(b->reported_speed,hypot(b->v.east_mps,b->v.north_mps))))*seconds+
        a->v.length_m+b->v.length_m+(pa?pa->target:0)+(pb?pb->target:0)+100;
    if(!minimum&&hypot(e,n)>reach)return 1;
    st_ca_vessel_t av,bv;
    if(!st_k3_predict_pose(a,pa,pha,0,&av)||!st_k3_predict_pose(b,pb,phb,0,&bv))return 0;
    for(double tm=0;tm<seconds;) {
        double dt=fmin(1.5,seconds-tm);st_ca_vessel_t an,bn;
        if(!st_k3_predict_pose(a,pa,pha,tm+dt,&an)||!st_k3_predict_pose(b,pb,phb,tm+dt,&bn))return 0;
        if(!st_ca_displacement(av.lat,av.lon,an.lat,an.lon,&e,&n))return 0;
        av.east_mps=e/dt;av.north_mps=n/dt;
        if(!st_ca_displacement(bv.lat,bv.lon,bn.lat,bn.lon,&e,&n))return 0;
        bv.east_mps=e/dt;bv.north_mps=n/dt;
        if(!st_ca_displacement(av.lat,av.lon,bv.lat,bv.lon,&e,&n))return 0;
        double ve=bv.east_mps-av.east_mps,vn=bv.north_mps-av.north_mps;
        double vv=ve*ve+vn*vn,t=vv>1e-9?fmax(0,fmin(dt,-(e*ve+n*vn)/vv)):0;
        if(minimum)*minimum=fmin(*minimum,hypot(e+t*ve,n+t*vn));
        /* Validate both end orientations to account for turning hulls. */
        av.length_m+=10;av.beam_m+=10;bv.length_m+=10;bv.beam_m+=10;
        st_ca_prediction_t conflict;
        if(st_ca_predict_window(&av,&bv,dt,&conflict))return 0;
        av.heading_deg=an.heading_deg;bv.heading_deg=bn.heading_deg;
        if(st_ca_predict_window(&av,&bv,dt,&conflict))return 0;
        av=an;bv=bn;tm+=dt;
    }
    return 1;
}
