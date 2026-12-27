const TAU=Math.PI*2,cl=(x,a=0,b=1)=>x<a?a:x>b?b:x,mix=(a,b,t)=>a+(b-a)*t,ease=t=>{t=cl(t);return t*t*(3-2*t)},TURN=2.4;
const ABC="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_",CODE=Object.fromEntries([...ABC].map((c,i)=>[c,i/63]));
const unrow=s=>Float32Array.from(s,c=>CODE[c]),read=(row,at)=>{if(at<0||at>=row.length)return 0;const i=at|0;return mix(row[i],row[Math.min(row.length-1,i+1)],at-i)};
/** One number on a spring: s[i] where it is, s[i+1] how fast. Says how much it still moves. */
function pull(s,i,to,hz,z,DT=1/30){const w=hz*TAU;let y=s[i],v=s[i+1];for(let k=0;k<4;k++){v+=(w*w*(to-y)-2*z*w*v)*DT/4;y+=v*DT/4}s[i]=y;s[i+1]=v;return Math.abs(v)*.05+Math.abs(to-y)}

// ---- colour says who has the turn
const hex=h=>[h>>16&255,h>>8&255,h&255],to=(a,b,t)=>[mix(a[0],b[0],t),mix(a[1],b[1],t),mix(a[2],b[2],t)];
const TONE={you:[0xffffff,0xfcf3a2,0xf0dc1c,0xcdb90a,0x988706,0xfbf0a0],on:[0xffffff,0xfaf2a0,0xe6d61a,0xa3b52c,0x458541,0xc4db86],ask:[0xffffff,0xffe0b4,0xf4a748,0xe07d1c,0xa14e0c,0xffd9a6],
 done:[0xffffff,0xe2f3c8,0xa4d572,0x58a54c,0x277434,0xc9e9ad],rest:[0xfcfcf9,0xe9e9df,0xcfd0c1,0xafb2a1,0x8b907d,0xe6e6da],fail:[0xffffff,0xffdcd5,0xee8577,0xcc4a3d,0x8c271f,0xffc9bf]};
const TONEOF={still:"you",listening:"you",thinking:"on",working:"on",speaking:"on",ask:"ask",done:"done",stopped:"rest",failed:"fail"};
/** What a surface that leans this way shows: a picture of 128 by 128, made once for each tone. A pixel only looks it up. */
const M=128;function shine([white,pale,gold,olive,deep,back],plain=false){const t=new Uint8Array(M*M*3),[W,P,G,O,D,B]=[white,pale,gold,olive,deep,back].map(hex),half=M/2-1;
 for(let j=0;j<M;j++)for(let i=0;i<M;i++){let x=(i-half)/half,y=(half-j)/half,d=Math.hypot(x,y);if(d>1){x/=d;y/=d;d=1}
  const z=Math.sqrt(Math.max(0,1-d*d)),ax=2*z*x,ay=2*z*y,rx=ax*.42+ay*.91,ry=ay*.42-ax*.91;let c;                // what is mirrored, in a room that lies on its side
  if(plain){const k=ease((ry+.75)/1.6);c=k<.5?to(O,G,k*2):to(G,P,k*2-1);c=to(c,D,.55*ease((-ry-.35)*1.6));c=to(c,W,ease((.55-Math.hypot(ax+.45,ay-.5))*3))}
  else{const e=ry+.5-.3*rx*rx,deepest=.72*(1-.25*d);                                                         // light or shadow side. The edge stands upright at the right, like on a moon: a line across would be a mouth
   c=e>0?to(G,P,ease(e*1.05)):to(to(O,D,deepest),to(G,B,ease((-e-.45)*2)),ease((-e-.04)*1.5));
   if(e>0)c=to(c,O,.4*ease(1-e/.3));else c=to(c,O,.85*ease(1+e/.16));
   c=to(c,W,.92*ease((.44-Math.hypot((ax+.42)*.8,(ay-.6)*1.25))*7));                                         // a window up on the left
   c=to(c,W,.5*ease((.2-Math.hypot((x-.62)*1.1,y+.5))*6))}                                                   // and its light where it leaves the drop again
  const rim=Math.pow(1-z,3.2);c=to(c,y>0?W:B,.5*rim);c=to(c,O,.55*Math.pow(d,14));
  const k=(j*M+i)*3;t[k]=c[0];t[k+1]=c[1];t[k+2]=c[2]}return t}
const DOT={};for(const k in TONE)DOT[k]=shine(TONE[k],true);

// ---- plain pixels
class Pixels{constructor(){this.c=document.createElement("canvas");this.g=this.c.getContext("2d",{willReadFrequently:true})}
 size(w,h){w=Math.ceil(w);h=Math.ceil(h);if(this.w!==w||this.h!==h){this.c.width=this.w=w;this.c.height=this.h=h;this.img=this.g.createImageData(w,h)}else this.img.data.fill(0);return this.img.data}
 put(ctx,x,y,a=1,w=this.w,h=this.h){this.g.putImageData(this.img,0,0);ctx.globalAlpha=a;ctx.drawImage(this.c,Math.round(x),Math.round(y),w,h);ctx.globalAlpha=1}}
/** Drops that flow into one another. B: x, y, r for each; u: pixels a unit; q: how far they are stretched up while their area stays; a: how far they swing as a triangle; tip: how narrow they are at the top. */
function metal(d,w,h,B,n,ox,oy,u,q,a,tip,look,shade=.2){const e=Math.exp(q*.5);let R=0;for(let b=0;b<n;b++)R+=B[b*3+2]**2;R=Math.sqrt(R)*.5;
 for(let j=0,k=0;j<h;j++)for(let i=0;i<w;i++,k+=4){let X=(i+.5-ox)/u*e,Y=(oy-j-.5)/u/e;
  if(tip){const y=(tip>0?Y:-Y)/R*.29;X/=1-Math.abs(tip)*ease((y+.3)/1.05)}
  if(a){const r=Math.hypot(X,Y)+1e-6,s=Y/r,m=1+a*(3*s-4*s*s*s);X/=m;Y/=m}
  let f=0,gx=0,gy=0;for(let b=0;b<n;b++){const x=X-B[b*3],y=Y-B[b*3+1],r=B[b*3+2],dd=1/(x*x+y*y+1e-5),v=r*r*dd;f+=v;gx-=2*v*x*dd;gy-=2*v*y*dd}
  if(f<.42)continue;const g=Math.sqrt(gx*gx+gy*gy)+1e-6,cover=cl(.5+(f-1)/g*u),dark=f<1.2?shade*cl((Math.min(f,1)-.42)/.58)**2*cl(.7+(j+.5-oy)/u*.6,.3,1):0,all=cover+dark*(1-cover);if(all<.004)continue;
  // the surface as a height over the field: it is smooth where drops meet, and exactly a ball where there is one
  const F=Math.max(f,1.0001),lean=R/(F*F*Math.sqrt(1-1/F)*(1+F*F*.008)),vx=-gx*lean,vy=gy*lean,one=(M/2-1)/Math.sqrt(vx*vx+vy*vy+1),t=((M/2+vy*one|0)*M+(M/2+vx*one|0))*3,m=cover/all;
  d[k]=mix(74,look[t],m);d[k+1]=mix(70,look[t+1],m);d[k+2]=mix(32,look[t+2],m);d[k+3]=all*255}}
