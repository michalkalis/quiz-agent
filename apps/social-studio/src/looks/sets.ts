// The rooms around the mascot, each a still in two layers (behind and in front), drawn with the same camera.
export const SET_FRAG = `#version 300 es
precision highp float;out vec4 o;uniform vec2 F;uniform float Z;uniform vec2 CAM;uniform int S;uniform int L;
#define PI 3.14159265
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
vec2 hash2(vec2 p){return vec2(hash(p),hash(p+17.3));}
float noise(vec2 x){vec2 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float a=.5,r=0.;for(int i=0;i<5;i++){r+=a*noise(p);p=p*2.03+7.1;a*=.5;}return r;}
vec3 lin(vec3 c){return pow(c,vec3(2.2));}
float cap(vec3 p,vec3 a,vec3 b,float r){vec3 pa=p-a,ba=b-a;return length(pa-ba*clamp(dot(pa,ba)/dot(ba,ba),0.,1.))-r;}
float cyl(vec3 p,float h,float r,float e){vec2 d=vec2(length(p.xz)-r+e,abs(p.y)-h+e);return min(max(d.x,d.y),0.)+length(max(d,0.))-e;}
float box(vec3 p,vec3 b,float e){vec3 q=abs(p)-b+e;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-e;}
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
// ---- studio: microphone on an arm and the desk edge
const vec3 MP=vec3(-1.22,-.36,1.7);
vec3 mic(vec3 p){p=(p-MP)/.8;p.xy=rot(.62)*p.xy;p.yz=rot(-.30)*p.yz;return p;}
vec2 mapS(vec3 p){vec2 r=vec2(1e9,0);vec3 q=mic(p);
 float body=cyl(q-vec3(0,-.42,0),.44,.215,.05)*.8;float head=cyl(q-vec3(0,.26,0),.31,.275,.13)*.8;
 r=vec2(head,1);if(body<r.x)r=vec2(body,2);float ring=cyl(q-vec3(0,-.02,0),.035,.262,.02)*.8;if(ring<r.x)r=vec2(ring,3);
 float a=min(cap(p,MP+vec3(.18,-.34,-.1),vec3(-2.3,-.86,1.4),.052),cap(p,vec3(-2.3,-.86,1.4),vec3(-3.6,.4,1.2),.052));if(a<r.x)r=vec2(a,2);
 float k=cyl((p-vec3(-2.3,-.86,1.4)).xzy,.11,.12,.02);if(k<r.x)r=vec2(k,3);
 float d=box(p-vec3(0,-2.5,1.6),vec3(9.,1.5,1.5),.05);if(d<r.x)r=vec2(d,4);return r;}
// ---- bar: table top, candle glass, sheet of paper, pencil
vec2 mapB(vec3 p){vec2 r=vec2(box(p-vec3(0,-1.10,5.95),vec3(12.,.10,5.),.03),5);
 vec3 g=(p-vec3(1.50,-.68,1.75))/.75;float gl=max(cyl(g,.43,.33,.05),-cyl(g-vec3(0,.10,0),.43,.285,.05))*.75;if(gl<r.x)r=vec2(gl,6);
 float wx=cyl(g-vec3(0,-.20,0),.19,.24,.03)*.75;if(wx<r.x)r=vec2(wx,7);
 vec3 s=p-vec3(-.55,-.99,2.75);s.xz=rot(.22)*s.xz;float pa=box(s,vec3(1.0,.008,1.0),.004);if(pa<r.x)r=vec2(pa,8);
 vec3 a=vec3(.55,-.94,3.2),b=vec3(1.30,-.94,2.5);float pe=cap(p,a,b,.06);if(pe<r.x)r=vec2(pe,9);
 return r;}
vec2 map(vec3 p){return S==0?mapS(p):mapB(p);}
vec3 nrm(vec3 p){vec2 e=vec2(.002,-.002);return normalize(e.xyy*map(p+e.xyy).x+e.yyx*map(p+e.yyx).x+e.yxy*map(p+e.yxy).x+e.xxx*map(p+e.xxx).x);}
float shadow(vec3 p,vec3 l,float mx){float r=1.,t=.05;for(int i=0;i<40;i++){float h=map(p+l*t).x;r=min(r,8.*h/t);t+=clamp(h,.03,.3);if(r<.01||t>mx)break;}return clamp(r,0.,1.);}
vec3 studioShade(vec3 p,vec3 n,vec3 rd,float id){vec3 l=normalize(vec3(-.75,.55,.55)),b=normalize(vec3(.85,.35,-.45));vec3 kc=vec3(1.,.80,.58),bc=vec3(.35,.55,.85);
 vec3 alb=vec3(.018);float sp=.25,sh=30.;
 if(id<1.5){vec3 q=mic(p);float a=atan(q.x,q.z)*15.,y=q.y*36.;float m=smoothstep(.25,.75,abs(sin(a+y*.5))*abs(sin(a-y*.5)));alb=mix(vec3(.10),vec3(.012),m);sp=.5;sh=24.;}
 else if(id<2.5)alb=vec3(.020);else if(id<3.5){alb=lin(vec3(.62,.46,.28));sp=.9;sh=40.;}
 else{alb=lin(vec3(.23,.14,.09))*(.65+.7*fbm(vec2(p.x*.7,p.z*7.+p.y*9.)));sp=.10;sh=18.;}
 vec3 c=alb*(kc*max(dot(n,l),0.)*1.9*shadow(p+n*.01,l,4.)+bc*max(dot(n,b),0.)*.8+.16);
 c+=sp*(kc*pow(max(dot(n,normalize(l-rd)),0.),sh)+bc*.7*pow(max(dot(n,normalize(b-rd)),0.),sh));
 c+=.05*bc*pow(1.-max(dot(n,-rd),0.),4.);return c;}
vec3 bokeh(vec2 u){vec3 c=mix(lin(vec3(.13,.08,.07)),lin(vec3(.24,.13,.08)),smoothstep(-.5,.6,u.y+.25*fbm(u*2.)));
 c+=lin(vec3(.42,.22,.12))*exp(-dot(u-vec2(.25,.12),u-vec2(.25,.12))*5.)*.7;
 for(int k=0;k<3;k++){float sc=k==0?3.2:k==1?4.6:6.5;vec2 g=u*sc+float(k)*5.7;vec2 id=floor(g);for(int j=-1;j<2;j++)for(int i=-1;i<2;i++){vec2 q=id+vec2(i,j);vec2 h=hash2(q+float(k)*31.);if(h.x<.66)continue;vec2 ctr=(q+.2+.6*hash2(q+9.));float y=ctr.y/sc-float(k)*5.7/sc;float R=(.20+.20*h.y);float d=length(g-ctr);
   float disc=(1.-smoothstep(R-.045,R,d))*(.62+.38*smoothstep(R*.5,R*.95,d));vec3 t=h.y<.70?vec3(1.,.55,.20):h.y<.88?vec3(1.,.76,.45):vec3(.30,.62,.60);c+=t*disc*(.04+.12*fract(h.x*13.))*smoothstep(-.32,.0,y);}}
 return c;}
vec3 studioWall(vec2 u){vec2 q=u;float w=.105;float x=q.x/w+.3;float i=floor(x),f=fract(x)-.5;float slat=smoothstep(.50,.36,abs(f));float grain=.75+.5*fbm(vec2(q.x*40.+i*7.,q.y*2.2+i*3.));
 vec3 wood=lin(vec3(.46,.28,.17))*grain;vec3 c=mix(vec3(.004),wood,slat);
 float lamp=exp(-length((u-vec2(-.42,.16))*vec2(1.25,.9))*3.4)*2.0;float back=exp(-length((u-vec2(.34,-.12))*vec2(1.,.8))*4.2);
 c*=lamp*vec3(1.,.72,.45)*(1.-.25*f)+back*vec3(.16,.24,.36)*(1.+.5*f)+.055;return c;}
vec3 candle(vec3 p){return vec3(1.,.55,.22);}
vec4 render(vec2 f){vec2 u=(f*2.-F)/F.y;vec3 ro=vec3(0,CAM.x,13.),ta=vec3(0,CAM.y,0);vec3 w=normalize(ta-ro),x=normalize(cross(w,vec3(0,1,0))),y=cross(x,w);vec3 rd=normalize(u.x*x+u.y*y+(5.2*Z)*w);
 if(S==0&&L==0){vec3 c=vec3(0);for(int i=0;i<24;i++){float a=float(i)*2.399+hash(f)*6.28,r=sqrt((float(i)+.5)/24.)*.020;c+=studioWall(u+r*vec2(cos(a),sin(a)));}c/=24.;
  vec2 lp=u-vec2(-.50,.20);float d=length(lp*vec2(1.,.8));c+=vec3(1.,.70,.40)*(smoothstep(.105,.07,d)*1.6+.10*exp(-d*7.));return vec4(c,1);}
 float t=2.;vec2 h;bool hit=false;for(int i=0;i<200;i++){h=map(ro+rd*t);if(h.x<.0015){hit=true;break;}t+=h.x*.85;if(t>30.)break;}
 vec3 p=ro+rd*t;
 if(S==0){if(!hit)return vec4(0);return vec4(studioShade(p,nrm(p),rd,h.y),1);}
 // bar
 vec3 bg=bokeh(u);if(L==0)return vec4(bg,1);if(!hit)return vec4(0);
 vec3 n=nrm(p),cp=vec3(1.50,-.50,1.75);vec3 l=normalize(vec3(.45,.95,.75));vec3 tl=cp-p;float td=length(tl);tl/=td;
 vec3 kc=vec3(1.,.74,.50);vec3 alb;float sp=.0;vec3 em=vec3(0);
 if(h.y<5.5){vec2 g=p.xz;float plank=floor(g.y/1.35+.35);float gr=fbm(vec2(g.x*.9+plank*9.,g.y*9.))*.7+.3*fbm(vec2(g.x*3.,g.y*42.));alb=lin(vec3(.42,.23,.13))*(.35+1.25*gr);float e=abs(fract(g.y/1.35+.35)-.5);alb*=mix(.25,1.,smoothstep(.5,.485,e));sp=.22;}
 else if(h.y<6.5){alb=vec3(.05,.03,.02);sp=1.2;em=vec3(1.,.42,.12)*(.10+.75*exp(-pow((p.y+.62)/.26,2.)));}
 else if(h.y<7.5){alb=lin(vec3(.95,.85,.70));em=vec3(1.,.5,.18)*.8;}
 else if(h.y<8.5){vec3 s=p-vec3(-.55,-.99,2.75);s.xz=rot(.22)*s.xz;alb=lin(vec3(.93,.90,.83));float ln=abs(fract(s.z*3.1)-.5);float on=step(-.72,s.x)*step(s.x,.78)*step(-.80,s.z)*step(s.z,.80);alb=mix(alb,lin(vec3(.52,.55,.62)),on*(1.-smoothstep(.02,.05,ln)));
   float row=floor(s.z*3.1);float len=-.72+.35+.75*hash(vec2(row,3.));float wr=abs(s.z*3.1-row-.62-.13*sin(s.x*38.+row*4.)*(.6+.4*sin(s.x*13.+row)));alb=mix(alb,lin(vec3(.10,.14,.34)),step(-.68,s.x)*step(s.x,len)*(1.-smoothstep(.03,.07,wr))*step(row,.5)*step(-2.5,row));}
 else{alb=lin(vec3(.86,.62,.12));vec3 a=vec3(.55,-.94,3.2),b=vec3(1.30,-.94,2.5);float k=dot(p-a,normalize(b-a));alb=k<.08?vec3(.02):k<.22?lin(vec3(.87,.68,.48)):alb;sp=.2;}
 float sh=shadow(p+n*.01,l,5.);vec3 c=alb*(kc*max(dot(n,l),0.)*(.30+.55*exp(-dot(p.xz-vec2(-.2,1.6),p.xz-vec2(-.2,1.6))*.09))*mix(.35,1.,sh)+vec3(1.,.50,.20)*(max(dot(n,tl),0.)*.6+.4)*1.5/(1.+td*td*1.4)+vec3(.050,.040,.045));
 vec3 rr=reflect(rd,n);float fr=pow(1.-max(dot(n,-rd),0.),4.);c+=sp*fr*bokeh(vec2(u.x,.12+.35*rr.y))*1.6+sp*kc*.12*pow(max(dot(n,normalize(l-rd)),0.),40.)*sh+em;
 return vec4(c,1);}
void main(){vec4 a=vec4(0);for(int i=0;i<9;i++){vec2 d=vec2(i%3,i/3)/3.-.333;vec4 c=render(gl_FragCoord.xy+d);a+=vec4(c.rgb*c.a,c.a);}a/=9.;vec3 c=a.rgb/max(a.a,.001);c=c/(1.+c*.35)*1.18;c=pow(clamp(c,0.,1.),vec3(1./2.2));c+=(hash(gl_FragCoord.xy)-.5)*.012;o=vec4(c*a.a,a.a);}`;
