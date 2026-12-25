/* small position-based cloth solver: one Gauss-Seidel sweep per very small time step */
#include <math.h>
#include <stdlib.h>
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif
static double tri(const float*S,int nx,int ny,int nz,double a,double b,double c){
  if(a<0||b<0||c<0||a>nx-1.001||b>ny-1.001||c>nz-1.001) return 1e3; int i=(int)a,j=(int)b,k=(int)c; double u=a-i,v=b-j,w=c-k; const float*p=S+((size_t)i*ny+j)*nz+k; size_t X=(size_t)ny*nz,Y=nz;
  return ((p[0]*(1-w)+p[1]*w)*(1-v)+(p[Y]*(1-w)+p[Y+1]*w)*v)*(1-u)+((p[X]*(1-w)+p[X+1]*w)*(1-v)+(p[X+Y]*(1-w)+p[X+Y+1]*w)*v)*u; }
API void run(int n,double*x,double*vel,const double*w,int m,const int*c,const double*L,const double*k,const signed char*ty,int sub,double dt,const double*g,double damp,const float*S,int nx,int ny,int nz,const double*o,double h,const double*th,double mu){
  double*p=(double*)malloc(sizeof(double)*3*n);
  for(int s=0;s<sub;s++){
    for(int i=0;i<n;i++) for(int a=0;a<3;a++){ p[3*i+a]=x[3*i+a]; if(w[i]>0){ vel[3*i+a]=(vel[3*i+a]+g[a]*dt)*damp; x[3*i+a]+=vel[3*i+a]*dt; } }
    for(int q=0;q<m;q++){ int e=(s&1)?m-1-q:q,i=c[2*e],j=c[2*e+1]; double wi=w[i],wj=w[j],ws=wi+wj; if(ws<=0) continue; double dx=x[3*j]-x[3*i],dy=x[3*j+1]-x[3*i+1],dz=x[3*j+2]-x[3*i+2],l=sqrt(dx*dx+dy*dy+dz*dz)+1e-9,C=l-L[e]; if((ty[e]==1&&C<0)||(ty[e]==2&&C>0)) continue; double f=k[e]*C/(l*ws); x[3*i]+=wi*f*dx; x[3*i+1]+=wi*f*dy; x[3*i+2]+=wi*f*dz; x[3*j]-=wj*f*dx; x[3*j+1]-=wj*f*dy; x[3*j+2]-=wj*f*dz; }
    if(S) for(int i=0;i<n;i++) if(w[i]>0){ double a=(x[3*i]-o[0])/h,b=(x[3*i+1]-o[1])/h,d=(x[3*i+2]-o[2])/h,D=tri(S,nx,ny,nz,a,b,d); if(D<th[i]){ double e=.6,gx=tri(S,nx,ny,nz,a+e,b,d)-tri(S,nx,ny,nz,a-e,b,d),gy=tri(S,nx,ny,nz,a,b+e,d)-tri(S,nx,ny,nz,a,b-e,d),gz=tri(S,nx,ny,nz,a,b,d+e)-tri(S,nx,ny,nz,a,b,d-e),l=sqrt(gx*gx+gy*gy+gz*gz)+1e-9,t=(th[i]-D); if(t>1.5) t=1.5; x[3*i]+=gx/l*t; x[3*i+1]+=gy/l*t; x[3*i+2]+=gz/l*t; for(int r=0;r<3;r++) x[3*i+r]-=mu*(x[3*i+r]-p[3*i+r]); } }
    for(int i=0;i<3*n;i++) vel[i]=(x[i]-p[i])/dt;
  }
  free(p);
}
