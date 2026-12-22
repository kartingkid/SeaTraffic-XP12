#include "traffic_berths.h"
#include <math.h>
#include <string.h>

static int valid_berth(const st_k5_berth_t *b)
{
    return b&&isfinite(b->anchor_lat)&&fabs(b->anchor_lat)<89&&
        isfinite(b->anchor_lon)&&fabs(b->anchor_lon)<=180&&
        isfinite(b->centre_lat)&&fabs(b->centre_lat)<89&&
        isfinite(b->centre_lon)&&fabs(b->centre_lon)<=180&&
        isfinite(b->heading_deg)&&isfinite(b->length_m)&&
        b->length_m>0&&b->length_m<=1900&&isfinite(b->beam_m)&&
        b->beam_m>0&&b->beam_m<=b->length_m;
}

int st_k5_berths_conflict(const st_k5_berth_t *a,const st_k5_berth_t *b)
{
    if(!valid_berth(a)||!valid_berth(b))return -1;
    double e,n;
    if(!st_ca_displacement(a->anchor_lat,a->anchor_lon,b->anchor_lat,b->anchor_lon,&e,&n))
        return -1;
    /* Same source endpoint is reserved even for differing half-length
     * clearance offsets. Independent explicit offsets must prove separate
     * hull envelopes instead of relying on terminal names. */
    if(hypot(e,n)<=5&&!(a->explicitly_offset&&b->explicitly_offset))return 1;
    st_ca_vessel_t av={.lat=a->centre_lat,.lon=a->centre_lon,
        .heading_deg=a->heading_deg,.length_m=a->length_m,.beam_m=a->beam_m},
        bv={.lat=b->centre_lat,.lon=b->centre_lon,.heading_deg=b->heading_deg,
        .length_m=b->length_m,.beam_m=b->beam_m};
    st_ca_prediction_t prediction;
    return st_ca_predict_window(&av,&bv,0,&prediction)!=0;
}

int st_k5_hulls_overlap(const st_ca_vessel_t *a,const st_ca_vessel_t *b)
{
    if(!a||!b||!isfinite(a->heading_deg)||!isfinite(b->heading_deg)||
       !isfinite(a->length_m)||!isfinite(b->length_m)||!isfinite(a->beam_m)||!isfinite(b->beam_m)||
       a->length_m<=0||b->length_m<=0||a->beam_m<=0||b->beam_m<=0)return -1;
    double e,n;
    if(!st_ca_displacement(a->lat,a->lon,b->lat,b->lon,&e,&n))return -1;
    double h=a->heading_deg*0.017453292519943295,k=b->heading_deg*0.017453292519943295;
    const double axes[]={h,h+1.5707963267948966,k,k+1.5707963267948966};
    for(int i=0;i<4;i++) {
        double axis=axes[i];
        double radius=.5*(a->length_m*fabs(cos(axis-h))+a->beam_m*fabs(sin(axis-h))+
                          b->length_m*fabs(cos(axis-k))+b->beam_m*fabs(sin(axis-k)));
        if(fabs(e*sin(axis)+n*cos(axis))>radius+1e-6)return 0;
    }
    return 1;
}
double st_k5_approach_distance(double length,double distance)
{
    if(!isfinite(length)||length<=0||!isfinite(distance)||distance<=0)return NAN;
    return fmin(180+length*.5,distance*.35);
}
double st_k5_departure_distance(double length,double distance)
{
    if(!isfinite(length)||length<=0||!isfinite(distance)||distance<=0)return NAN;
    return fmin(180+length*1.5,fmax(length*.5+5,distance*.30));
}

static int valid_request(const st_k5_request_t *r,double now)
{
    return r->vessel_id&&valid_berth(&r->berth)&&
        isfinite(r->request_sec)&&r->request_sec<=now+0.001&&
        isfinite(r->earliest_entry_sec)&&isfinite(r->service_sec)&&
        r->service_sec>0&&r->service_sec<=86400&&
        (!r->occupied||(!isnan(r->clear_estimate_sec)&&r->clear_estimate_sec!=-INFINITY));
}
static int precedes(const st_k5_request_t *a,const st_k5_request_t *b)
{
    if(a->request_sec!=b->request_sec)return a->request_sec<b->request_sec;
    if(a->earliest_entry_sec!=b->earliest_entry_sec)return a->earliest_entry_sec<b->earliest_entry_sec;
    return a->vessel_id<b->vessel_id;
}

int st_k5_plan(double now,const st_k5_request_t *request,size_t count,st_k5_reservation_t *out)
{
    if(!isfinite(now)||count>ST_K5_MAX_REQUESTS||(!request&&count)||(!out&&count))return 0;
    unsigned char conflict[ST_K5_MAX_REQUESTS][ST_K5_MAX_REQUESTS];
    size_t queue[ST_K5_MAX_REQUESTS],nq=0;
    for(size_t i=0;i<count;i++) {
        if(!valid_request(&request[i],now))return 0;
        for(size_t j=0;j<i;j++) {
            if(request[i].vessel_id==request[j].vessel_id)return 0;
            int c=st_k5_berths_conflict(&request[i].berth,&request[j].berth);
            if(c<0)return 0;
            conflict[i][j]=conflict[j][i]=(unsigned char)c;
        }
        conflict[i][i]=0;
    }
    for(size_t i=0;i<count;i++) {
        const st_k5_request_t *r=&request[i];
        out[i]=(st_k5_reservation_t){.vessel_id=r->vessel_id,.entry_sec=INFINITY,.release_sec=INFINITY};
        if(r->occupied) {
            out[i].status=ST_K5_OWNER;
            out[i].entry_sec=now;
            /* An expired estimate can never turn into implicit permission. */
            out[i].release_sec=fmax(now+1,r->clear_estimate_sec);
        } else {
            size_t j=nq++;
            while(j&&precedes(r,&request[queue[j-1]])) {queue[j]=queue[j-1];--j;}
            queue[j]=i;
        }
    }
    for(size_t i=0;i<count;i++)if(request[i].occupied)
        for(size_t j=i+1;j<count;j++)if(request[j].occupied&&conflict[i][j]) {
            out[i].status=out[j].status=ST_K5_OWNER_CONFLICT;
            out[i].blocking_vessel=request[j].vessel_id;
            out[j].blocking_vessel=request[i].vessel_id;
        }
    for(size_t k=0;k<nq;k++) {
        size_t i=queue[k];double entry=fmax(now,request[i].earliest_entry_sec);
        unsigned blocker=0;int physically_blocked=0;
        for(size_t j=0;j<count;j++)if(request[j].occupied&&conflict[i][j]) {
            physically_blocked=1;
            if(out[j].release_sec>entry){entry=out[j].release_sec;blocker=request[j].vessel_id;}
        }
        for(size_t q=0;q<k;q++) {
            size_t j=queue[q];
            if(conflict[i][j]&&out[j].release_sec>entry) {entry=out[j].release_sec;blocker=request[j].vessel_id;}
        }
        if(!isfinite(entry)||!isfinite(entry+request[i].service_sec)) {
            out[i].blocking_vessel=blocker;out[i].status=ST_K5_DEFERRED;continue;
        }
        out[i].entry_sec=entry;out[i].release_sec=entry+request[i].service_sec;
        out[i].blocking_vessel=blocker;
        out[i].may_enter=!physically_blocked&&entry<=now+0.000001;
        out[i].status=out[i].may_enter?ST_K5_READY:ST_K5_QUEUED;
    }
    return 1;
}

double st_k5_departure_clearance_sec(double distance,double cruise,double accel)
{
    if(!isfinite(distance)||distance<0||!isfinite(cruise)||cruise<=0||
       !isfinite(accel)||accel<0)return INFINITY;
    if(accel==0)return distance/cruise;
    double ramp_distance=cruise*cruise/(2*accel);
    return distance<=ramp_distance?sqrt(2*distance/accel):
        cruise/accel+(distance-ramp_distance)/cruise;
}

static int projected(const st_motion_profile_t *p,double elapsed,double speed,
                     double cap,double wait,double *distance)
{
    if(isinf(wait)) {
        if(cap>0){*distance=p->distance_m;return 1;}
        double stop_time=p->deceleration_mps2>0?speed/p->deceleration_mps2:0;
        wait=fmax(1,stop_time+1);
    }
    st_k4_motion_t m={speed,cap,p->acceleration_mps2,p->deceleration_mps2};
    double advance;
    if(!st_k4_profile_step(p,elapsed,&m,wait,&advance))return 0;
    *distance=st_motion_distance_at_time(p,elapsed+advance);
    return isfinite(*distance);
}
st_k5_cap_result_t st_k5_gate_cap(const st_motion_profile_t *p,double elapsed,double actual,
    double gate,double wait,double minimum,int verified_hold,double *cap)
{
    if(!p||!p->valid||!cap||!isfinite(elapsed)||elapsed<0||elapsed>=p->total_time_sec||
       !isfinite(actual)||actual<0||actual>p->peak_speed_mps+0.01||
       !isfinite(gate)||gate<0||gate>=p->distance_m||
       isnan(wait)||wait<0||!isfinite(minimum)||minimum<0||minimum>p->peak_speed_mps||(!verified_hold&&minimum<=0))
        return ST_K5_CAP_INVALID;
    double start=st_motion_distance_at_time(p,elapsed),d,cruise=p->peak_speed_mps;
    if(start>gate+1e-6)return ST_K5_CAP_TOO_LATE;
    if(wait==0){*cap=cruise;return ST_K5_CAP_UNCHANGED;}
    if(!projected(p,elapsed,actual,cruise,wait,&d))return ST_K5_CAP_INVALID;
    if(d<=gate){*cap=cruise;return ST_K5_CAP_UNCHANGED;}
    if(!projected(p,elapsed,actual,0,wait,&d))return ST_K5_CAP_INVALID;
    if(d>gate+1e-6)return ST_K5_CAP_TOO_LATE;
    if(isinf(wait)) {
        if(!verified_hold)return ST_K5_CAP_NEEDS_SAFE_HOLD;
        *cap=0;return ST_K5_CAP_HOLD;
    }
    double low=verified_hold?0:minimum,high=cruise;
    if(!projected(p,elapsed,actual,low,wait,&d))return ST_K5_CAP_INVALID;
    if(d>gate)return ST_K5_CAP_NEEDS_SAFE_HOLD;
    for(int i=0;i<48;i++) {
        double mid=(low+high)*0.5;
        if(!projected(p,elapsed,actual,mid,wait,&d))return ST_K5_CAP_INVALID;
        if(d<=gate)low=mid;else high=mid;
    }
    /* Never silently accept a zero-speed hold without verification. */
    if(low<0.000001) {
        if(!verified_hold)return ST_K5_CAP_NEEDS_SAFE_HOLD;
        *cap=0;
        return ST_K5_CAP_HOLD;
    }
    *cap=low;return ST_K5_CAP_LIMIT;
}
