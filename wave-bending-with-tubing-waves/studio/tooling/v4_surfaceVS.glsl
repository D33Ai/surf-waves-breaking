#version 300 es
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
}
