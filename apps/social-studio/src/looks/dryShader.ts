// The plush mascot with a calm, bright face and scene light (founder 2026-12-25: the first videos were
// "too childish", then half-closed eyes looked "stoned": cute and awake, only not for small children). Same figure as src/host/plushShader.ts; only the light, the eyelids, the brows and the
// mouth are opened up as uniforms, and the camera can frame a part of a tall picture.
import {PLUSH_FRAG} from '../host/plushShader';

const swap = (src: string, from: string, to: string) => {
	if (!src.includes(from)) throw new Error(`dryShader: not found: ${from.slice(0, 60)}`);
	return src.replaceAll(from, to);
};

const UNIFORMS = `uniform vec2 F;uniform vec2 O;uniform vec2 LID;uniform float ES;uniform vec2 BR;uniform float SM;uniform float BL;uniform float GS;uniform vec2 CAM;
uniform vec3 LD;uniform vec3 KC;uniform vec3 AC;uniform vec3 RD;uniform vec3 RC;
float lidY(float x){return .152*(1.-2.*(x<0.?LID.x:LID.y));}`;

let s = PLUSH_FRAG;
s = swap(s, '#define C 0', `${UNIFORMS}\n#define C 0`);
s = swap(s, 'const vec3 LD=normalize(vec3(.45,.95,.75));', '');
// Light: key and fill get a colour, plus a rim from behind.
s = swap(s, 'vec3 c=alb*(df*mix(.55,1.,sh)*1.12+(.46+.20*n.y)*a);c+=alb*alb*.30*(1.-df)*a;return c;', 'vec3 c=alb*(df*df*mix(.35,1.,sh)*1.35*KC+(.46+.20*n.y)*a*AC);c+=alb*alb*.30*(1.-df)*a*AC;c+=mix(alb,vec3(1),.25)*RC*pow(1.-nv,2.2)*clamp(dot(n,RD)*.7+.3,0.,1.)*a;return c;');
s = swap(s, '*.42*a;', '*.42*a*(KC*.6+AC*.4);');
s = swap(s, '*.22*a;if(dot', '*.22*a*(KC*.6+AC*.4);if(dot');
s = swap(s, ',22.)*sh;return c;}', ',22.)*sh*KC;return c;}');
// Eyelids cut the eyeball flat from above; the lid itself is drawn on the skin.
s = swap(s, 'float y=ell(q-vec3(eyeP(),ez-.045),vec3(er,er*max(1.12*B,.13),.055));', 'float y=ell(q-vec3(eyeP(),ez-.045),vec3(er*ES,er*1.12*ES,.055));y=max(y,(h.y-eyeP().y)-lidY(h.x)+.004);');
s = swap(s, 'vec2 ck=vec2(e.x', `{float ly=lidY(q.x),ey=a.y-e.y;float ring=length(a-e)-.152;k=(1.-smoothstep(.012,.034,ring))*smoothstep(-px,px,ey-ly)*step(.02,x_lid(q.x));r=mix(r,vec4(lin(vec3(.89,.54,.35)),1),k);k=(1.-smoothstep(-.004,.010,ring-.006))*(1.-smoothstep(-px,px,abs(ey-ly)-.0125))*step(.02,x_lid(q.x));r=mix(r,vec4(dk,1),k);
  vec2 b=a-vec2(e.x+.01,e.y+.222+(q.x<0.?BR.x:BR.y));b.y+=b.x*b.x*2.2;b.x-=clamp(b.x,-.075,.075);k=1.-smoothstep(-.010,.010,length(b)-.023);r=mix(r,vec4(lin(vec3(.30,.13,.08)),1),k);}
 vec2 ck=vec2(e.x`);
s = swap(s, 'vec4 ink(vec3 h){', 'float x_lid(float x){return x<0.?LID.x:LID.y;}\nvec4 ink(vec3 h){');
s = swap(s, '))*.62;r=mix', '))*.62*BL;r=mix');
// Mouth: a small closed smile, SM moves it from even (0) to one-sided (1).
// The catchlight follows the pupil size.
s = swap(s, 'else{float w=.115*z;', 'else if(SM<1.5){vec2 u=q-vec2(.012*SM,m.y-.062*z);float g=.16*SM+2.*mix(3.6,2.4,SM)*u.x;u.y-=.16*SM*u.x+mix(3.6,2.4,SM)*u.x*u.x;float w=mix(.098,.105,SM),cx=clamp(u.x,-w,w);u=vec2(u.x-cx,u.y/sqrt(1.+g*g));k=1.-smoothstep(-px,px,length(u)-.0135);r=mix(r,vec4(dk,1),k);}\n else{float w=.115*z;');
s = swap(s, 'return vec4(.16,.07,.05,.24*(', 'return vec4(.03,.015,.01,GS*(');
s = swap(s, 'vec2 u=(f*2.-R)/R.y;vec3 ro=vec3(0,.25,13.),ta=vec3(0,-.05,0);', 'vec2 u=((f+O)*2.-F)/F.y;vec3 ro=vec3(0,CAM.x,13.),ta=vec3(0,CAM.y,0);');
s = swap(s, '*step(.6,B)', '');
s = swap(s, 'length(g-eyeR()*vec2(.30,.38))-eyeR()*.27', 'length(g-eyeR()*ES*vec2(.30,.38))-eyeR()*ES*.29');
s = swap(s, 'uniform float B;', '');
// Two samples a pixel are enough: the pile is soft and the video is compressed anyway.
s = swap(s, 'for(int i=0;i<4;i++){vec2 d=vec2(i%2,i/2)*.5-.25;', 'for(int i=0;i<2;i++){vec2 d=vec2(i)*.5-.25;');
s = swap(s, 'o=a/4.;', 'o=a/2.;');
export const DRY_FRAG = s;
