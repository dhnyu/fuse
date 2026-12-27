#include <vector>
#include <cmath>
#include <algorithm>
// Exact centre samples. Every polygon, including its holes, is filled independently.
extern "C" void polygon(int n, int m, const double *e, const int *id, unsigned char *grid){
 std::vector<std::vector<double>> crosses(n);
 for(int i=0;i<m;i++){
  double x=n*e[4*i],y=n*e[4*i+1],u=n*e[4*i+2],v=n*e[4*i+3];
  for(int r=std::max(0,(int)ceil(std::min(y,v)-.5));r<n && r+.5<std::max(y,v);r++)
   crosses[r].push_back(x+(r+.5-y)*(u-x)/(v-y));
  if(i+1<m && id[i]==id[i+1])continue;
  for(int r=0;r<n;r++){
   auto &z=crosses[r]; if(z.empty())continue;
   std::sort(z.begin(),z.end());
   for(size_t j=1;j<z.size();j+=2)
    for(int c=std::max(0,(int)ceil(z[j-1]-.5));c<n && c+.5<z[j];c++)
      grid[n*r+c]=1;
   z.clear();
  }
 }
}
extern "C" void roads(int n,int m,const double *e,unsigned char *grid){
 double d=n*5./500;
 for(int i=0;i<m;i++){
  double x=n*e[4*i],y=n*e[4*i+1],u=n*e[4*i+2],v=n*e[4*i+3],a=u-x,b=v-y;
  for(int r=std::max(0,(int)(std::min(y,v)-d-1));r<n && r+.5<=std::max(y,v)+d;r++)
   for(int c=std::max(0,(int)(std::min(x,u)-d-1));c<n && c+.5<=std::max(x,u)+d;c++){
    double h=c+.5-x,k=r+.5-y,t=std::clamp((h*a+k*b)/(a*a+b*b+1e-24),0.,1.);
    if((h-t*a)*(h-t*a)+(k-t*b)*(k-t*b)<=d*d)grid[r*n+c]=1;
   }
 }
}
