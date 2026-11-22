#version 300 es
precision highp float;
in vec3 vPosition,vNormal,vSmoothNormal;
in float vSpeed;
uniform vec3 uEye;
uniform float uRoughness,uSpeedMax,uTime,uShadowTexel;
uniform int uMode,uPalette;
uniform bool uRipples,uWhitewash,uClean,uShadows;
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
}
