// The plush mascot (founder pick 2026-12-22, "Rozcuchaná v plyši") as one fragment shader: a signed distance
// field with a short volumetric pile. Pose comes from uniforms (see poses.ts). Drawn by `npm run host`, never live.
// Source of the look: docs/design/variants/mascot-2026-12-22/muse.html (character 0).
export const PLUSH_FRAG = `#version 300 es
precision highp float;out vec4 o;uniform vec2 R;uniform int P;uniform float Z;uniform float M;uniform float B;uniform vec2 G;uniform vec2 HD;uniform vec3 A[4];
#define C 0
#define PI 3.14159265
float hash(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float noise(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(hash(i),hash(i+vec3(1,0,0)),f.x),mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x),f.y),mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x),mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x),f.y),f.z);}
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
float ell(vec3 p,vec3 r){float k0=length(p/r),k1=length(p/(r*r));return k0*(k0-1.)/k1;}
float cap(vec3 p,vec3 a,vec3 b,float ra,float rb){vec3 pa=p-a,ba=b-a;float h=clamp(dot(pa,ba)/dot(ba,ba),0.,1.);return length(pa-ba*h)-mix(ra,rb,h);}
// quadratic bezier limb, sampled
float limb(vec3 p,vec3 a,vec3 b,vec3 c,float ra,float rb){float d=1e9;vec3 q=a;for(int i=1;i<=18;i++){float t=float(i)/18.;vec3 n=mix(mix(a,b,t),mix(b,c,t),t);d=min(d,cap(p,q,n,mix(ra,rb,t-1./18.),mix(ra,rb,t)));q=n;}return d;}
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
float rc(vec3 p,vec3 a,vec3 b,float r1,float r2){vec3 ba=b-a;float l2=dot(ba,ba),rr=r1-r2,a2=l2-rr*rr,il2=1./l2;vec3 pa=p-a;float y=dot(pa,ba),z=y-l2;vec3 xx=pa*l2-ba*y;float x2=dot(xx,xx),y2=y*y*l2,z2=z*z*l2,k=sign(rr)*rr*rr*x2;
 if(sign(z)*a2*z2>k)return sqrt(x2+z2)*il2-r2;if(sign(y)*a2*y2<k)return sqrt(x2+y2)*il2-r1;return(sqrt(x2*a2*il2)+y*rr)*il2-r1;}
// a tapering lock: true round cones, so the taper has no ribs
float lk(vec3 p,vec3 a,vec3 b,vec3 c,float ra,float rb){float d=1e9;vec3 q=a;for(int i=1;i<=12;i++){float t=float(i)/12.;vec3 n=mix(mix(a,b,t),mix(b,c,t),t);float u=rc(p,q,n,mix(ra,rb,t-1./12.),mix(ra,rb,t));d=min(d,u);q=n;}return d;}

vec3 lin(vec3 c){return pow(c,vec3(2.2));}

vec3 hc;float tl,ez,fz;
vec3 aL0,aL1,aL2,aR0,aR1,aR2,lL0,lL1,lL2,lR0,lR1,lR2;
vec3 H(vec3 p){p-=hc;p.xy=rot(tl)*p.xy;return p;}
vec3 HR(){return C==1?vec3(.90,.84,.78):C==2?vec3(1.20,1.04,.98):C==3?vec3(.72,.66,.62):C==4?vec3(1.02,.86,.84):vec3(.99,.92,.86);}
float headSD(vec3 h){vec3 r=HR();return smin(ell(h,r),ell(h-vec3(0,-.30*r.y,.03),vec3(r.x*1.05,r.y*.74,r.z*.98)),.3);}
vec3 trc(vec3 o,vec3 d){float t=0.;for(int i=0;i<18;i++)t+=headSD(o+d*t);return o+d*t;}
vec2 eyeP(){return C==1?vec2(.37,-.02):C==2?vec2(.46,-.02):C==3?vec2(.27,.02):C==4?vec2(.42,.02):vec2(.335,.06);}
float eyeR(){return C==2?.098:C==3?.066:C==4?.082:.082;}
vec3 mzC(){return vec3(0,C==1?-.25:C==2?-.32:C==3?-.19:C==4?-.24:-.26,fz-(C==1?.12:.07));}
vec3 mzR(){return C==1?vec3(.32,.19,.20):C==2?vec3(.44,.26,.23):C==3?vec3(.29,.19,.18):C==4?vec3(.36,.21,.20):vec3(.38,.235,.22);}
vec3 rt[9];const float LA[9]=float[9](-1.17,-.77,-.37,.03,.43,.83,1.23,-.30,.22);
void prep(){hc=vec3(0,.38+HD.y,0);tl=HD.x;aR0=vec3(.60,-.70,0);aL0=vec3(-.60,-.70,0);aL1=A[0];aL2=A[1];aR1=A[2];aR2=A[3];
 for(int i=0;i<9;i++){float a=LA[i]*(C==1&&i<7?.55:1.),z=i>6?.40:0.;float q=sqrt(1.-z*z);vec3 d=vec3(sin(a)*q,cos(a)*q,z);rt[i]=trc(d*2.6,-d)*.95;}
 ez=trc(vec3(eyeP(),2.5),vec3(0,0,-1)).z;fz=trc(vec3(0,C==2?-.32:-.24,2.5),vec3(0,0,-1)).z;}
float hair(vec3 h){float d=1e9,sc=C==3?.72:C==2?1.12:1.;if(length(h)>2.5)return 1.;
 for(int i=0;i<9;i++){if(C==1&&(i<2||i==6||i>7))continue;float a=LA[i],k=float(i-3);vec3 c=rt[i];float b=C==1?a*.9:a;vec3 o=vec3(sin(b),cos(b),0.),t=vec3(o.y,-o.x,0.);
  float l=i>6?.27:.27+.08*sin(k*2.7+1.),s=i>6?(i==7?-.13:.14):.17*sin(k*1.9+.6);if(C==4){l=.22+.04*sin(k*2.);s=.20;}if(C==1){l=i==7?.26:.36+.07*sin(k*2.7+1.);s=.16;}l*=sc;s*=sc;
  d=min(d,lk(h,c,c+o*l*.75+t*s*.15,c+o*l+t*s+vec3(0,0,.03),(C==1?.23:.20)*sc,.075*sc));}
 return d;}
float torso(vec3 p){vec3 q=p;q.x=abs(q.x);
 if(C==1)return smin(ell(p-vec3(0,-1.10,0),vec3(.98,.90,.80)),cap(q,vec3(.40,-1.60,.08),vec3(.42,-1.88,.14),.34,.27),.12);
 if(C==2)return smin(ell(p-vec3(0,-1.24,0),vec3(.66,.66,.58)),cap(q,vec3(.30,-1.60,.08),vec3(.34,-1.88,.16),.28,.24),.12);
 if(C==3){vec3 c=p-vec3(P==1?0.:-.08,-1.0,0);if(P==0)c.xy=rot(-.10)*c.xy;float d=smin(ell(c,vec3(.50,.62,.44)),ell(c-vec3(0,-.28,.03),vec3(.58,.44,.50)),.2);return smin(d,min(limb(p,lR0,lR1,lR2,.21,.17),limb(p,lL0,lL1,lL2,.21,.17)),.14);}
 if(C==4)return smin(ell(p-vec3(0,-1.22,0),vec3(1.08,.84,.90)),cap(q,vec3(.52,-1.78,.3),vec3(.58,-1.88,.62),.28,.24),.10);
 return smin(ell(p-vec3(0,-1.12,0),vec3(.78,.86,.68)),cap(q,vec3(.38,-1.6,.10),vec3(.44,-1.88,.20),.30,.26),.14);}
float armR(){return C==3?.165:C==2?.19:.205;}
float arms(vec3 p){float a=armR();return min(limb(p,aR0,aR1,aR2,a*1.12,a),limb(p,aL0,aL1,aL2,a*1.12,a));}
float ho(vec3 p,vec3 h,float r){return smin(length(p-h)-r,length(p-h-vec3((h.x>0.?-1.:1.)*r*.72,r*.42,.05))-r*.40,.12);}
float hands(vec3 p){float r=armR()*1.22;float d=min(ho(p,aR2,r),ho(p,aL2,r));if(C==3)d=min(d,min(length(p-lR2)-.215,length(p-lL2)-.215));else{p.x=abs(p.x);vec3 q=p-(C==1?vec3(.42,-1.96,.28):C==2?vec3(.36,-1.95,.30):C==4?vec3(.62,-1.88,.86):vec3(.48,-1.95,.34));q.xz=rot(-.3)*q.xz;d=min(d,ell(q,C==4?vec3(.29,.29,.24):vec3(.31,.20,.37)));}return d;}
vec3 earC(){vec3 r=HR();return vec3(r.x*1.02,C==2?-.02:.02,-.05);}
float earR(){return C==2?.34:C==3?.20:C==1?.24:.27;}
float ears(vec3 h){h.x=abs(h.x);vec3 c=earC();float r=earR();return ell(h-c,vec3(r,r*1.02,r*.52));}
float earIn(vec3 h){h.x=abs(h.x);vec3 c=earC();return length(h.xy-c.xy)-earR()*.58;}
float bar(vec3 p){return C==3?length(vec2(p.y-2.06-.03*sin(p.x*2.),p.z-.02))-.115:1e9;}
float mask(vec2 p){p.x=abs(p.x);
 if(C==1)return ell(vec3(p-vec2(0,-.08),0),vec3(.68,.47,1));
 if(C==2)return smin(ell(vec3(p-vec2(.40,.06),0),vec3(.46,.44,1)),ell(vec3(p-vec2(0,-.26),0),vec3(.84,.42,1)),.16);
 if(C==3)return smin(ell(vec3(p-vec2(.23,.05),0),vec3(.29,.29,1)),ell(vec3(p-vec2(0,-.15),0),vec3(.50,.30,1)),.10);
 if(C==4)return smin(ell(vec3(p-vec2(.34,.06),0),vec3(.40,.38,1)),ell(vec3(p-vec2(0,-.18),0),vec3(.72,.38,1)),.14);
 return smin(ell(vec3(p-vec2(0,.02),0),vec3(.66,.56,1)),ell(vec3(p-vec2(0,-.24),0),vec3(.62,.38,1)),.14);}
float bmask(vec3 p){vec2 c=C==1?vec2(0,-1.22):C==2?vec2(0,-1.30):C==3?vec2(P==1?0.:-.09,-1.12):C==4?vec2(0,-1.20):vec2(0,-1.22);vec2 r=C==1?vec2(.52,.46):C==2?vec2(.36,.36):C==3?vec2(.32,.38):C==4?vec2(.62,.50):vec2(.44,.48);return ell(vec3(p.xy-c,0),vec3(r,1));}
const float AMP=.062;
// x distance to the skin, y material, z length of the pile there
vec3 mp(vec3 p){vec3 h=H(p);float hd=headSD(h);float f=smin(hd,hair(h),.11);float to=torso(p);f=smin(f,to,C==1?.70:C==4?.26:C==3?.16:.16);f=smin(f,arms(p),.10);
 float coat=C==5?0.:AMP;
 if(h.z>0.&&hd<to+.05){float m=mask(h.xy);f+=.045*smoothstep(.03,-.05,m)-.030*exp(-pow((m-.05)/.06,2.));coat*=smoothstep(-.015,.035,m);
  if(m<.02)f=smin(f,ell(h-mzC(),mzR()),.10);}
 vec3 r=vec3(f,1.,coat);float s=hands(p);if(s<r.x)r=vec3(s,2.,C==5?0.:AMP*.8);
 float e=ears(h);if(e<r.x){float k=earIn(h);r=vec3(e+(h.z>-.05?.05*smoothstep(.02,-.06,k):0.),k<0.&&h.z>-.05?6.:1.,C==5?0.:AMP*.8*(h.z>-.05?smoothstep(-.02,.03,k):1.));}
 if(P==0){vec3 q=h;q.xy-=G;q.x=abs(q.x);float er=eyeR();float y=ell(q-vec3(eyeP(),ez-.045),vec3(er,er*max(1.12*B,.13),.055));if(y<r.x)r=vec3(y,3.,0.);}
 float b=bar(p);if(b<r.x)r=vec3(b,5.,0.);return r;}
vec3 nrm(vec3 p){vec2 e=vec2(.0025,-.0025);return normalize(e.xyy*mp(p+e.xyy).x+e.yyx*mp(p+e.yyx).x+e.yxy*mp(p+e.yxy).x+e.xxx*mp(p+e.xxx).x);}
const vec3 LD=normalize(vec3(.45,.95,.75));
float shade(vec3 p){float r=1.,t=.08;for(int i=0;i<30;i++){float h=mp(p+LD*t).x;r=min(r,4.5*h/t);t+=clamp(h,.04,.3);if(r<.01||t>5.)break;}return smoothstep(0.,1.,clamp(r,0.,1.));}
float ao(vec3 p,vec3 n){float a=0.,s=1.;for(int i=1;i<6;i++){float h=.08*float(i);a+=(h-mp(p+n*h).x)*s;s*=.70;}return clamp(1.-1.0*a,0.,1.);}
vec3 FUR(){return lin(C==1?vec3(.80,.43,.25):C==2?vec3(.66,.33,.20):C==3?vec3(.78,.39,.21):C==4?vec3(.56,.29,.20):C==5?vec3(.58,.265,.16):vec3(.61,.29,.18));}
vec3 SKIN(){return lin(C==0||C==4?vec3(.93,.58,.38):C==5?vec3(.95,.66,.47):vec3(.98,.82,.68));}
vec3 CRM(){return lin(vec3(.99,.88,.76));}
vec3 HAND(){return lin(C==1?vec3(.93,.66,.47):C==3?vec3(.52,.27,.19):vec3(.91,.57,.38));}
vec4 ink(vec3 h){vec2 q=h.xy,a=vec2(abs(q.x),q.y),e=eyeP();vec3 dk=lin(vec3(.13,.07,.06));vec4 r=vec4(0);float px=.007,k;vec3 m=mzC(),mr=mzR();float z=mr.x/.38;
 if(C==0||C==4||C==5){k=1.-smoothstep(-.02,.02,ell(vec3(q-m.xy,0),vec3(mr.xy*.98,1)));r=vec4(CRM(),k);k=1.-smoothstep(-.012,.012,length(a-e)-eyeR()*(C==4?1.75:1.85));r=mix(r,vec4(CRM(),1),k);}
 vec2 ck=vec2(e.x+eyeR()*1.7,m.y+.03);float c=(1.-smoothstep(.0,.20*max(z,.8),length((a-ck)*vec2(1.,1.25))))*.62;r=mix(r,vec4(lin(vec3(.98,.50,.44)),1),c*(1.-.6*r.a));if(r.a<c)r.a=c;
 vec2 n=a-m.xy-vec2(.055*z,.095*z);n=rot(.5)*n;k=1.-smoothstep(-px,px,length(n*vec2(1.,1.6))-.027*z);r=mix(r,vec4(dk,1),k);
 if(M>.10){float w=.135*z*(.74+.26*M),hh=.135*z*max(M,.22);vec2 u=q-vec2(0,m.y);float d=max(ell(vec3(u,0),vec3(w,hh,1)),u.y);k=1.-smoothstep(-px,px,d-.012);r=mix(r,vec4(lin(vec3(.42,.12,.11)),1),k);
  k=1.-smoothstep(-px,px,max(ell(vec3(u-vec2(0,-hh*1.02),0),vec3(w*.62,hh*.55,1)),d));r=mix(r,vec4(lin(vec3(.96,.48,.44)),1),k);}
 else{float w=.115*z;vec2 u=q-vec2(0,m.y+.045*z);float x=max(abs(length(u)-w)-.0135*max(z,.85),u.y+w*.50);x=min(x,length(vec2(abs(u.x)-w*.866,u.y+w*.50))-.0135*max(z,.85));k=1.-smoothstep(-px,px,x);r=mix(r,vec4(dk,1),k);}
 if(P==1){vec2 v=a-(e-vec2(0,.03));float ww=eyeR()*1.05,th=.021*max(z,.85);float x=max(abs(length(v)-ww)-th,-v.y);x=min(x,min(length(v-vec2(ww,0)),length(v+vec2(ww,0)))-th);k=1.-smoothstep(-px,px,x);r=mix(r,vec4(dk,1),k);}
 return r;}
vec3 tone(vec3 c){return mix(c,.74+.26*(1.-exp(-(c-.74)/.26)),step(.74,c));}
vec3 soft(vec3 alb,vec3 n,vec3 rd,float sh,float a){float df=clamp(dot(n,LD)*.5+.5,0.,1.);float nv=clamp(dot(n,-rd),0.,1.);vec3 c=alb*(df*mix(.55,1.,sh)*1.12+(.46+.20*n.y)*a);c+=alb*alb*.30*(1.-df)*a;return c;}
vec3 furAlb(vec3 p,float id){vec3 c=FUR();if(id>1.5&&id<2.5)return HAND();if(C!=1&&(C!=4||P==1)){vec3 h=H(p);if(p.z>0.&&headSD(h)>torso(p)&&arms(p)>.05){float k=1.-smoothstep(-.03,.03,bmask(p));c=mix(c,C==3||C==2?mix(SKIN(),HAND(),C==2?.7:.35):HAND(),k);}}return c;}
vec4 ground(vec3 ro,vec3 rd){if(C==3)return vec4(0);float tf=(-2.15-ro.y)/rd.y;if(rd.y>=0.)return vec4(0);vec3 p=ro+rd*tf;return vec4(.16,.07,.05,.24*(1.-smoothstep(.25,C==4?1.6:1.4,length(p.xz*vec2(.9,1.)-vec2(-.05,.15)))));}
vec3 skinShade(vec3 p,vec3 id,vec3 rd){vec3 n=nrm(p),q=H(p),alb;float sh=shade(p+n*.03),a=ao(p,n);
 if(id.y>2.5&&id.y<3.5){vec3 c=lin(vec3(.075,.045,.045))*(.8+.4*sh);q.xy-=G;vec2 g=vec2(q.x-sign(q.x)*eyeP().x,q.y-eyeP().y);float s=length(g-eyeR()*vec2(.30,.38))-eyeR()*.27;c+=.05*pow(1.-clamp(dot(n,-rd),0.,1.),2.);return mix(c,vec3(1),(1.-smoothstep(-.006,.006,s))*step(.6,B));}
 if(id.y>4.5&&id.y<5.5)alb=lin(vec3(.84,.68,.48))*(.9+.2*noise(p*vec3(3.,26.,26.)));
 else if(id.y>5.5)alb=mix(SKIN(),lin(vec3(.95,.55,.45)),.25);
 else{alb=furAlb(p,id.y);if(q.z>0.&&id.y<1.5&&headSD(q)<torso(p)+.06){float m=mask(q.xy);float k=1.-smoothstep(-.006,.006,m);if(k>0.){vec4 i=ink(q);alb=mix(alb,mix(SKIN(),i.rgb,i.a),k);}}}
 vec3 c=soft(alb,n,rd,sh,a);float nv=clamp(dot(n,-rd),0.,1.);c+=mix(alb,vec3(1),.4)*pow(1.-nv,3.)*.22*a;if(dot(alb,vec3(1))>.25)c+=.06*pow(clamp(dot(n,normalize(LD-rd)),0.,1.),22.)*sh;return c;}
vec4 render(vec2 f){vec2 u=(f*2.-R)/R.y;vec3 ro=vec3(0,.25,13.),ta=vec3(0,-.05,0);vec3 w=normalize(ta-ro),x=normalize(cross(w,vec3(0,1,0))),y=cross(x,w);vec3 rd=normalize(u.x*x+u.y*y+(5.2*Z)*w);
 float t=9.;vec3 h=vec3(1);bool hit=false;for(int i=0;i<150;i++){h=mp(ro+rd*t);float d=h.x-h.z;if(d<.0015){hit=true;break;}t+=d*.72;if(t>18.)break;}
 vec4 gr=ground(ro,rd);if(!hit)return gr;
 vec3 col=vec3(0);float al=0.;
 if(h.z<.004){col=skinShade(ro+rd*t,h,rd);al=1.;}
 else{vec3 p0=ro+rd*t,n0=nrm(p0);float sh=shade(p0+n0*.05),a=ao(p0,n0);float nv=clamp(dot(n0,-rd),0.,1.);vec3 al0=furAlb(p0,h.y);float cl=noise(p0*5.);
  vec3 L=soft(al0,n0,rd,sh,a);vec3 sheen=mix(al0,vec3(1.,.88,.76),.45)*pow(1.-nv,1.8)*.42*a;
  for(int i=0;i<150;i++){vec3 q=ro+rd*t;vec3 m=mp(q);
   if(m.z<.004&&m.x<.0025){col+=(1.-al)*skinShade(q,m,rd);al=1.;break;}
   if(m.x<.002){col+=(1.-al)*L*.62;al=1.;break;}
   if(m.x<m.z){float hg=m.x/m.z;vec3 sp=q-n0*m.x;sp+=vec3(.22*cl-.11,.38,0)*m.x;float s=noise(sp*44.)*.62+noise(sp*88.)*.46;float de=smoothstep(.0,.26,s*(.80+.34*cl)-hg*.84-.02);
    if(de>.01){float a1=de*.40;vec3 c=L*mix(.66,1.14,hg)*(.86+.30*noise(sp*30.))+sheen*hg;col+=(1.-al)*a1*c;al+=(1.-al)*a1;if(al>.985){al=1.;break;}}t+=.0065;}
   else t+=max(.0065,(m.x-m.z)*.7);if(t>18.)break;}
  col/=max(al,.001);}
 vec3 cc=pow(clamp(tone(col),0.,1.),vec3(1./2.2));float A=al+gr.a*(1.-al);return vec4((cc*al+gr.rgb*gr.a*(1.-al))/max(A,.001),A);}
void main(){prep();vec4 a=vec4(0);for(int i=0;i<4;i++){vec2 d=vec2(i%2,i/2)*.5-.25;vec4 c=render(gl_FragCoord.xy+d);a+=vec4(c.rgb*c.a,c.a);}o=a/4.;}`;
