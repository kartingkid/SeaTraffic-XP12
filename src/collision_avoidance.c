#include "collision_avoidance.h"
#include <math.h>
#include <string.h>

#define ST_CA_RAD 0.017453292519943295
#define ST_CA_M_PER_DEG (6378145.0 * ST_CA_RAD)
#define ST_CA_MIN_MOVING 0.25
#define ST_CA_COS30 0.8660254037844386

typedef struct { double e, n; } vec;
static double dot(vec a, vec b) { return a.e*b.e + a.n*b.n; }
static vec right(vec v) { return (vec){v.n, -v.e}; }
static int geo_valid(double lat, double lon)
{
    return isfinite(lat) && fabs(lat) < 89.0 &&
           isfinite(lon) && fabs(lon) <= 180.0;
}
int st_ca_displacement(double lat1, double lon1, double lat2, double lon2,
                       double *east, double *north)
{
    if (!east || !north || !geo_valid(lat1,lon1) || !geo_valid(lat2,lon2))
        return 0;
    *north = (lat2-lat1)*ST_CA_M_PER_DEG;
    *east = remainder(lon2-lon1,360.0)*ST_CA_M_PER_DEG*
            cos((lat1+lat2)*0.5*ST_CA_RAD);
    return 1;
}
int st_ca_velocity(double lat1, double lon1, double lat2, double lon2,
                   double dt, double expected_max_mps, double *east, double *north)
{
    if (!isfinite(dt) || dt < 0.5 || dt > 5.0 ||
        !isfinite(expected_max_mps) || expected_max_mps < 0 ||
        !st_ca_displacement(lat1,lon1,lat2,lon2,east,north))
        return 0;
    *east /= dt; *north /= dt;
    /* Generous bound allows acceleration, corner rounding and berth offsets. */
    return hypot(*east,*north) <= fmax(4.0,expected_max_mps*2.0+4.0);
}
static int valid(const st_ca_vessel_t *v)
{
    return v && geo_valid(v->lat,v->lon) &&
        isfinite(v->east_mps) && isfinite(v->north_mps) &&
        hypot(v->east_mps,v->north_mps) <= 150.0 &&
        isfinite(v->heading_deg) && isfinite(v->length_m) &&
        v->length_m > 0 && v->length_m <= 2000 &&
        isfinite(v->beam_m) && v->beam_m > 0 && v->beam_m <= v->length_m &&
        isfinite(v->deceleration_mps2) && v->deceleration_mps2 >= 0;
}
static double horizon_for(const st_ca_vessel_t *v)
{
    double speed=hypot(v->east_mps,v->north_mps);
    /* Configured zero deceleration means instant transitions in the
     * legacy motion profile; use a nominal horizon for those vessels. */
    double stopping = v->deceleration_mps2 > 0 ?
        speed/v->deceleration_mps2 : 0;
    return fmax(180.0,fmin(900.0,stopping+60.0));
}
static vec heading(const st_ca_vessel_t *v)
{
    double h=v->heading_deg*ST_CA_RAD;
    return (vec){sin(h),cos(h)};
}
/* Intersect the allowable time intervals on a separating axis.
 * This is a continuous swept oriented-rectangle envelope test. */
static int axis_interval(vec axis, vec r, vec velocity, vec af, vec bf,
                         double al, double ab, double bl, double bb,
                         double *enter, double *leave)
{
    double radius=al*fabs(dot(axis,af))+ab*fabs(dot(axis,right(af)))+
                  bl*fabs(dot(axis,bf))+bb*fabs(dot(axis,right(bf)));
    double p=dot(axis,r), d=dot(axis,velocity);
    if (fabs(d)<1e-9) return fabs(p)<=radius;
    double t0=(-radius-p)/d, t1=(radius-p)/d;
    *enter=fmax(*enter,fmin(t0,t1));
    *leave=fmin(*leave,fmax(t0,t1));
    return *enter<=*leave;
}
int st_ca_predict_window(const st_ca_vessel_t *a, const st_ca_vessel_t *b,
                         double max_sec, st_ca_prediction_t *out)
{
    if (!out) return 0;
    memset(out,0,sizeof(*out));
    if (!valid(a)||!valid(b)) return 0;

    vec av={a->east_mps,a->north_mps}, bv={b->east_mps,b->north_mps};
    double as=hypot(av.e,av.n), bs=hypot(bv.e,bv.n);
    double horizon=fmax(horizon_for(a),horizon_for(b));
    if (isfinite(max_sec) && max_sec>=0) horizon=fmin(horizon,max_sec);
    /* Diagnostic margin, not a navigation standard. Split between hulls. */
    double margin=fmax(15.0,0.25*(a->beam_m+b->beam_m));
    double al=a->length_m*0.5+margin*0.5, ab=a->beam_m*0.5+margin*0.5;
    double bl=b->length_m*0.5+margin*0.5, bb=b->beam_m*0.5+margin*0.5;
    double reach=hypot(al,ab)+hypot(bl,bb)+(as+bs)*horizon;
    /* Cheap latitude rejection before computing longitude scale. */
    if (fabs(b->lat-a->lat)*ST_CA_M_PER_DEG>reach) return 0;
    vec r;
    if (!st_ca_displacement(a->lat,a->lon,b->lat,b->lon,&r.e,&r.n)) return 0;
    double range=hypot(r.e,r.n);
    if (range>reach) return 0;
    vec v={bv.e-av.e,bv.n-av.n};
    double vv=dot(v,v);
    double tcpa=vv>1e-12?fmax(0.0,fmin(horizon,-dot(r,v)/vv)):0;
    vec af=heading(a), bf=heading(b);
    double entry=0, exit=horizon;
    if (!axis_interval(af,r,v,af,bf,al,ab,bl,bb,&entry,&exit) ||
        !axis_interval(right(af),r,v,af,bf,al,ab,bl,bb,&entry,&exit) ||
        !axis_interval(bf,r,v,af,bf,al,ab,bl,bb,&entry,&exit) ||
        !axis_interval(right(bf),r,v,af,bf,al,ab,bl,bb,&entry,&exit))
        return 0;

    out->range_m=range;
    out->tcpa_sec=tcpa;
    out->cpa_m=hypot(r.e+v.e*tcpa,r.n+v.n*tcpa);
    out->entry_sec=entry; out->exit_sec=exit; out->horizon_sec=horizon;
    out->envelope_overlap=entry<=1e-8;

    if (as<ST_CA_MIN_MOVING || bs<ST_CA_MIN_MOVING) {
        out->kind=ST_CA_STATIONARY;
    } else {
        vec ac={av.e/as,av.n/as}, bc={bv.e/bs,bv.n/bs};
        double alignment=dot(ac,bc);
        if (alignment <= -ST_CA_COS30 &&
            (out->envelope_overlap || (dot(r,ac)>0 && dot(r,bc)<0))) {
            out->kind=ST_CA_HEAD_ON;
        } else if (alignment >= ST_CA_COS30) {
            out->kind=ST_CA_FOLLOWING;
        } else if (alignment > -ST_CA_COS30) {
            out->kind=ST_CA_CROSSING;
            int a_starboard=dot(r,right(ac))>0;
            int b_starboard=dot(r,right(bc))<0;
            if (a_starboard != b_starboard)
                out->give_way=a_starboard?1:2;
        } else {
            out->kind=ST_CA_OTHER;
        }
    }
    return 1;
}
int st_ca_predict(const st_ca_vessel_t *a,const st_ca_vessel_t *b,st_ca_prediction_t *out)
{ return st_ca_predict_window(a,b,-1,out); }

double st_ca_step_speed(double actual,double target,double accel,double decel,double dt)
{
    if (!isfinite(actual)||actual<0) return 0;
    if (!isfinite(target)||target<0||!isfinite(accel)||accel<0||
        !isfinite(decel)||decel<0||!isfinite(dt)||dt<=0) return actual;
    if(target>=actual) return fmin(target,actual+accel*dt);
    return fmax(target,actual-decel*dt);
}
const char *st_ca_kind_name(st_ca_kind_t kind)
{
    switch(kind) {
    case ST_CA_HEAD_ON: return "HEAD_ON";
    case ST_CA_CROSSING: return "CROSSING";
    case ST_CA_FOLLOWING: return "FOLLOWING";
    case ST_CA_STATIONARY: return "STATIONARY";
    case ST_CA_OTHER: return "OTHER";
    default: return "NONE";
    }
}
