'use strict';

/* WB01 cinematic display. Native binary geometry is uploaded unchanged.

   Native axes x/east, y/north, z/up map to graphics x,z,-y by rotation only. */

const $=id=>document.getElementById(id), canvas=$('scene'), Core=WaveReviewCore;

const gl=canvas.getContext('webgl2',{antialias:true,alpha:false,powerPreference:'high-performance',preserveDrawingBuffer:true});

const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));

const sub=(a,b)=>a.map((x,i)=>x-b[i]);

const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);

const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];

const norm=a=>{let d=Math.hypot(...a)||1;return a.map(x=>x/d)};

const fmt=(x,d=0)=>Number(x).toLocaleString(undefined,{maximumFractionDigits:d});

const loader=new Core.SequentialLatest();

let meta={},catalog={},frames=[],current=null,mode='surface',frameIndex=-1;

let water=null,bed=null,sky=null,points=null,terrain=null,terrainBuffer=null,terrainIndices=null,terrainCount=0,sceneryPromise=null,bedBuffer=null,bedIndices=null,bedCount=0;

let vertexBuffer=null,indexBuffer=null,pointBuffer=null,indexCount=0,pointCount=0;

let playing=false,loading=false,nextDue=0,dirty=true,serial=0,ready=false,draws=0;

let cameraAngle='face',cameraName='focus',camera={target:[0,.7,-44],azimuth:.13,elevation:.19,distance:49};

let currentLoadingPart=0;
let anchors={left:[22,1,-42],right:[-20,1,-42]},anchorSelection={},speedMax=8,lastTime=7.8;

let exportSize=null,loadMs=0,foamTexture=null,foamMeta=null,finishMeta=null,cameraTracks=null,smoothNormalBuffer=null,viewSide="right";

const lights={

  coast:{sun:[-.62,.52,.48],sunColor:[1.0,.91,.74],zenith:[.025,.105,.21],horizon:[.19,.28,.34],water:[.004,.053,.072],sand:[.43,.37,.25]},

  golden:{sun:[-.65,.28,-.70],sunColor:[1.0,.65,.32],zenith:[.17,.26,.35],horizon:[.83,.54,.34],water:[.014,.15,.20],sand:[.61,.43,.28]},

  studio:{sun:[-.25,.58,.69],sunColor:[.62,.86,1.0],zenith:[.009,.025,.055],horizon:[.15,.27,.35],water:[.012,.11,.15],sand:[.25,.28,.29]}

};

const desertLights={coast:{sun:[-.62,.52,.48],sunColor:[1.,.92,.79],zenith:[.20,.34,.43],horizon:[.73,.57,.38],water:[.004,.053,.072],sand:[.66,.45,.22]},golden:{sun:[-.65,.28,-.70],sunColor:[1.,.67,.35],zenith:[.20,.28,.34],horizon:[.86,.61,.36],water:[.014,.15,.20],sand:[.72,.46,.22]},studio:{sun:[-.25,.58,.69],sunColor:[.62,.86,1.],zenith:[.009,.025,.055],horizon:[.15,.21,.27],water:[.012,.11,.15],sand:[.30,.26,.19]}};
function activeLight(){return ($('environment').value==='desert'?desertLights:lights)[$('lighting').value];}

function message(text,error=false){$('message').textContent=text;$('message').hidden=!text;$('message').classList.toggle('error',error);$('message').classList.toggle('busy',!!text&&!error&&/loading|opening|checking|preparing/i.test(text))}

function perspective(fov,aspect,near,far){const f=1/Math.tan(fov/2),n=1/(near-far);return new Float32Array([f/aspect,0,0,0,0,f,0,0,0,0,(far+near)*n,-1,0,0,2*far*near*n,0])}

function lookAt(eye,target){let z=norm(sub(eye,target)),x=norm(cross([0,1,0],z)),y=cross(z,x);return new Float32Array([x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,eye),-dot(y,eye),-dot(z,eye),1])}

function eye(){let c=camera;return[c.target[0]+c.distance*Math.sin(c.azimuth)*Math.cos(c.elevation),c.target[1]+c.distance*Math.sin(c.elevation),c.target[2]+c.distance*Math.cos(c.azimuth)*Math.cos(c.elevation)]}

function shader(type,source){const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s}

function program(vs,fs){let p=gl.createProgram(),v=shader(gl.VERTEX_SHADER,vs),f=shader(gl.FRAGMENT_SHADER,fs);gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);gl.deleteShader(v);gl.deleteShader(f);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return p}

const common=`

uniform vec3 uSun,uSunColor,uZenith,uHorizon,uWater;uniform float uExposure;

vec3 tone(vec3 c){c=max(c*uExposure,vec3(0.));c=(c*(2.51*c+.03))/(c*(2.43*c+.59)+.14);return pow(clamp(c,0.,1.),vec3(1./2.2));}

vec3 environment(vec3 r){float up=clamp(r.y,0.,1.);vec3 c=mix(uHorizon,uZenith,pow(up,.55));float sun=max(dot(normalize(r),normalize(uSun)),0.);c+=uSunColor*(pow(sun,360.)*.65+pow(sun,12.)*.055);float cloud=sin(r.x*10.+r.z*5.)*.5+sin(r.x*23.-r.z*14.)*.23;float band=smoothstep(.14,.34,r.y)*(1.-smoothstep(.46,.72,r.y));c=mix(c,c+vec3(.035),smoothstep(.42,.73,cloud)*band*.2);return mix(uHorizon*.10,c,smoothstep(-.12,.035,r.y));}

vec3 palette(float t){t=clamp(t,0.,1.)*5.;vec3 a=vec3(.08,.21,.48),b=vec3(.025,.52,.71),c=vec3(.10,.75,.66),d=vec3(.68,.78,.20),e=vec3(.94,.44,.10),f=vec3(.8,.1,.05);if(t<1.)return mix(a,b,t);if(t<2.)return mix(b,c,t-1.);if(t<3.)return mix(c,d,t-2.);if(t<4.)return mix(d,e,t-3.);return mix(e,f,t-4.);}

vec3 bluePalette(float t){t=clamp(t,0.,1.)*4.;vec3 a=vec3(.002,.007,.04),b=vec3(.004,.035,.18),c=vec3(.008,.115,.42),d=vec3(.012,.42,.62),e=vec3(.065,.78,.78);if(t<1.)return mix(a,b,t);if(t<2.)return mix(b,c,t-1.);if(t<3.)return mix(c,d,t-2.);return mix(d,e,t-3.);}
vec3 tropicalPalette(float t){t=clamp(t,0.,1.)*4.;vec3 a=vec3(.002,.016,.075),b=vec3(.003,.055,.24),c=vec3(.005,.24,.48),d=vec3(.012,.55,.70),e=vec3(.12,.82,.77);if(t<1.)return mix(a,b,t);if(t<2.)return mix(b,c,t-1.);if(t<3.)return mix(c,d,t-2.);return mix(d,e,t-3.);}
float hash21(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float softNoise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash21(i),hash21(i+vec2(1.,0.)),f.x),mix(hash21(i+vec2(0.,1.)),hash21(i+vec2(1.,1.)),f.x),f.y);}

`;

const surfaceVS=`#version 300 es
precision highp float;
layout(location=0)in vec3 aPosition;
layout(location=1)in vec3 aNormal;
layout(location=2)in float aSpeed;
layout(location=3)in vec3 aSmoothNormal;
uniform mat4 uView,uProjection;
out vec3 vPosition,vNormal,vSmoothNormal;
out float vSpeed;
void main(){
    vPosition=vec3(aPosition.x,aPosition.z,-aPosition.y);
    vNormal=vec3(aNormal.x,aNormal.z,-aNormal.y);
    vSmoothNormal=vec3(aSmoothNormal.x,aSmoothNormal.z,-aSmoothNormal.y);
    vSpeed=aSpeed;
    gl_Position=uProjection*uView*vec4(vPosition,1.);
}`;

const surfaceFS=`#version 300 es
precision highp float;
in vec3 vPosition,vNormal,vSmoothNormal;
in float vSpeed;
uniform vec3 uEye;
uniform float uRoughness,uSpeedMax,uTime,uShadowTexel;
uniform int uMode,uPalette;
uniform bool uRipples,uWhitewash,uClean,uShadows,uUltra;
uniform sampler2D uFoam,uShadow;
uniform vec4 uFoamBounds;
uniform mat4 uLightMatrix;
out vec4 fragColor;
${common}

float sunVisibility(vec3 p,vec3 n){
    if(!uShadows||uMode!=0)return 1.;
    vec4 h=uLightMatrix*vec4(p,1.);vec3 q=h.xyz/h.w*.5+.5;
    if(any(lessThan(q,vec3(0.)))||any(greaterThan(q,vec3(1.))))return 1.;
    float bias=.00024+.00010*(1.-abs(dot(n,normalize(uSun))));
    float visible=0.;
    for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++){
        float depth=texture(uShadow,q.xy+vec2(float(x),float(y))*uShadowTexel*1.25).r;
        visible+=q.z-bias<=depth?1.:0.;
    }
    return visible/9.;
}

void main(){
    vec3 sourceN=normalize(vNormal);
    vec3 n=uClean&&uMode==0&&length(vSmoothNormal)>.1?normalize(vSmoothNormal):sourceN;
    vec3 v=normalize(uEye-vPosition);if(dot(n,v)<0.)n=-n;
    if(uRipples&&uMode==0){
        vec2 q=vPosition.xz;float a=sin(dot(q,vec2(3.7,7.1))+uTime*.31),b=sin(dot(q,vec2(-11.4,4.3))-uTime*.47);
        vec3 perturb=vec3(a+b*.35,0.,b*.6);perturb-=n*dot(perturb,n);n=normalize(n+perturb*.012/(1.+length(uEye-vPosition)*.025));
    }
    vec3 sun=normalize(uSun);float visibility=sunVisibility(vPosition,sourceN);
    float ndv=clamp(dot(n,v),.001,1.),ndl=max(dot(n,sun),0.);
    float slope=1.-abs(sourceN.y),crest=smoothstep(.2,2.2,vPosition.y);
    float rim=pow(1.-ndv,2.);
    float gradient=clamp(.10+.20*slope+.15*ndl+.46*crest+.10*rim-.16*(1.-visibility),0.,1.);
    vec3 tint=uPalette==1?tropicalPalette(gradient):bluePalette(gradient);
    float ambient=.20+.12*smoothstep(-.3,.9,sourceN.y);
    vec3 body=tint*(ambient+.80*ndl*visibility);
    body*=mix(1.,.50,clamp(-vPosition.y/3.5,0.,1.));
    vec3 reflection=mix(environment(reflect(-v,n)),uPalette==1?tropicalPalette(.48):bluePalette(.45),.42);
    float fresnel=.0204+.9796*pow(1.-ndv,5.);
    vec3 h=normalize(v+sun);float nh=max(dot(n,h),0.);
    float a=.035+uRoughness*uRoughness,a2=a*a,denom=nh*nh*(a2-1.)+1.;
    float D=a2/(3.14159*denom*denom),k=(uRoughness+1.)*(uRoughness+1.)/8.;
    float G=(ndv/(ndv*(1.-k)+k))*(ndl/(ndl*(1.-k)+k));
    float specular=D*G*fresnel/max(.02,4.*ndv);
    vec3 color=mix(body,reflection*.48,clamp(fresnel*.65+.02,0.,.63))+uSunColor*(.60*specular/(1.+specular))*visibility;

    if(uUltra&&uMode==0){
        // A separate artistic conductor finish; source shape and blue ramp stay intact.
        float polishedRoughness=.025;
        float am=.006+polishedRoughness*polishedRoughness;
        float am2=am*am,dm=nh*nh*(am2-1.)+1.;
        float Dm=am2/(3.14159*dm*dm),km=(polishedRoughness+1.)*(polishedRoughness+1.)/8.;
        float Gm=(ndv/(ndv*(1.-km)+km))*(ndl/(ndl*(1.-km)+km));
        vec3 conductor=clamp(tint*vec3(.65,.95,1.12)+vec3(.002,.004,.008),vec3(.008),vec3(.98));
        vec3 metalFresnel=conductor*(1.+.28*pow(1.-ndv,5.));
        vec3 reflectedDirection=reflect(-v,n);
        float horizonSheen=exp(-pow((reflectedDirection.y-.10)/.035,2.));
        vec3 reflectedSky=environment(reflectedDirection)+vec3(.48,.64,.92)*horizonSheen*1.35;
        vec3 reflected=reflectedSky*metalFresnel*vec3(.32,1.10,1.60)*1.35;
        float metalSpecular=Dm*Gm/max(.008,4.*ndv);
        vec3 glint=mix(conductor,vec3(.82,.97,1.),.16)*(2.4*metalSpecular/(1.+metalSpecular))*visibility;
        color=reflected*(.25+.75*visibility)+tint*(.15+.35*ndl*visibility)+glint;
    }
    if(uWhitewash&&uMode==0){
        vec2 uv=(vec2(vPosition.x,-vPosition.z)-uFoamBounds.xy)/uFoamBounds.zw;
        float foam=texture(uFoam,uv).r;
        float patches=softNoise(vPosition.xz*1.8+vec2(uTime*.12,-uTime*.22));
        float fleck=.84+.16*softNoise(vPosition.xz*7.3+vec2(uTime*.3,-uTime*.8));
        float lowWater=1.-smoothstep(.15,1.25,vPosition.y),upward=smoothstep(.10,.80,sourceN.y);
        foam=smoothstep(.10,.70,foam*fleck)*(.55+.45*patches)*(.28+.72*lowWater)*(.40+.60*upward)*smoothstep(-.35,-.08,vPosition.y);
        vec3 whitewash=vec3(.89,.96,1.)*(.34+.66*ndl*visibility)*(.94+.06*fleck);
        color=mix(color,whitewash,min(.80,foam*.80));
    }
    if(uMode==1)color=palette(vSpeed/uSpeedMax)*(.45+.55*max(dot(normalize(vNormal),sun),0.));
    if(uMode==2)color=vec3(.34,.45,.48)*(.3+.7*max(dot(normalize(vNormal),sun),0.))+vec3(.09)*pow(max(dot(normalize(vNormal),h),0.),24.);
    float distanceFog=1.-exp(-length(uEye-vPosition)*.0008);
    color=mix(color,uHorizon*.5,distanceFog);fragColor=vec4(tone(color),1.);
}`;

const bedVS=`#version 300 es

precision highp float;layout(location=0)in vec3 aPosition;uniform mat4 uView,uProjection;out vec3 vPosition;void main(){vPosition=vec3(aPosition.x,aPosition.z,-aPosition.y);gl_Position=uProjection*uView*vec4(vPosition,1.);}`;

const bedFS=`#version 300 es

precision highp float;in vec3 vPosition;uniform vec3 uSand;out vec4 fragColor;

${common}

void main(){vec3 n=normalize(cross(dFdx(vPosition),dFdy(vPosition)));if(n.y<0.)n=-n;float light=.35+.65*max(dot(n,normalize(uSun)),0.);float grain=sin(vPosition.x*4.7+sin(vPosition.z*3.))*sin(vPosition.z*5.1);vec3 c=uSand*(light+grain*.025);fragColor=vec4(tone(c),1.);}`;

const terrainVS=`#version 300 es
precision highp float;layout(location=0)in vec3 aPosition;layout(location=1)in vec3 aNormal;uniform mat4 uView,uProjection;out vec3 vPosition,vNormal;void main(){vPosition=vec3(aPosition.x,aPosition.z,-aPosition.y);vNormal=vec3(aNormal.x,aNormal.z,-aNormal.y);gl_Position=uProjection*uView*vec4(vPosition,1.);}`;
const terrainFS=`#version 300 es
precision highp float;in vec3 vPosition,vNormal;uniform vec3 uSand,uEye;out vec4 fragColor;
${common}
void main(){vec3 n=normalize(vNormal);float light=.28+.72*max(dot(n,normalize(uSun)),0.);float grain=softNoise(vPosition.xz*1.6);float wind=sin(vPosition.x*.9+vPosition.z*.53+softNoise(vPosition.xz*.04)*6.);vec3 c=uSand*(light+.018*grain+.015*wind);float fog=1.-exp(-length(uEye-vPosition)*.00062);c=mix(c,uHorizon*.66,fog);fragColor=vec4(tone(c),1.);}`;

const skyVS=`#version 300 es

precision highp float;out vec2 vUV;void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);vUV=p;gl_Position=vec4(p*2.-1.,1.,1.);}`;

const skyFS=`#version 300 es

precision highp float;in vec2 vUV;uniform vec3 uForward,uRight,uUp;uniform float uAspect;out vec4 fragColor;

${common}

void main(){vec2 p=vUV*2.-1.;vec3 ray=normalize(uForward+uRight*p.x*uAspect*.354+uUp*p.y*.354);vec3 color=environment(ray);fragColor=vec4(tone(color),1.);}`;

const pointVS=`#version 300 es

precision highp float;layout(location=0)in vec3 aPosition;layout(location=1)in float aSpeed;layout(location=2)in float aDensity;layout(location=3)in float aKind;

uniform mat4 uView,uProjection;uniform float uPointScale;uniform bool uBoundaries;out float vSpeed,vKind;void main(){vSpeed=aSpeed;vKind=aKind;if(aKind>.5&&!uBoundaries){gl_Position=vec4(2.,2.,2.,1.);gl_PointSize=1.;return;}vec4 p=uView*vec4(aPosition.x,aPosition.z,-aPosition.y,1.);gl_Position=uProjection*p;gl_PointSize=clamp(uPointScale/max(.1,-p.z),1.,32.);}`;

const pointFS=`#version 300 es

precision highp float;in float vSpeed,vKind;uniform float uSpeedMax;out vec4 fragColor;

${common}

void main(){vec2 q=gl_PointCoord*2.-1.;float l=dot(q,q);if(l>1.)discard;vec3 n=vec3(q.x,-q.y,sqrt(1.-l));vec3 c=palette(vSpeed/uSpeedMax);if(vKind>.5)c=(vKind>1.5&&vKind<3.5)?vec3(.76,.45,.13):vec3(.25,.34,.36);fragColor=vec4(tone(c*(.4+.6*max(dot(n,normalize(vec3(-.4,.7,1.))),0.))),1.);}`;

const shadowVS=`#version 300 es
precision highp float;layout(location=0)in vec3 aPosition;uniform mat4 uLightMatrix;
void main(){gl_Position=uLightMatrix*vec4(aPosition.x,aPosition.z,-aPosition.y,1.);}`;
const shadowFS=`#version 300 es
precision highp float;void main(){}`;
let shadowProgram=null,shadowTexture=null,shadowFramebuffer=null,shadowMatrix=null,shadowKey=null,shadowSize=0;
function multiplyMatrices(a,b){const o=new Float32Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++)for(let k=0;k<4;k++)o[c*4+r]+=a[k*4+r]*b[c*4+k];return o;}
function lightMatrix(){const s=norm(activeLight().sun),target=[0,0,-15],e=target.map((v,i)=>v+s[i]*200);const p=new Float32Array([1/125,0,0,0,0,1/125,0,0,0,0,-2/409,0,0,0,-411/409,1]);return multiplyMatrices(p,lookAt(e,target));}
function initializeShadows(){
    shadowSize=Math.min(8192,gl.getParameter(gl.MAX_TEXTURE_SIZE));
    shadowProgram=program(shadowVS,shadowFS);shadowTexture=gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D,shadowTexture);gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,shadowSize,shadowSize,0,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    shadowFramebuffer=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,shadowFramebuffer);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,shadowTexture,0);gl.drawBuffers([gl.NONE]);gl.readBuffer(gl.NONE);
    if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error('Water shadow buffer unavailable');
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);canvas.dataset.shadowMapSize=String(shadowSize);
}
function renderWaterShadow(){
    if(!indexCount||mode!=='surface'||!$('shadows').checked)return;
    const key=current?.part+':'+activeLight().sun.join(',');if(shadowKey===key)return;
    shadowMatrix=lightMatrix();attributesOff();gl.bindFramebuffer(gl.FRAMEBUFFER,shadowFramebuffer);gl.viewport(0,0,shadowSize,shadowSize);
    gl.enable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);gl.disable(gl.BLEND);gl.clear(gl.DEPTH_BUFFER_BIT);gl.useProgram(shadowProgram);
    gl.uniformMatrix4fv(gl.getUniformLocation(shadowProgram,'uLightMatrix'),false,shadowMatrix);
    gl.bindBuffer(gl.ARRAY_BUFFER,vertexBuffer);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,28,0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indexBuffer);gl.drawElements(gl.TRIANGLES,indexCount,gl.UNSIGNED_INT,0);
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);shadowKey=key;
}

function uniform(p,name,value){const loc=gl.getUniformLocation(p,name);if(loc===null)return;if(Array.isArray(value)){if(value.length===3)gl.uniform3fv(loc,value);if(value.length===4)gl.uniform4fv(loc,value);return;}gl.uniform1f(loc,value)}

function setup(p,view,proj){gl.useProgram(p);if(view)gl.uniformMatrix4fv(gl.getUniformLocation(p,'uView'),false,view);if(proj)gl.uniformMatrix4fv(gl.getUniformLocation(p,'uProjection'),false,proj);let l=activeLight();for(const key of ['Sun','SunColor','Zenith','Horizon','Water'])uniform(p,'u'+key,l[key[0].toLowerCase()+key.slice(1)]);uniform(p,'uExposure',Number($('exposure').value))}

function attributesOff(){for(let i=0;i<4;i++)gl.disableVertexAttribArray(i)}

function draw(){if(!ready)return;dirty=false;renderWaterShadow();let rect=canvas.getBoundingClientRect(),dpr=Math.min(devicePixelRatio||1,2),w=exportSize?.[0]||Math.round(rect.width*dpr),h=exportSize?.[1]||Math.round(rect.height*dpr);w=Math.max(1,w);h=Math.max(1,h);if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}gl.viewport(0,0,w,h);gl.clearColor(.05,.1,.15,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);gl.disable(gl.DEPTH_TEST);attributesOff();

let e=eye(),forward=norm(sub(camera.target,e)),right=norm(cross(forward,[0,1,0])),up=cross(right,forward);setup(sky);uniform(sky,'uForward',forward);uniform(sky,'uRight',right);uniform(sky,'uUp',up);uniform(sky,'uAspect',w/h);gl.drawArrays(gl.TRIANGLES,0,3);

gl.enable(gl.DEPTH_TEST);let view=lookAt(e,camera.target),proj=perspective(.68,w/h,.06,2400);

if(terrainCount&&$('environment').value==='desert'){setup(terrain,view,proj);uniform(terrain,'uSand',activeLight().sand);uniform(terrain,'uEye',e);gl.bindBuffer(gl.ARRAY_BUFFER,terrainBuffer);gl.enableVertexAttribArray(0);gl.enableVertexAttribArray(1);gl.vertexAttribPointer(0,3,gl.FLOAT,false,24,0);gl.vertexAttribPointer(1,3,gl.FLOAT,false,24,12);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,terrainIndices);gl.drawElements(gl.TRIANGLES,terrainCount,gl.UNSIGNED_INT,0);attributesOff();}

if(bedCount&&$('bed').checked){setup(bed,view,proj);uniform(bed,'uSand',activeLight().sand);gl.bindBuffer(gl.ARRAY_BUFFER,bedBuffer);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,12,0);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,bedIndices);gl.drawElements(gl.TRIANGLES,bedCount,gl.UNSIGNED_INT,0)}

if(mode==='surface'&&indexCount){setup(water,view,proj);uniform(water,'uEye',e);gl.uniform1i(gl.getUniformLocation(water,'uClean'),$('clean-reflections').checked&&!!smoothNormalBuffer);gl.uniform1i(gl.getUniformLocation(water,'uShadows'),$('shadows').checked&&!!shadowMatrix);uniform(water,'uShadowTexel',1/shadowSize);gl.uniformMatrix4fv(gl.getUniformLocation(water,'uLightMatrix'),false,shadowMatrix||lightMatrix());gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,shadowTexture);gl.uniform1i(gl.getUniformLocation(water,'uShadow'),1);gl.uniform1i(gl.getUniformLocation(water,'uUltra'),$('surface-finish').value==='ultra');uniform(water,'uRoughness',Number($('roughness').value));uniform(water,'uSpeedMax',speedMax);uniform(water,'uTime',current?.time_s||0);gl.uniform1i(gl.getUniformLocation(water,'uRipples'),$('ripples').checked);gl.uniform1i(gl.getUniformLocation(water,'uWhitewash'),$('whitewash').checked);gl.uniform1i(gl.getUniformLocation(water,'uPalette'),$('water-style').value==='hawaii'?1:0);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,foamTexture);gl.uniform1i(gl.getUniformLocation(water,'uFoam'),0);uniform(water,'uFoamBounds',[-100.8,-43.2,201.6,116.4]);gl.uniform1i(gl.getUniformLocation(water,'uMode'),$('display').value==='speed'?1:$('display').value==='neutral'?2:0);gl.bindBuffer(gl.ARRAY_BUFFER,vertexBuffer);for(let i=0;i<3;i++)gl.enableVertexAttribArray(i);gl.vertexAttribPointer(0,3,gl.FLOAT,false,28,0);gl.vertexAttribPointer(1,3,gl.FLOAT,false,28,12);gl.vertexAttribPointer(2,1,gl.FLOAT,false,28,24);if(smoothNormalBuffer){gl.bindBuffer(gl.ARRAY_BUFFER,smoothNormalBuffer);gl.enableVertexAttribArray(3);gl.vertexAttribPointer(3,3,gl.HALF_FLOAT,false,6,0)}else gl.disableVertexAttribArray(3);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indexBuffer);gl.drawElements(gl.TRIANGLES,indexCount,gl.UNSIGNED_INT,0)}

if(mode==='particles'&&pointCount){setup(points,view,proj);uniform(points,'uPointScale',(meta.dp_m||.1)*h*1.5);uniform(points,'uSpeedMax',speedMax);gl.uniform1i(gl.getUniformLocation(points,'uBoundaries'),$('boundaries').checked);gl.bindBuffer(gl.ARRAY_BUFFER,pointBuffer);for(let i=0;i<4;i++)gl.enableVertexAttribArray(i);gl.vertexAttribPointer(0,3,gl.FLOAT,false,24,0);for(let i=1;i<4;i++)gl.vertexAttribPointer(i,1,gl.FLOAT,false,24,8+i*4);gl.drawArrays(gl.POINTS,0,pointCount)}draws++;

}

async function json(path){let r=await fetch('/data/'+Core.safePath(path),{cache:'no-store'});if(!r.ok)throw Error(path+' returned '+r.status);return r.json()}

async function binary(path,bytes,signal,label,isLatest){let last=0;return Core.readBinary('/data/'+Core.safePath(path),bytes,{signal,isLatest,onProgress(offset,total,attempt){if(label&&performance.now()-last>180){last=performance.now();message(`Loading ${label} · ${fmt(offset/1e6,1)} / ${fmt(total/1e6,1)} MB${attempt>1?' · attempt '+attempt+'/3':''}`)}},onRetry(attempt){if(label)message(`Retrying ${label} transfer · attempt ${attempt}/3…`)}})}

async function validate(vertices,indices,signal,isLatest){let step=1048576;for(let o=0;o<vertices.length;o+=step){if(signal.aborted||!isLatest())throw new DOMException('Canceled','AbortError');for(let i=o;i<Math.min(o+step,vertices.length);i++)if(!Number.isFinite(vertices[i]))throw Error('Nonfinite native display record');await new Promise(r=>setTimeout(r,0))}if(indices)for(let o=0;o<indices.length;o+=step){if(signal.aborted||!isLatest())throw new DOMException('Canceled','AbortError');for(let i=o;i<Math.min(o+step,indices.length);i++)if(indices[i]>=vertices.length/7)throw Error('Invalid native triangle index');await new Promise(r=>setTimeout(r,0))}}

function upload(target,data){let b=gl.createBuffer();gl.bindBuffer(target,b);gl.bufferData(target,data,gl.STATIC_DRAW);return b}

async function loadBed(){const m=meta.reference_geometry?.meshes?.[0];if(!m)return;let [vb,ib]=await Promise.all([binary(m.vertex_file,m.vertex_count*12),binary(m.index_file,m.index_count*4)]);let vs=new Float32Array(vb),is=new Uint32Array(ib);if(!vs.every(Number.isFinite)||!is.every(x=>x<m.vertex_count))throw Error('Invalid prescribed reef mesh');bedBuffer=upload(gl.ARRAY_BUFFER,vs);bedIndices=upload(gl.ELEMENT_ARRAY_BUFFER,is);bedCount=is.length;dirty=true}

function loadScenery(){if(sceneryPromise)return sceneryPromise;sceneryPromise=(async()=>{const response=await fetch('/scenery/manifest.json');if(!response.ok)throw Error('Sand dunes unavailable');const m=await response.json();const [vb,ib]=await Promise.all([Core.readBinary('/scenery/desert.vertices.bin',m.vertex_bytes),Core.readBinary('/scenery/desert.indices.bin',m.index_bytes)]);const v=new Float32Array(vb),i=new Uint32Array(ib);if(!v.every(Number.isFinite)||!i.every(x=>x<m.vertex_count))throw Error('Invalid dune scenery');terrainBuffer=upload(gl.ARRAY_BUFFER,v);terrainIndices=upload(gl.ELEMENT_ARRAY_BUFFER,i);terrainCount=i.length;dirty=true;})();return sceneryPromise;}

function sourceAnchors(v,indices){const result={};for(const side of ['left','right']){let gauges=(meta.gauges||[]).filter(g=>g.location==='crest'&&g.side===(side==='left'?1:-1));let sums=[0,0,0],weight=0;for(let i=0;i<v.length;i+=7*8){let x=v[i],y=v[i+1],z=v[i+2];if(z<.25||v[i+5]<-.1)continue;let near=false;for(const g of gauges)if((x-g.x_m)**2+(y-g.y_m)**2<144){near=true;break}if(!near)continue;let w=Math.min(z-.25,3)**3;weight+=w;sums[0]+=x*w;sums[1]+=z*w;sums[2]-=y*w}result[side]=weight>.01?sums.map(x=>x/weight):side==='left'?[25,.6,-40]:[-23,.6,-41]}

const native={left:[result.left[0],-result.left[2],result.left[1]],right:[result.right[0],-result.right[2],result.right[1]]};anchorSelection=Core.selectLipCameraTargets(v,indices,native,{dp:meta.dp_m,datum:meta.still_water_z_m});for(const side of ['left','right']){const p=anchorSelection[side].point;result[side]=cameraTracks?.frames?.[currentLoadingPart]?.graphics_targets?.[side]?.slice()||[p[0],Math.max(.35,Math.min(1.05,p[2]-.2)),-p[1]+.35]}return result}

function cameraEyeHeight(side,angle=cameraAngle){return cameraTracks?.frames?.[current?.part]?.eye_heights?.[angle]?.[side]||(angle==='elevated'?2.2:1.15);}
function applyNativeAngle(angle){cameraAngle=angle;if(angle==='elevated'){camera.azimuth+=(viewSide==='left'?.50:-.50);camera.distance=14;camera.elevation=Math.asin(clamp((cameraEyeHeight(viewSide,angle)-camera.target[1])/14,-.5,.5));if(['left','right'].includes(cameraName))$('camera-label').textContent=(viewSide==='left'?'SURF LEFT · EAST':'SURF RIGHT · WEST')+($('camera-side').value==='upstream'?' / REVERSE OBLIQUE':' / CLOSE OBLIQUE');dirty=true;}}
function followPreset(side){const target=anchors[side].slice();target[1]=Math.max(.3,target[1]);const distance=11,reverse=$('camera-side').value==='upstream';return{target,azimuth:(side==='left'?.75:-.75)+(reverse?Math.PI:0),elevation:Math.asin(clamp((cameraEyeHeight(side,'face')-target[1])/distance,-.5,.5)),distance}}

function setCamera(name,followOnly=false){if(['left','right'].includes(name))viewSide=name;if(!followOnly)cameraAngle='face';cameraName=name;let presets={focus:followPreset(viewSide),overview:{target:[0,-.3,-13],azimuth:.02,elevation:.8,distance:210},top:{target:[0,0,-12],azimuth:0,elevation:1.565,distance:255},left:followPreset('left'),right:followPreset('right')};

if(followOnly){camera.target=presets[name].target;camera.elevation=Math.asin(clamp((cameraEyeHeight(viewSide)-camera.target[1])/camera.distance,-.5,.5))}else camera=presets[name]||presets.focus;

const labels={focus:'BARREL FOCUS',overview:'WHOLE BASIN',top:'PLAN VIEW',left:'SURF LEFT · EAST',right:'SURF RIGHT · WEST',free:'FREE ORBIT'};$('camera-label').textContent=(labels[name]||'FREE ORBIT')+(['left','right'].includes(name)?($('camera-side').value==='upstream'?' / REVERSE':cameraAngle==='elevated'?' / CLOSE OBLIQUE':' / FACE'):'');document.querySelectorAll('[data-camera]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.camera===name)));$('camera-side').disabled=!['left','right'].includes(name);$('camera-note').textContent=['left','right'].includes(name)?(anchorSelection[name]?.kind==='connected-underside'?'Native underside camera cue':'Elevated crest-band region')+' · low, close view. Wave scale unchanged.':'Drag to orbit · shift-drag to pan · wheel to zoom. Scale is preserved in metres.';dirty=true}

function setPlaying(value){playing=!!value&&!!frames.length;$('play').textContent=playing?'Ⅱ':'▶';$('play').setAttribute('aria-pressed',String(playing));$('play').setAttribute('aria-label',playing?'Pause saved states':'Play saved states');$('play-status').textContent=playing?'Streaming full geometry · requested '+$('playback-speed').selectedOptions[0].text:'Paused · no temporal interpolation';nextDue=performance.now()}

let savedCinematicRoughness=null;
function finishControls(){const polished=$('surface-finish').value==='ultra';if(polished&&savedCinematicRoughness===null){savedCinematicRoughness=$('roughness').value;$('roughness').min='.025';$('roughness').step='.005';$('roughness').value='.025';}else if(!polished&&savedCinematicRoughness!==null){$('roughness').min='.08';$('roughness').step='.01';$('roughness').value=savedCinematicRoughness;savedCinematicRoughness=null;}$('roughness-value').textContent=polished?'0.025':Number($('roughness').value).toFixed(2);}
function updateFrames(){finishControls();$('film-angle-wrap').hidden=true;$('film-orbit').hidden=true;frames=Core.availableFrames(catalog,mode);frameIndex=frames.findIndex(f=>f.part===current?.part);$('timeline').max=Math.max(0,frames.length-1);$('timeline').value=Math.max(0,frameIndex);$('surface-count').textContent=Core.availableFrames(catalog,'surface').length;for(let id of ['previous','next','play','timeline'])$(id).disabled=!frames.length;$('boundaries').disabled=mode!=='particles';$('ripples').disabled=mode!=='surface'||$('display').value!=='cinematic';$('roughness').disabled=$('ripples').disabled||$('surface-finish').value==='ultra';$('surface-finish').disabled=$('ripples').disabled;$('legend').hidden=mode==='surface'&&$('display').value!=='speed';$('speed-title').textContent=mode==='particles'?'Native particle speed · m/s':'Interpolated surface speed · m/s'}

function updateFrame(){const x=current[mode];$('frame-time').textContent=current.time_s.toFixed(3);$('frame-label').textContent=`STATE ${String(current.part).padStart(3,'0')} / 200 · ${mode==='surface'?frames.length+' SURFACES':frames.length+' NATIVE PARTICLE STATES'}`;$('geometry-label').textContent=mode==='surface'?'REPAIRED NATIVE ISOSURFACE':'FULL NATIVE PARTICLE RECORDS';$('resolution-label').textContent=mode==='surface'?'ALL VERTICES · ALL TRIANGLES':'NO SPATIAL THINNING';$('triangle-count').textContent=mode==='surface'?fmt(x.index_count/3)+' triangles':fmt(x.point_count)+' particle records';speedMax=Math.max(1,Math.ceil(x.speed_range_m_s?.[1]||x.maximum_water_speed_m_s||8));$('speed-max').textContent=String(speedMax);updateFrames();dirty=true}

function loadFrame(index){if(!frames.length)return Promise.resolve(false);index=clamp(index,0,frames.length-1);const f=frames[index],type=mode,x=f[type],id=++serial,start=performance.now();loading=true;lastTime=f.time_s;message(`Loading native ${type==='surface'?'surface':'particles'} at ${f.time_s.toFixed(3)} s…`);

return loader.request(async(signal,isLatest)=>{let vertices,indices,foam,finish;if(type==='surface'){vertices=new Float32Array(await binary('review/'+x.vertex_file,x.vertex_count*28,signal,'surface vertices',isLatest));indices=new Uint32Array(await binary('review/'+x.index_file,x.index_count*4,signal,'surface triangles',isLatest));if(finishMeta?.frames?.[f.part])finish=new Uint8Array(await Core.readBinary('/finish/normal_'+String(f.part).padStart(4,'0')+'.bin',x.vertex_count*6,{signal,isLatest}));if(foamMeta?.status==='ready')foam=new Uint8Array(await Core.readBinary('/effects/whitewash_'+String(f.part).padStart(4,'0')+'.bin',foamMeta.texture_bytes,{signal,isLatest}))}else vertices=new Float32Array(await binary('review/'+x.file,x.point_count*24,signal,'full native particles',isLatest));message('Checking native display buffers…');await validate(vertices,indices,signal,isLatest);return{vertices,indices,foam,finish}},({vertices,indices,foam,finish})=>{if(id!==serial||type!==mode)return;let vb=null,ib=null,nb=null;for(let i=0;i<4&&gl.getError()!==gl.NO_ERROR;i++){};try{vb=upload(gl.ARRAY_BUFFER,vertices);if(indices)ib=upload(gl.ELEMENT_ARRAY_BUFFER,indices);if(finish)nb=upload(gl.ARRAY_BUFFER,finish);if(gl.getError()!==gl.NO_ERROR)throw Error('Graphics memory could not accept the full frame')}catch(e){if(vb)gl.deleteBuffer(vb);if(ib)gl.deleteBuffer(ib);if(nb)gl.deleteBuffer(nb);throw e}for(let b of [vertexBuffer,indexBuffer,pointBuffer,smoothNormalBuffer])if(b)gl.deleteBuffer(b);vertexBuffer=indexBuffer=pointBuffer=null;smoothNormalBuffer=nb;shadowKey=null;indexCount=pointCount=0;if(indices){vertexBuffer=vb;indexBuffer=ib;indexCount=indices.length;currentLoadingPart=f.part;anchors=sourceAnchors(vertices,indices);if(foam){gl.bindTexture(gl.TEXTURE_2D,foamTexture);gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);gl.texImage2D(gl.TEXTURE_2D,0,gl.R8,foamMeta.width,foamMeta.height,0,gl.RED,gl.UNSIGNED_BYTE,foam)}}else{pointBuffer=vb;pointCount=x.point_count}current=f;updateFrame();if(['left','right','focus'].includes(cameraName)&&indices)setCamera(cameraName,true);message('');loadMs=performance.now()-start;nextDue=performance.now()+Core.playbackDelay(frames,frameIndex,Number($('playback-speed').value));},e=>{setPlaying(false);message('Could not open this native state. '+e.message,true)}).finally(()=>{if(id===serial)loading=false})}

async function initialize(){if(!gl)throw Error('WebGL 2 is required. Enable browser graphics acceleration and reopen this viewer.');water=program(surfaceVS,surfaceFS);bed=program(bedVS,bedFS);sky=program(skyVS,skyFS);points=program(pointVS,pointFS);terrain=program(terrainVS,terrainFS);initializeShadows();ready=true;let films;[meta,catalog,foamMeta,films,finishMeta,cameraTracks]=await Promise.all([json('case.json'),json('review/manifest.json'),fetch('/effects/manifest.json').then(r=>r.ok?r.json():null),Promise.resolve(null),Promise.resolve(null),fetch('/finish/camera_tracks.json').then(r=>r.ok?r.json():null)]);foamTexture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,foamTexture);gl.texImage2D(gl.TEXTURE_2D,0,gl.R8,1,1,0,gl.RED,gl.UNSIGNED_BYTE,new Uint8Array([0]));for(const pname of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,pname,gl.LINEAR);for(const pname of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,pname,gl.CLAMP_TO_EDGE);catalog=Core.validateCatalog(catalog);$('header-count').textContent=fmt(meta.generated_particles/1e6,2)+'M PARTICLES';updateFrames();setCamera('focus');let params=new URLSearchParams(location.search);$('environment').value=params.get('environment')==='coast'?'coast':'desert';loadScenery().catch(e=>message(e.message,true));$('water-style').value=params.get('palette')==='hawaii'?'hawaii':'metallic';$('surface-finish').value=params.get('finish')==='ultra'?'ultra':'cinematic';$('film-angle').value=params.get('angle')==='elevated'?'elevated':'face';let wanted=Number(params.get('time')||10.27);if(films?.status==='ready'&&films.revision==='barrel_v4'&&(params.get('finish')!=='ultra'||films.ultra_status==='ready')&&!params.has('explore')&&(films.environments?.[$('environment').value]||$('environment').value==='coast')){current=frames[Core.nearestFrameIndex(frames,wanted)];window.WB01Film.open(params.get('camera')||'right',wanted,films);return;}await loadBed();if(window.WB01Film?.active)return;await loadFrame(Core.nearestFrameIndex(frames,wanted));if(window.WB01Film?.active)return;if(params.get('side')==='upstream')$('camera-side').value='upstream';setCamera(['focus','left','right','overview','top'].includes(params.get('camera'))?params.get('camera'):'right');if(params.get('angle')==='elevated'&&['left','right'].includes(cameraName))applyNativeAngle('elevated')}

function freeCamera(){cameraName='free';$('camera-label').textContent='FREE ORBIT';document.querySelectorAll('[data-camera]').forEach(b=>b.setAttribute('aria-pressed','false'));$('camera-note').textContent='Drag to orbit · shift-drag to pan · wheel to zoom. Scale is preserved in metres.'}

document.querySelectorAll('[data-camera]').forEach(b=>b.addEventListener('click',()=>{const name=b.dataset.camera;if(window.WB01Film?.active){if(['left','right'].includes(name))window.WB01Film.open(name,window.WB01Film.state.time);else window.WB01Film.close().then(()=>setCamera(name));}else setCamera(name)}));

$('camera-side').addEventListener('change',()=>{if(['left','right','focus'].includes(cameraName))setCamera(cameraName)});

for(let id of ['environment','lighting','clean-reflections','shadows','roughness','exposure','ripples','whitewash','bed','boundaries'])$(id).addEventListener('input',()=>{if(id==='roughness'||id==='exposure')$(id+'-value').textContent=Number($(id).value).toFixed(2);dirty=true});

$('display').addEventListener('change',()=>{const next=$('display').value==='particles'?'particles':'surface';if(next!==mode){setPlaying(false);serial++;loader.cancel();loading=false;mode=next;updateFrames();loadFrame(Core.nearestFrameIndex(frames,lastTime))}else{updateFrames();dirty=true}});

$('play').addEventListener('click',()=>{if(window.WB01Film?.active){window.WB01Film.toggle();return;}setPlaying(!playing);if(playing&&frameIndex===frames.length-1)loadFrame(0)});

for(let[id,step]of[['previous',-1],['next',1]])$(id).addEventListener('click',()=>{if(window.WB01Film?.active){window.WB01Film.step(step);return;}setPlaying(false);loadFrame(frameIndex+step)});

$('playback-speed').addEventListener('change',()=>{if(window.WB01Film?.active)window.WB01Film.speed(Number($('playback-speed').value));else if(playing)setPlaying(true)});

let seek;$('timeline').addEventListener('input',()=>{if(window.WB01Film?.active){window.WB01Film.seek(frames[Number($('timeline').value)].time_s);return;}setPlaying(false);clearTimeout(seek);seek=setTimeout(()=>loadFrame(Number($('timeline').value)),160)});$('timeline').addEventListener('change',()=>{if(window.WB01Film?.active){window.WB01Film.seek(frames[Number($('timeline').value)].time_s);return;}clearTimeout(seek);loadFrame(Number($('timeline').value))});

$('about-open').addEventListener('click',()=>{$('about').showModal();setPlaying(false)});$('about-close').addEventListener('click',()=>$('about').close());$('about').addEventListener('click',e=>{if(e.target===$('about')){let r=$('about').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)$('about').close()}});

function cinema(on){$('studio').classList.toggle('cinema',on);$('cinema-exit').hidden=!on;dirty=true}$('cinema').addEventListener('click',()=>cinema(true));$('cinema-exit').addEventListener('click',()=>cinema(false));

$('snapshot').addEventListener('click',async()=>{if(!current||!ready)return;setPlaying(false);$('snapshot').disabled=true;message('Preparing full-resolution 4K still…');await new Promise(r=>setTimeout(r,30));try{exportSize=[3840,2160];draw();const c=document.createElement('canvas');c.width=3840;c.height=2160;const ctx=c.getContext('2d');ctx.drawImage(canvas,0,0);ctx.fillStyle='rgba(3,17,27,.78)';ctx.fillRect(0,2058,3840,102);ctx.fillStyle='#d5eeeb';ctx.font='24px Segoe UI';ctx.fillText(`WB01  /  NATIVE SPH  /  ${current.time_s.toFixed(3)} s  /  ${$('camera-label').textContent}`,55,2103);ctx.fillStyle='#a9c7cf';ctx.font='19px Segoe UI';ctx.fillText(`Unchanged source geometry · metres · ${mode==='surface'?'0.12 m reconstructed surface':'full native particles'} · lighting is cosmetic`,55,2139);ctx.textAlign='right';ctx.fillText(`${$('lighting').selectedOptions[0].text}  /  ${$('display').selectedOptions[0].text}`,3785,2118);let blob=await new Promise(r=>c.toBlob(r,'image/png'));if(!blob)throw Error('PNG export failed');let a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=`WB01_${current.time_s.toFixed(3)}s_${cameraName}_4K.png`;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),4000);message('4K still saved to your browser download folder.');setTimeout(()=>{if(!loading)message('')},4000)}catch(e){message('Snapshot failed: '+e.message,true)}finally{exportSize=null;$('snapshot').disabled=false;dirty=true}});

let drag=null;$('water-style').addEventListener('change',()=>{dirty=true});$('surface-finish').addEventListener('change',()=>{if(!window.WB01Film?.active)updateFrames();dirty=true;});canvas.addEventListener('pointerdown',e=>{canvas.setPointerCapture(e.pointerId);drag={id:e.pointerId,x:e.clientX,y:e.clientY,pan:e.shiftKey||e.button===2};canvas.focus()});canvas.addEventListener('pointermove',e=>{if(!drag||drag.id!==e.pointerId)return;let dx=e.clientX-drag.x,dy=e.clientY-drag.y;drag.x=e.clientX;drag.y=e.clientY;if(drag.pan){let s=camera.distance*.0012;camera.target[0]-=dx*Math.cos(camera.azimuth)*s;camera.target[2]+=dx*Math.sin(camera.azimuth)*s;camera.target[1]+=dy*s}else{camera.azimuth-=dx*.004;camera.elevation=clamp(camera.elevation+dy*.004,-.15,1.565)}freeCamera();dirty=true});for(let event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,()=>drag=null);canvas.addEventListener('wheel',e=>{e.preventDefault();camera.distance=clamp(camera.distance*Math.exp(e.deltaY*.001),1,1200);dirty=true},{passive:false});canvas.addEventListener('contextmenu',e=>e.preventDefault());

canvas.addEventListener('keydown',e=>{if([' ','ArrowLeft','ArrowRight','r','R'].includes(e.key))e.preventDefault();if(e.key===' '){setPlaying(!playing);if(playing&&frameIndex===frames.length-1)loadFrame(0)}if(['ArrowLeft','ArrowRight'].includes(e.key)){setPlaying(false);loadFrame(frameIndex+(e.key==='ArrowRight'?1:-1))}if(e.key.toLowerCase()==='r')setCamera('focus')});

new ResizeObserver(()=>dirty=true).observe(canvas);document.addEventListener('visibilitychange',()=>{if(document.hidden)setPlaying(false)});canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();setPlaying(false);loader.cancel();ready=false;message('Graphics memory was interrupted. Reload this viewer to reopen the native data.',true)});

function tick(now){if(dirty&&!document.hidden)draw();if(playing&&!window.WB01Film?.active&&!loading&&now>=nextDue){if(frameIndex>=frames.length-1)setPlaying(false);else loadFrame(frameIndex+1)}requestAnimationFrame(tick)}requestAnimationFrame(tick);initialize().catch(e=>{message('Studio could not open. '+e.message,true);for(let id of ['play','next','previous','snapshot'])$(id).disabled=true});

// Read-only diagnostics for local browser verification.

window.WB01Studio={get state(){return{ready,mode,part:current?.part,time:current?.time_s,frameIndex,frames:frames.length,triangles:indexCount/3,particles:pointCount,playing,loading,camera:cameraName,anchors,anchorSelection,loadMs,draws,canvas:[canvas.width,canvas.height],webglError:gl?.getError(),source:'production_dp100_reef2aim',geometryTransform:'rotation x,z,-y only',cleanReflections:!!smoothNormalBuffer,shadowMapSize:shadowSize}},seekPart(part){setPlaying(false);return loadFrame(frames.findIndex(f=>f.part===part))}};

