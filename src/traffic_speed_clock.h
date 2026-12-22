/* K4 clock integration, before nominal journey movement. */
static void st_k4_control_reset(active_route_t *a)
{
    a->k4_active=a->k4_releasing=0;a->k4_peer=0;a->k5_control=0;
}
static double st_k4_delay_step(active_route_t *a,double now,double utc,int reset)
{
    if(reset) {
        st_k4_control_reset(a);
        memset(&a->k4_trip,0,sizeof(a->k4_trip));
        a->k5_spawn_pending=a->k5_request_valid=a->k5_owner=a->k5_log_state=a->k5_held=0;
        a->k5_hold_until=a->k5_order_until=0; a->k5_order_peer=0;
        return 0;
    }
    if(!a->k4_active)return 0;
    int scheduled=a->settings&&a->settings->schedule_mode;
    double dt=scheduled?utc-a->k4_last_utc:now-a->k4_last_now;
    double elapsed=a->k4_last_now-a->journey_start_time;
    a->k4_last_now=now;a->k4_last_utc=utc;
    if(!isfinite(dt)||dt<0||!isfinite(elapsed)||elapsed<0||
       elapsed>=a->journey_profile.total_time_sec||a->journey_waiting||a->schedule_hidden) {
        st_k4_control_reset(a);return 0;
    }
    if(dt==0)return 0;
    st_k4_motion_t m={a->k4_speed,a->k4_cap,st_effective_acceleration(a),st_effective_deceleration(a)};
    double advance;
    if(!st_k4_profile_step(&a->journey_profile,elapsed,&m,dt,&advance)) {
        st_k4_control_reset(a);return 0;
    }
    a->k4_speed=m.speed_mps;
    return fmax(0,dt-advance);
}
static void st_k4_publish_speed(active_route_t *a)
{
    if(!a->k4_active)return;
    if(a->schedule_hidden||a->journey_waiting||a->journey_speed_mps<=0) {
        st_k4_control_reset(a);return;
    }
    if(a->k4_releasing&&a->k4_speed>=a->journey_speed_mps-0.01) {
        char msg[144];
        snprintf(msg,sizeof(msg),"SeaTraffic K%d: COMPLETE ST-%03u ST-%03u speed=%.2fkn schedule_delay=%.1fs\n",
            a->k5_control?5:4,a->runtime_id,a->k4_peer,a->journey_speed_mps*3600/1852,a->k4_trip.delay_sec);
        XPLMDebugString(msg);st_k4_control_reset(a);return;
    }
    a->journey_speed_mps=fmin(a->journey_speed_mps,a->k4_speed);
}
