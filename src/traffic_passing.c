#include "traffic_passing.h"
#include <math.h>
#include <string.h>
#define RAD 0.017453292519943295
#define EARTH 6378145.0
#define COS12 0.9781476007338057
#define VERIFY_LEAD_SEC 8.0

static double course(const st_ca_vessel_t *v)
{ return atan2(v->east_mps,v->north_mps)/RAD; }

int st_pass_translate(double lat,double lon,double east,double north,
                      double *out_lat,double *out_lon)
{
    if(!out_lat||!out_lon||!isfinite(lat)||fabs(lat)>=89||!isfinite(lon)||
       fabs(lon)>180||!isfinite(east)||!isfinite(north)) return 0;
    double l=lat*RAD,d=hypot(east,north)/EARTH,h=atan2(east,north);
    double l2=asin(fmax(-1.0,fmin(1.0,sin(l)*cos(d)+cos(l)*sin(d)*cos(h))));
    *out_lat=l2/RAD;
    *out_lon=remainder(lon+atan2(sin(h)*sin(d)*cos(l),cos(d)-sin(l)*sin(l2))/RAD,360.0);
    return isfinite(*out_lat)&&fabs(*out_lat)<89&&isfinite(*out_lon);
}
st_pass_result_t st_pass_make(const st_ca_vessel_t *a,const st_ca_vessel_t *b,
    st_ca_prediction_t *p,st_pass_plan_t *pa,st_pass_plan_t *pb)
{
    if(!p||!pa||!pb) return ST_PASS_NO;
    memset(pa,0,sizeof(*pa));memset(pb,0,sizeof(*pb));
    if(!st_ca_predict(a,b,p)||p->kind!=ST_CA_HEAD_ON) return ST_PASS_NO;
    double as=hypot(a->east_mps,a->north_mps),bs=hypot(b->east_mps,b->north_mps);
    if(as<2||bs<2) return ST_PASS_NO;
    double alignment=(a->east_mps*b->east_mps+a->north_mps*b->north_mps)/(as*bs);
    if(alignment> -COS12) return ST_PASS_NO;
    double margin=fmax(15,0.25*(a->beam_m+b->beam_m));
    /* Include nominal miss distance even where the initial side is adverse.
     * Extra room accounts for minor course drift and hull rotation. */
    double target=fmax(40,(0.5*(a->beam_m+b->beam_m)+margin+p->cpa_m+35)/1.9);
    if(target>140) return ST_PASS_NO;
    /* Quintic derivative is bounded by 1.875. Maximum heading contribution
     * is approximately 10 degrees at the slower planned speed. */
    double ramp=fmax(40,1.875*target/(fmin(as,bs)*tan(10*RAD)));
    if(p->entry_sec>ramp+VERIFY_LEAD_SEC+60) return ST_PASS_EARLY;
    if(p->entry_sec<ramp+VERIFY_LEAD_SEC+6||p->envelope_overlap) return ST_PASS_LATE;
    /* Do not release before the nominal opposing envelopes have passed. */
    if(p->exit_sec>=p->horizon_sec-0.1) return ST_PASS_NO;
    double release=fmax(ramp,p->exit_sec-VERIFY_LEAD_SEC+18);
    *pa=(st_pass_plan_t){0,a->lat,a->lon,course(a),as,target,ramp,release,0,0,0};
    *pb=(st_pass_plan_t){0,b->lat,b->lon,course(b),bs,target,ramp,release,0,0,0};
    /* Reserve a short zero-offset lead-in while the live adapter probes
     * the proposed corridor incrementally. */
    if(!st_pass_translate(a->lat,a->lon,a->east_mps*VERIFY_LEAD_SEC,a->north_mps*VERIFY_LEAD_SEC,&pa->lat,&pa->lon)||
       !st_pass_translate(b->lat,b->lon,b->east_mps*VERIFY_LEAD_SEC,b->north_mps*VERIFY_LEAD_SEC,&pb->lat,&pb->lon))
        return ST_PASS_NO;
    return ST_PASS_READY;
}
double st_pass_phase(const st_pass_plan_t *p,double lat,double lon)
{
    double e,n;
    if(!p||p->speed<=0||!st_ca_displacement(p->lat,p->lon,lat,lon,&e,&n))return NAN;
    return (e*sin(p->heading*RAD)+n*cos(p->heading*RAD))/p->speed;
}
static double q(double x) { return x*x*x*(10+x*(-15+6*x)); }
static double dq(double x) { return 30*x*x*(1-x)*(1-x); }
double st_pass_offset(const st_pass_plan_t *p,double phase,double *rate)
{
    if(rate)*rate=0;
    if(!p||!isfinite(phase)||p->ramp<=0||phase<=0||phase>=p->release+p->ramp)return 0;
    if(phase<p->ramp) {
        double x=phase/p->ramp;
        if(rate)*rate=p->target*dq(x)/p->ramp;
        return p->target*q(x);
    }
    if(phase<=p->release)return p->target;
    double x=(phase-p->release)/p->ramp;
    if(rate)*rate=-p->target*dq(x)/p->ramp;
    return p->target*(1-q(x));
}
int st_pass_apply(const st_ca_vessel_t *v,const st_pass_plan_t *p,double phase,st_ca_vessel_t *out)
{
    if(!v||!out)return 0;
    *out=*v;
    if(!p)return 1;
    if(!isfinite(phase)||p->speed<=0)return 0;
    double rate,offset=st_pass_offset(p,phase,&rate),h=p->heading*RAD;
    if(!st_pass_translate(v->lat,v->lon,offset*cos(h),-offset*sin(h),
                        &out->lat,&out->lon))return 0;
    /* Phase increases with actual projected forward travel. */
    rate*=fmax(0,(v->east_mps*sin(h)+v->north_mps*cos(h))/p->speed);
    out->east_mps+=rate*cos(h);out->north_mps-=rate*sin(h);
    if(hypot(out->east_mps,out->north_mps)>0.1)
        out->heading_deg=remainder(course(out)+360,360);
    return 1;
}
int st_pass_future(const st_ca_vessel_t *v,const st_pass_plan_t *p,double phase,
                   double t,st_ca_vessel_t *out)
{
    if(!v||!out||!isfinite(t)||t<0)return 0;
    st_ca_vessel_t nominal=*v;
    if(!st_pass_translate(v->lat,v->lon,v->east_mps*t,v->north_mps*t,
                          &nominal.lat,&nominal.lon))return 0;
    double advance=p?(v->east_mps*sin(p->heading*RAD)+v->north_mps*cos(p->heading*RAD))/p->speed:0;
    return st_pass_apply(&nominal,p,phase+fmax(0,advance)*t,out);
}
int st_pass_trajectories_clear(const st_ca_vessel_t *a,const st_pass_plan_t *pa,
    double phase_a,const st_ca_vessel_t *b,const st_pass_plan_t *pb,
    double phase_b,double seconds,double *minimum)
{
    if(minimum)*minimum=INFINITY;
    if(!a||!b||!isfinite(seconds)||seconds<=0||seconds>900)return 0;
    /* Broad-phase radius including maximum lateral movement. */
    double e,n;
    if(!st_ca_displacement(a->lat,a->lon,b->lat,b->lon,&e,&n))return 0;
    double reach=(hypot(a->east_mps,a->north_mps)+hypot(b->east_mps,b->north_mps))*seconds+
        a->length_m+b->length_m+(pa?pa->target:0)+(pb?pb->target:0)+100;
    if(hypot(e,n)>reach&&!minimum)return 1;
    for(double t=0;t<seconds;) {
        double dt=fmin(2.0,seconds-t);
        st_ca_vessel_t av,bv,an,bn;
        if(!st_pass_future(a,pa,phase_a,t,&av)||!st_pass_future(b,pb,phase_b,t,&bv)||
           !st_pass_future(a,pa,phase_a,t+dt,&an)||!st_pass_future(b,pb,phase_b,t+dt,&bn))return 0;
        if(!st_ca_displacement(av.lat,av.lon,an.lat,an.lon,&e,&n))return 0;
        av.east_mps=e/dt;av.north_mps=n/dt;
        if(!st_ca_displacement(bv.lat,bv.lon,bn.lat,bn.lon,&e,&n))return 0;
        bv.east_mps=e/dt;bv.north_mps=n/dt;
        if(!st_ca_displacement(av.lat,av.lon,bv.lat,bv.lon,&e,&n))return 0;
        double ve=bv.east_mps-av.east_mps,vn=bv.north_mps-av.north_mps;
        double vv=ve*ve+vn*vn;
        double c=vv>1e-9?fmax(0,fmin(dt,-(e*ve+n*vn)/vv)):0;
        if(minimum)*minimum=fmin(*minimum,hypot(e+c*ve,n+c*vn));
        /* Small additional buffer for sampled curvature / orientation. */
        av.length_m+=6;av.beam_m+=6;bv.length_m+=6;bv.beam_m+=6;
        st_ca_prediction_t p;
        if(st_ca_predict_window(&av,&bv,dt,&p))return 0;
        t+=dt;
    }
    return 1;
}
