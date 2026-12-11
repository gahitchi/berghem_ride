/* Pixel-centre rasterizer for local silhouette comparisons. Positive reciprocal depth. */
#include <math.h>
#include <stdint.h>
void draw(float *point,int *tri,int *owners,int count,int w,int h,float *depth,int *image){
 for(int i=0;i<count;i++){
  float *a=point+3*tri[3*i], *b=point+3*tri[3*i+1], *c=point+3*tri[3*i+2];
  float ux=b[0]-a[0],uy=b[1]-a[1],vx=c[0]-a[0],vy=c[1]-a[1],det=ux*vy-uy*vx;
  if(fabsf(det)<1e-8f)continue;
  int x0=fmaxf(ceilf(fminf(a[0],fminf(b[0],c[0]))),0),x1=fminf(floorf(fmaxf(a[0],fmaxf(b[0],c[0]))),w-1);
  int y0=fmaxf(ceilf(fminf(a[1],fminf(b[1],c[1]))),0),y1=fminf(floorf(fmaxf(a[1],fmaxf(b[1],c[1]))),h-1);
  for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
    float s=((x-a[0])*vy-(y-a[1])*vx)/det,t=(ux*(y-a[1])-uy*(x-a[0]))/det;
    if(s<0||t<0||s+t>1)continue;
    int j=y*w+x;float z=a[2]+s*(b[2]-a[2])+t*(c[2]-a[2]);
    if(z>depth[j]){depth[j]=z;image[j]=owners[i];}
  }
 }
}
