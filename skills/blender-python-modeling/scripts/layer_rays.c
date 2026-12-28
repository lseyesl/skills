// Orthographic pixel-centre rays, indexed by projected triangle bounds.
// Nearest surface overall and nearest for each of two material groups.
#include <math.h>
#include <stdint.h>

void cast(int w,int h,int n,const float *v,const int32_t *tri,
          const uint8_t *group,float *depth,int32_t *hit,float *normal) {
    int size=w*h;
    for(int i=0;i<n;i++) {
        const float *a=v+3*tri[i*3], *b=v+3*tri[i*3+1], *c=v+3*tri[i*3+2];
        float l=fmaxf(0,fminf(a[0],fminf(b[0],c[0]))-.5f);
        float r=fminf(w-1,fmaxf(a[0],fmaxf(b[0],c[0]))-.5f);
        float t=fmaxf(0,fminf(a[1],fminf(b[1],c[1]))-.5f);
        float u=fminf(h-1,fmaxf(a[1],fmaxf(b[1],c[1]))-.5f);
        if(l>r || t>u) continue;
        double x=b[0]-a[0], y=b[1]-a[1], z=b[2]-a[2];
        double X=c[0]-a[0], Y=c[1]-a[1], Z=c[2]-a[2];
        double det=x*Y-y*X, nx=y*Z-z*Y, ny=z*X-x*Z;
        if(fabs(det)<1e-12) continue;
        float inv=1./sqrt(nx*nx+ny*ny+det*det);
        for(int j=(int)ceilf(t);j<=u;j++) for(int k=(int)ceilf(l);k<=r;k++) {
            double p=k+.5-a[0],q=j+.5-a[1];
            double m=(p*Y-q*X)/det, f=(x*q-y*p)/det;
            if(m<0 || f<0 || m+f>1) continue;
            float d=a[2]+z*m+Z*f;
            int at=j*w+k;
            if(d<depth[at]) {
                depth[at]=d; hit[at]=i;
                normal[at*3]=nx*inv; normal[at*3+1]=ny*inv;normal[at*3+2]=det*inv;
            }
            if(group[i]) {
                at+=size*group[i];
                if(d<depth[at]) { depth[at]=d;hit[at]=i; }
            }
        }
    }
}
