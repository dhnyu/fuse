// Normalized coordinates. Oriented polygon boundary via the divergence theorem.
#include <math.h>
void sum_edges(int kind,int n,const double *a,const double *w,double *out){
 const double tau=2*M_PI;
 for(int i=0;i<n;i++,a+=4){
  double dx=a[2]-a[0],dy=a[3]-a[1];
  double x=a[0]+dx*.5,y=a[1]+dy*.5,len=hypot(dx,dy);
  #pragma omp simd
  for(int k=0;k<128;k++){
   double u=w[k],v=w[k+128],p=tau*(x*u+y*v),t=M_PI*(dx*u+dy*v);
   double b=fabs(t)<1e-8?1.:sin(t)/t;
   double r=kind==2?1.:(kind==1?len*b:(u*dy-v*dx)*b/(tau*(u*u+v*v)));
   out[k]+=r*(kind?cos(p):sin(p));
   out[k+128]+=r*(kind?-sin(p):cos(p));
  }
 }
}
