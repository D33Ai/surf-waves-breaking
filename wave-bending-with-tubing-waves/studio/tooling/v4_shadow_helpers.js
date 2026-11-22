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
