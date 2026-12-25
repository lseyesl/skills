/* z-buffer: for every pixel the nearest triangle and its depth.  P: x, y in pixels, z towards the viewer */
#include <math.h>
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif
API void depth(int W,int H,int nt,const int*T,const float*P,int*id,float*z){
  for(int q=0;q<nt;q++){ const float*a=P+3*T[3*q],*b=P+3*T[3*q+1],*c=P+3*T[3*q+2]; float d=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]); if(fabsf(d)<1e-7f) continue;
    int x0=(int)ceilf(fminf(a[0],fminf(b[0],c[0]))-.5f),x1=(int)floorf(fmaxf(a[0],fmaxf(b[0],c[0]))-.5f),y0=(int)ceilf(fminf(a[1],fminf(b[1],c[1]))-.5f),y1=(int)floorf(fmaxf(a[1],fmaxf(b[1],c[1]))-.5f);
    if(x0<0) x0=0; if(y0<0) y0=0; if(x1>W-1) x1=W-1; if(y1>H-1) y1=H-1;
    for(int y=y0;y<=y1;y++) for(int x=x0;x<=x1;x++){ float px=x+.5f,py=y+.5f,v=((px-a[0])*(c[1]-a[1])-(py-a[1])*(c[0]-a[0]))/d,w=((b[0]-a[0])*(py-a[1])-(b[1]-a[1])*(px-a[0]))/d,u=1-v-w; if(u<-1e-5f||v<-1e-5f||w<-1e-5f) continue;
      float k=u*a[2]+v*b[2]+w*c[2]; int i=y*W+x; if(k>z[i]){ z[i]=k; id[i]=q; } } }
}
