// ---- the drop: a body of liquid metal with depth. It swings as a real drop does: a ball, a stretched ball, three bulges, four bulges, each at its own speed
const N=160;
/** What the metal mirrors: a photo studio. A large lamp up on the left, a narrow one on the right, a dark horizon, a floor that throws some light back. Gives brightness only. */
function studio(x,y,z){const lamp=(X,Y,Z,w,h,soft,r)=>{const l=Math.hypot(X,Y,Z);X/=l;Y/=l;Z/=l;const along=x*X+y*Y+z*Z;if(along<=.05)return 0;const s=Math.hypot(X,Z),ux=Z/s,uz=-X/s,vx=-Y*X/s,vy=s,vz=-Y*Z/s,a=Math.abs((x*ux+z*uz)/along)-w+r,b=Math.abs((x*vx+y*vy+z*vz)/along)-h+r,d=Math.hypot(Math.max(a,0),Math.max(b,0))+Math.min(Math.max(a,b),0)-r;return ease(cl(.5-d/soft))};
 let i=y>0?.5+.3*ease(y*1.1):.4-.2*ease(-y*2.2)+.3*ease((-y-.55)*2.2);i-=.27*Math.exp(-(((y+.1-.12*x)/.13)**2))*(.45+.55*ease(z+.7));i+=.95*lamp(-.62,.8,.75,.42,.3,.16,.14);i+=.5*lamp(1.05,.12,.42,.13,.75,.18,.1);i+=.32*lamp(-.55,-.95,.5,.5,.1,.3,.08);return i+.22*ease((-z-.35)*1.4)}
/** Brightness to colour: deep, olive, gold, pale, white. */
const DEEP={you:0x7d6a04,on:0x2c6a35,ask:0x8f420a,done:0x1c6129,rest:0x7d8172,fail:0x7a1f18};
const BRIGHT=new Float32Array(N*N);for(let j=0;j<N;j++)for(let i=0;i<N;i++){let x=(i-N/2+.5)/(N/2-2),y=(N/2-j-.5)/(N/2-2),d=Math.hypot(x,y);if(d>.999){x*=.999/d;y*=.999/d}const z=Math.sqrt(1-x*x-y*y);BRIGHT[j*N+i]=studio(2*z*x,2*z*y,2*z*z-1)}
/** The same studio, blurred: on a thin line a pixel sees a large part of it, and a sharp reflection would break into dots. */
const HAZE=(()=>{const R=9,t=new Float32Array(N*N);for(let j=0;j<N;j++)for(let i=0;i<N;i++){const x=(i-N/2+.5)/(N/2),y=(j-N/2+.5)/(N/2);if(x*x+y*y>1.06)continue;let a=0,n=0;for(let v=-R;v<=R;v+=3)for(let u=-R;u<=R;u+=3){const p=i+u,q=j+v;if(p<0||q<0||p>=N||q>=N||!BRIGHT[q*N+p])continue;a+=BRIGHT[q*N+p];n++}t[j*N+i]=n?a/n:0}return t})();
/** The studio in the colours of a tone. */
function metalLook(k,light=BRIGHT){const[W,P,G,O]=TONE[k].map(hex),D=hex(DEEP[k]),t=new Float32Array(N*N*3),stops=[[.06,D],[.3,O],[.56,G],[.86,P],[1.16,W]];for(let e=0;e<N*N;e++){const v=light[e];let c=v<=stops[0][0]?D:W;for(let s=0;s<4;s++)if(v>stops[s][0]&&v<=stops[s+1][0])c=to(stops[s][1],stops[s+1][1],ease((v-stops[s][0])/(stops[s+1][0]-stops[s][0]))*.6+.4*(v-stops[s][0])/(stops[s+1][0]-stops[s][0]));t.set(c,e*3)}return t}
const METAL={};for(const k in TONE)METAL[k]=metalLook(k);

/** Shape: a ball of radius r with a tail (tx, ty, tr); m: two, three and four bulges, each as a pair (how much, and turned a quarter), so that they can point anywhere; balls B (x, y, z, r, how softly it melts in). */
class Shape{constructor(){this.r=0;this.tx=this.ty=this.tr=0;this.m=new Float64Array(6);this.B=new Float64Array(30);this.n=0}
 dist(x,y,z){const r=this.r,ll=x*x+y*y+z*z,l=Math.sqrt(ll)+1e-9,h=Math.sqrt(this.tx*this.tx+this.ty*this.ty),m=this.m;let d=l-r;
  if(h>r-this.tr&&h>1e-4){const t=(x*this.tx+y*this.ty)/h;if(t>0){const q=Math.sqrt(Math.max(0,ll-t*t)),s=Math.min(1,t/h),fall=r-this.tr,e=Math.sqrt(1-s),slope=3.75*fall*s*e/h;d=Math.min(d,t>h?Math.sqrt(q*q+(t-h)*(t-h))-this.tr:(q-this.tr-fall*(1-s)*e*(1+1.5*s))/Math.sqrt(1+slope*slope))}}
  else{const X=x/l,Y=y/l,c2=X*X-Y*Y,s2=2*X*Y,c3=c2*X-s2*Y,s3=s2*X+c2*Y;d-=r*Math.min(1,l/(.5*r+1e-6))*(m[0]*c2+m[1]*s2+m[2]*c3+m[3]*s3+m[4]*(c2*c2-s2*s2)+m[5]*2*c2*s2)}
  const B=this.B;for(let i=0;i<this.n;i++){const o=i*5,X=x-B[o],Y=y-B[o+1],Z=z-B[o+2],k=B[o+4],e=Math.sqrt(X*X+Y*Y+Z*Z)-B[o+3],g=k-Math.abs(d-e);d=Math.min(d,e)-(g>0?g*g/(4*k):0)}return d}
 /** One colour: it goes a little into the leaf below, the edge is soft, and one light lies on it. One look at the shape a pixel, two more only near the edge: this is the cheap one. pal: the colours of the tone; hx, hy: where the light lies. */
 plain(d,w,h,ox,oy,u,pal,leaf,hx,hy){const E=.02,R=this.r,far=this.reach(),px=1/u,G=pal[2],O=pal[3],P=pal[1],deep=pal[4],band=.62*R,lw=.3*R,lh=.2*R;for(let j=0,p=0;j<h;j++)for(let i=0;i<w;i++,p+=4){const X=(i+.5-ox)*px,Y=(oy-j-.5)*px;if(X*X+Y*Y>far)continue;const D=this.dist(X,Y,0),cover=cl(.5-D*u);if(cover<=0)continue;
   const low=(.3+.45*leaf)*ease(.42-Y/(2*R));let r=mix(G[0],O[0],low),g=mix(G[1],O[1],low),b=mix(G[2],O[2],low);const t=1+D/band;if(t>0){const gx=this.dist(X+E,Y,0)-D,gy=this.dist(X,Y+E,0)-D,l=Math.sqrt(gx*gx+gy*gy)+1e-7,s=(gy*.86-gx*.5)/l*t*t,m=s>0?.6*s:-.5*s,c=s>0?P:deep;r=mix(r,c[0],m);g=mix(g,c[1],m);b=mix(b,c[2],m)}
   const a=(X-hx+(Y-hy)*.35)/lw,c=(Y-hy)/lh,q=a*a+c*c;if(q<1){const m=.75*(1-q)*(1-q);r=mix(r,255,m);g=mix(g,255,m);b=mix(b,248,m)}d[p]=r;d[p+1]=g;d[p+2]=b;d[p+3]=cover*255}}
 reach(){let f=Math.max(this.r*1.6+.06,Math.hypot(this.tx,this.ty)+this.tr+.08);const B=this.B;for(let i=0;i<this.n;i++){const o=i*5;f=Math.max(f,Math.hypot(B[o],B[o+1])+B[o+3]+.2)}return f*f}
 /** Draws it into d (w by h), the middle at ox, oy, u pixels a unit. */
 draw(d,w,h,ox,oy,u,look){const R=this.r,B=this.B,top=R*1.75+.3,out=(R*1.62+.06)**2,tail=Math.hypot(this.tx,this.ty)+this.tr+.08,E=.012,px=1/u;
  for(let j=0,p=0;j<h;j++)for(let i=0;i<w;i++,p+=4){const X=(i+.5-ox)*px,Y=(oy-j-.5)*px;let on=X*X+Y*Y<Math.max(out,tail*tail);for(let b=0;b<this.n&&!on;b++){const o=b*5,a=X-B[o],c=Y-B[o+1],q=B[o+3]+.16;on=a*a+c*c<q*q}if(!on)continue;
   let z=top,near=9,at=0,hit=false;for(let s=0;s<26;s++){const e=this.dist(X,Y,z);if(e<near){near=e;at=z}if(e<.004*Math.max(.3,R)){hit=true;at=z;break}z-=e*.86;if(z<-top)break}
   if(!hit&&near*u>.6)continue;const c=this.dist(X,Y,at);let nx=this.dist(X+E,Y,at)-c,ny=this.dist(X,Y+E,at)-c,nz=this.dist(X,Y,at+E)-c;const l=1/(Math.sqrt(nx*nx+ny*ny+nz*nz)+1e-9);nx*=l;ny*=l;nz=Math.max(0,nz*l);
   const flat=Math.sqrt(Math.max(0,1-nz*nz)),cover=hit?cl(.5+Math.min(R,.5)*u*(1-flat)):cl(.5-near*u);if(cover<.01)continue;
   // the mirrored direction, a little different at each place, as in a room that is not endless
   let mx=2*nz*nx+X*.3,my=2*nz*ny+Y*.3,mz=2*nz*nz-1+at*.3;const q=1/Math.sqrt(mx*mx+my*my+mz*mz);mx*=q;my*=q;mz=mz*q+1;const g=1/Math.sqrt(mx*mx+my*my+mz*mz+1e-6),a=cl(N/2-.5+mx*g*(N/2-2),0,N-2),b=cl(N/2-.5-my*g*(N/2-2),0,N-2),ai=a|0,bi=b|0,f=a-ai,v=b-bi,t=(bi*N+ai)*3,w0=(1-f)*(1-v),w1=f*(1-v),w2=(1-f)*v,w3=f*v,S=N*3;
   const shut=this.n>2?.55+.45*cl(this.dist(X+nx*.16,Y+ny*.16,at+nz*.16)/.13):1,edge=.42*(1-nz)**4;for(let s=0;s<3;s++){const o=(look[t+s]*w0+look[t+3+s]*w1+look[t+S+s]*w2+look[t+S+3+s]*w3)*shut;d[p+s]=o+(250-o)*edge}d[p+3]=cover*255}}}
