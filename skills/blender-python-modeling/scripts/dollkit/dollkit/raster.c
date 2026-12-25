#include <math.h>
#include <stdlib.h>
/* uv in pixels; attr K channels per corner; writes nearest coverage first, soft-margin second */
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif
API void raster(int W,int H,int nt,const float*uv,const float*at,int K,float*out,unsigned char*mask,float pad){
  for(int pass=0;pass<2;pass++) for(int t=0;t<nt;t++){
    const float*p=uv+6*t,*a=at+3*K*t; float x0=p[0],y0=p[1],x1=p[2],y1=p[3],x2=p[4],y2=p[5];
    float d=(x1-x0)*(y2-y0)-(x2-x0)*(y1-y0); if(fabsf(d)<1e-9f) continue; float id=1.f/d;
    float e=pass?pad:0.f; int xa=(int)floorf(fminf(x0,fminf(x1,x2))-e),xb=(int)ceilf(fmaxf(x0,fmaxf(x1,x2))+e),ya=(int)floorf(fminf(y0,fminf(y1,y2))-e),yb=(int)ceilf(fmaxf(y0,fmaxf(y1,y2))+e);
    if(xa<0)xa=0; if(ya<0)ya=0; if(xb>W-1)xb=W-1; if(yb>H-1)yb=H-1;
    float l0=hypotf(x2-x1,y2-y1)*fabsf(id),l1=hypotf(x0-x2,y0-y2)*fabsf(id),l2=hypotf(x1-x0,y1-y0)*fabsf(id);
    for(int y=ya;y<=yb;y++) for(int x=xa;x<=xb;x++){ long i=(long)y*W+x; if(mask[i]&&(pass||mask[i]==1)) continue; float px=x+.5f,py=y+.5f;
      float w1=((px-x0)*(y2-y0)-(x2-x0)*(py-y0))*id,w2=((x1-x0)*(py-y0)-(px-x0)*(y1-y0))*id,w0=1-w1-w2;
      if(w0<-e*l0-1e-4f||w1<-e*l1-1e-4f||w2<-e*l2-1e-4f) continue;
      if(pass){ w0=fmaxf(w0,0);w1=fmaxf(w1,0);w2=fmaxf(w2,0); float s=1/(w0+w1+w2); w0*=s;w1*=s;w2*=s; }
      float*o=out+i*K; for(int k=0;k<K;k++) o[k]=w0*a[k]+w1*a[K+k]+w2*a[2*K+k]; mask[i]=pass?2:1; } }
}
