/* SlabLab Model 2 BENDER. The HLLC flux and MC limiter are adapted from RO-7.2c.
   Two-dimensional masked NLSW, hydrostatic reconstruction, SSP-RK2.
   No directional Boussinesq correction is retained on the curved basin. */
(function(root){'use strict';
const G=9.81,clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),mix=(a,b,t)=>a+(b-a)*t;
const smooth=(a,b,x)=>{let t=clamp((x-a)/(b-a),0,1);return t*t*(3-2*t)};
  function minmod(a, b) {
    if (a * b <= 0) return 0;
    const c = 0.5 * (a + b);
    const m = Math.min(Math.abs(2 * a), Math.abs(2 * b), Math.abs(c));
    return a > 0 ? m : -m;
  }
const F=new Float64Array(3);
function hllc(hL, uL, vL, hR, uR, vR) {
      const wetL = hL > 1e-9, wetR = hR > 1e-9;
      if (!wetL && !wetR) { F[0] = F[1] = F[2] = 0; return; }
      const cL = Math.sqrt(G * hL), cR = Math.sqrt(G * hR);
      let sL, sR;
      if (!wetL) { sL = uR - 2 * cR; sR = uR + cR; }
      else if (!wetR) { sL = uL - cL; sR = uL + 2 * cL; }
      else { sL = Math.min(uL - cL, uR - cR); sR = Math.max(uL + cL, uR + cR); }
      const FLh = hL * uL, FLm = hL * uL * uL + 0.5 * G * hL * hL;
      const FRh = hR * uR, FRm = hR * uR * uR + 0.5 * G * hR * hR;
      if (sL >= 0) { F[0] = FLh; F[1] = FLm; F[2] = FLh * vL; return; }
      if (sR <= 0) { F[0] = FRh; F[1] = FRm; F[2] = FRh * vR; return; }
      const inv = 1 / (sR - sL);
      const Fh = (sR * FLh - sL * FRh + sL * sR * (hR - hL)) * inv;
      const Fm = (sR * FLm - sL * FRm + sL * sR * (hR * uR - hL * uL)) * inv;
      const den = hR * (uR - sR) - hL * (uL - sL);
      const sStar = Math.abs(den) > 1e-12 ? (sL * hR * (uR - sR) - sR * hL * (uL - sL)) / den : 0.5 * (uL + uR);
      F[0] = Fh; F[1] = Fm; F[2] = Fh * (sStar >= 0 ? vL : vR);
    }

const DEFAULT={reefDepth:1.65,offset:8.0,faceSlope:.145,deep:4.6,returnDepth:3.2,peelSpeed:6.5,height:1.8,push:3.1,refill:8.0,gain:1.15,damping:.28,hand:'both'};
function inside(x,y,p){let c=false;for(let i=0,j=p.length-1;i<p.length;j=i++){const a=p[i],b=p[j];if((a[1]>y)!=(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])c=!c;}return c;}
function near(x,y,p){let best=1e30,out=null;for(let i=0;i<p.length-1;i++){const a=p[i],b=p[i+1],dx=b[0]-a[0],dy=b[1]-a[1],t=clamp(((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy||1),0,1),px=a[0]+t*dx,py=a[1]+t*dy,ds=(x-px)**2+(y-py)**2;if(ds<best){best=ds;out={d:Math.sqrt(ds),x:px,y:py,i,t,tx:dx/Math.hypot(dx,dy),ty:dy/Math.hypot(dx,dy)};}}return out;}
function shoreData(geo){if(geo.role&&root.SlabPoolAdapters?.[geo.role])return root.SlabPoolAdapters[geo.role].shoreData(geo);const p=geo.outline.filter((_,i)=>i%4===0);p.push(p[0]);const pen=geo.outline.slice(540,1125).filter((_,i)=>i%4===0),arc=[0];for(let i=1;i<pen.length;i++)arc.push(arc.at(-1)+Math.hypot(pen[i][0]-pen[i-1][0],pen[i][1]-pen[i-1][1]));const nose=arc[Math.round((820-540)/4)],generatorArc=geo.caissons.map(c=>[c.x,c.y]);return {p,pen,arc,nose,generatorArc};}
function shoreProgress(p,sh){const s=mix(sh.arc[p.i],sh.arc[p.i+1],p.t);return clamp(s<sh.nose?(sh.nose-s)/sh.nose:(s-sh.nose)/(sh.arc.at(-1)-sh.nose),0,1);}
// Blend the section parameter across competing nearest shoreline segments. Keeping
// the true nearest distance preserves shoreline clearance while removing medial-axis
// jumps in the reef offset/depth at concave bends. Length weights avoid tessellation bias.
function blendedShoreProgress(x,y,sh,nearest=null){
 const dmin=(nearest||near(x,y,sh.pen)).d;let value=0,weight=0;
 for(let i=0;i<sh.pen.length-1;i++){const a=sh.pen[i],b=sh.pen[i+1],dx=b[0]-a[0],dy=b[1]-a[1],l2=dx*dx+dy*dy;if(l2<1e-15)continue;const t=clamp(((x-a[0])*dx+(y-a[1])*dy)/l2,0,1),dist=Math.hypot(x-a[0]-t*dx,y-a[1]-t*dy),delta=Math.max(0,dist-dmin);if(delta>=1.5)continue;const w=Math.sqrt(l2)*Math.exp(-((delta/.65)**2))*(1-smooth(1,1.5,delta));value+=w*shoreProgress({i,t},sh);weight+=w;}
 return weight?value/weight:shoreProgress(nearest||near(x,y,sh.pen),sh);
}
function pointSection(progress,c,west=0){
 const q=smooth(.08,.88,progress),offset=c.offset*(1-(c.pointTaper??.18)*q)+(c.westBendOffset||0)*west*Math.exp(-(((progress-.42)/.23)**2))+(c.reefPeak?(c.peakExtension??8)*(1-smooth(.08,.65,progress)):0);
 const depth=mix(c.reefDepth,c.tailDepth??1.05,q)+(c.midDepthLift||0)*Math.exp(-(((progress-.28)/.17)**2));
 // Smooth alternating ledge/shoulder character, never a discontinuous depth step.
 const hollow=Math.exp(-(((progress-.12)/.17)**2))+.75*Math.exp(-(((progress-.63)/.13)**2));
 const slope=c.faceSlope*(1-(c.characterMix??.6)*.55*(1-clamp(hollow,0,1)));
 return {offset,depth,slope,hollow:clamp(hollow,0,1)};
}
function bathyAt(x,y,cfg,sh){if(sh.poolRole)return root.SlabPoolAdapters[sh.poolRole].depth(x,y,cfg);const edge=near(x,y,sh.p),pen=near(x,y,sh.pen);const progress=cfg.pointProfile&&cfg.reefPeak?blendedShoreProgress(x,y,sh,pen):shoreProgress(pen,sh);return bathyFrom(edge.d,pen.d,pen.y,x,y,cfg,progress,near(x,y,sh.generatorArc).d);}
function bathyFrom(d,dp,py,x,y,c,progress=0,generatorDistance=Infinity){
 if(c.pointProfile&&c.reefPeak){
  const sec=pointSection(progress,c,1-smooth(-4,4,x)),O=sec.offset,D=sec.depth,cap=.8;
  const localDrop=Math.max(2,Math.min(c.leeDrop??4,O*.24));
  const ledge=Math.max(1,Math.min(c.reefLedge??10,O-localDrop-9));
  const inward=O-dp,face=Math.min(c.deep,D+Math.max(0,dp-O)*sec.slope);
  const sharp=mix(face,D,smooth(-cap,cap,inward));
  const back=smooth(ledge,ledge+localDrop,inward)*(c.pocketBlend??1);
  const pocket=Math.max(D,c.pocketDepth??2.5);
  let reef=mix(sharp,pocket,back);
  // Beach buffer and continuous shoreward trough. No prescribed velocity or extra sponge.
  reef=mix(.10,reef,smooth(.15,6,dp));
  const lateralOutlet=smooth(.82,.98,progress)*(c.sideOutlet??1)*smooth(1.5,5,dp)*(1-smooth(O+5,O+13,dp));
  reef=Math.max(reef,(c.returnDepth??3)*lateralOutlet);
  let h=Math.min(c.deep,.10+d*.45);
  const influence=1-smooth(O+Math.max(10,(c.deep-D)/sec.slope),O+Math.max(16,(c.deep-D)/sec.slope)+5,dp);
  h=mix(h,Math.min(c.deep,reef),influence);
  if(dp>d+8){const channel=smooth(1.3,4.5,d)*(1-smooth(8,13,d));h=Math.max(h,c.returnDepth*channel);}
  // Follow the actual 37-caisson arc, including its low-y end bays. This is bed
  // geometry only: a 3 m deep apron with a smooth 3..9 m transition into the reef.
  // The finite basin may truncate the imported approach ramp at this apron.
  h=mix(h,c.deep,1-smooth(3,9,generatorDistance));
  return Math.max(.10,Math.min(c.deep,h));
 }
 if(c.pointProfile){
  const sec=pointSection(progress,c,1-smooth(-4,4,x)),D=sec.depth+(c.westReefTrim||0)*(1-smooth(-4,4,x))*Math.exp(-(((progress-.42)/.23)**2)),O=sec.offset,blend=Math.max(.25,c.shoulderBlend||1.8);
  const u=clamp(dp/O,0,1),inshore=.10+(D-.10)*Math.pow(u,c.reefPower||1.3),offshore=D+(dp-O)*sec.slope;
  let reef=mix(inshore,offshore,smooth(O-blend,O+blend,dp));
  let h=Math.min(c.deep,.10+d*.45);h=mix(h,Math.min(h,Math.max(.10,reef)),1-smooth(30,43,dp));
  if(dp>d+8){const channel=smooth(1.3,4.5,d)*(1-smooth(8,13,d));h=Math.max(h,c.returnDepth*channel);}
  // Smooth fan-side generation trench, clear of the surfing contour.
  if(y>40)h=Math.max(h,c.deep*smooth(37,53,y));
  return Math.max(.10,Math.min(c.deep,h));
 }
 let h=Math.min(c.deep,.10+d*.42);
 const bend=Math.exp(-(((py-4)/12)**2))*(1-smooth(15,32,py));
 const rd=Math.max(.45,c.reefDepth+(c.noseDepthLift||0)*smooth(4,22,py)-(c.transitionRelief||0)*bend);
 const slope=c.faceSlope*(1-(c.characterMix||0)*.48*bend);
 const ramp=Math.pow(smooth(0,c.offset,dp),c.reefPower||1);
 const sw=c.shoulderBlend||0;const reef=Math.max(.10,sw>0?mix(rd*(.12+.88*ramp),rd+(dp-c.offset)*slope,smooth(c.offset-sw,c.offset+sw,dp)):dp<c.offset?rd*(.12+.88*ramp):rd+(dp-c.offset)*slope);
 // A wrap-around shoulder follows the actual peninsula, rather than a rectangular ledge.
 const influence=1-smooth(27,40,dp);h=mix(h,Math.min(h,reef),influence);
 // Outer side return swales are bathymetry, never a prescribed circulation velocity.
 if(dp>d+8){const channel=smooth(1.2,4.5,d)*(1-smooth(8,13,d));h=Math.max(h,c.returnDepth*channel);}
 // Generation trench remains deep across the curved array.
 if(y>36){h=Math.max(h,c.deep*smooth(32,48,y));}
 return Math.max(.10,h);
}
function makeGrid(geo,dx=1.5){
 const [ax,bx,ay,by]=geo.bounds,xmin=Math.floor(ax/dx)*dx-2*dx,ymin=Math.floor(ay/dx)*dx-2*dx,nx=Math.ceil((bx-xmin)/dx)+2,ny=Math.ceil((by-ymin)/dx)+2,N=nx*ny,sh=shoreData(geo),wet=new Uint8Array(N),edge=new Float32Array(N),pen=new Float32Array(N),penY=new Float32Array(N),penProgress=new Float32Array(N),smoothProgress=new Float32Array(N),generatorDistance=new Float32Array(N),penNX=new Float32Array(N),penNY=new Float32Array(N),X=new Float32Array(N),Y=new Float32Array(N),ids=[];
 for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){let k=j*nx+i,x=xmin+(i+.5)*dx,y=ymin+(j+.5)*dx;X[k]=x;Y[k]=y;if(inside(x,y,sh.p)){wet[k]=1;ids.push(k);const a=near(x,y,sh.p),b=near(x,y,sh.pen);edge[k]=a.d;pen[k]=b.d;penY[k]=b.y;penNX[k]=(x-b.x)/Math.max(1e-9,b.d);penNY[k]=(y-b.y)/Math.max(1e-9,b.d);penProgress[k]=shoreProgress(b,sh);smoothProgress[k]=blendedShoreProgress(x,y,sh,b);generatorDistance[k]=near(x,y,sh.generatorArc).d;}}
 const faces=[],bcCounts=new Int32Array(geo.caissons.length);
 for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const k=j*nx+i;for(let axis=0;axis<2;axis++){if(axis===0&&i===nx-1||axis===1&&j===ny-1)continue;const q=k+(axis===0?1:nx);if(!wet[k]&&!wet[q])continue;let bay=-1;
  if(wet[k]!==wet[q]){const sign=wet[k]?1:-1,x=(X[k]+X[q])*.5,y=(Y[k]+Y[q])*.5;let best=1e9;for(let a=0;a<geo.caissons.length;a++){const c=geo.caissons[a],dist=Math.hypot(x-c.x,y-c.y),inward=axis===0?c.nx:c.ny;if(dist<best&&dist<c.pitch*.65+dx*.8&&inward*sign<-.15){best=dist;bay=a;}}if(bay>=0)bcCounts[bay]++;}
  faces.push([wet[k]?k:-1,wet[q]?q:-1,axis,bay]);
 }}
 const neighbors=ids.map(k=>[k%nx>0&&wet[k-1]?k-1:k,k%nx<nx-1&&wet[k+1]?k+1:k,k>=nx&&wet[k-nx]?k-nx:k,k+nx<N&&wet[k+nx]?k+nx:k]);
 return {geo,sh,dx,nx,ny,N,xmin,ymin,X,Y,wet,ids,edge,pen,penY,penProgress,smoothProgress,generatorDistance,penNX,penNY,faces,neighbors,bcCounts};
}
function depthField(grid,cfg){const a=new Float64Array(grid.N);if(grid.geo.role){for(const k of grid.ids)a[k]=root.SlabPoolAdapters[grid.geo.role].depth(grid.X[k],grid.Y[k],cfg);return a;}for(const k of grid.ids)a[k]=bathyFrom(grid.edge[k],grid.pen[k],grid.penY[k],grid.X[k],grid.Y[k],cfg,cfg.pointProfile&&cfg.reefPeak?grid.smoothProgress[k]:grid.penProgress[k],grid.generatorDistance[k]);return a;}
function paths(geo,cfg){if(geo.role)return root.SlabPoolAdapters[geo.role].paths(geo,cfg);
 // Shoreline vertices come from the uploaded GLB. Offset into the wet basin.
 const raw=geo.outline,sh=shoreData(geo);const nose=819;const ends=[552,1110],out=[];
 for(let side=0;side<2;side++){const step=side===0?-1:1,pts=[];for(let i=nose;side===0?i>=ends[side]:i<=ends[side];i+=step*4){const a=raw[i-2],b=raw[i+2],tx=b[0]-a[0],ty=b[1]-a[1],len=Math.hypot(tx,ty),p=raw[i];const pr=shoreProgress(near(p[0],p[1],sh.pen),sh),o=cfg.pointProfile?pointSection(pr,cfg,side===0?1:0).offset:cfg.offset;pts.push([p[0]-ty/len*o,p[1]+tx/len*o]);}let dist=[0];for(let i=1;i<pts.length;i++)dist.push(dist[i-1]+Math.hypot(pts[i][0]-pts[i-1][0],pts[i][1]-pts[i-1][1]));const total=dist.at(-1),gates=[];for(let a=0;a<=18;a++){let s=total*a/18,j=dist.findIndex(x=>x>=s);if(j<1)j=1;const t=(s-dist[j-1])/(dist[j]-dist[j-1]||1);gates.push({x:mix(pts[j-1][0],pts[j][0],t),y:mix(pts[j-1][1],pts[j][1],t),s,side});}out.push({name:side===0?'West wrap':'East wrap',points:pts,gates,length:total});}
 return out;
}
function waveNumber(T,h){const w=2*Math.PI/T;let k=w/Math.sqrt(G*h);for(let i=0;i<12;i++){const th=Math.tanh(k*h),d=(G*k*th-w*w)/(G*th+G*k*h*(1-th*th));k=Math.max(1e-5,k-d);}return k;}
function travel(c,p,cfg,sh){const dist=Math.hypot(p.x-c.x,p.y-c.y),N=32;let tau=0,dry=0;for(let j=0;j<N;j++){let t=(j+.5)/N,x=mix(c.x+c.nx*.7,p.x,t),y=mix(c.y+c.ny*.7,p.y,t);if(!inside(x,y,sh.p))dry++;const h=bathyAt(x,y,cfg,sh),k=waveNumber(cfg.push*2,h),cc=2*Math.PI/(cfg.push*2*k);tau+=dist/N/cc;}return {tau,dry};}
// Design envelope along each point. The envelope scores fields; it does not overwrite water heights.
function targetAt(progress,cfg){const t=smooth(.15,.65,clamp(progress,0,1)),mid=mix(cfg.targetFt??5,cfg.endTargetFt??3,t);return {progress,taper:t,mid_ft:mid,min_ft:mid-mix(2,1,t),max_ft:mid+1,min_m:(mid-mix(2,1,t))*.3048,max_m:(mid+1)*.3048,mid_m:mid*.3048};}
function profileStats(stations,cfg){let nose=stations.reduce((a,b)=>Math.abs(a.index-820)<Math.abs(b.index-820)?a:b),total=stations.at(-1).s;const rows=stations.map(c=>{const progress=c.index<=820?(nose.s-c.s)/Math.max(.01,nose.s):(c.s-nose.s)/Math.max(.01,total-nose.s),target=targetAt(progress,cfg),H=c.openPeakH||0,observed=H>0,status=!observed?'not_reached':H<target.min_m?'below':H>target.max_m?'above':'in_band';return {index:c.index,s:c.s,side:c.index<=820?'west':'east',H_m:H,firstBreak:c.firstBreak??null,zone:progress<=.15?'takeoff':progress>=.65?'downline':'transition',status,...target};}).filter(r=>!cfg.hand||cfg.hand==='both'||r.side===cfg.hand);const counts={in_band:0,below:0,above:0,not_reached:0};for(const r of rows)counts[r.status]++;const missing=rows.filter(c=>c.firstBreak===null).length,error=rows.reduce((sum,r)=>sum+Math.max(0,r.min_m-r.H_m)**2+Math.max(0,r.H_m-r.max_m)**2,0);return {total:rows.length,counts,missing,error,score:missing*4+counts.below+counts.above*1.5+error*2,rows};}
function completionStats(stations,cfg){
 const p=profileStats(stations,cfg),branches={};let orderPenalty=0,gapPenalty=0;
 for(const side of ['west','east']){
  const rows=p.rows.filter(r=>r.side===side).sort((a,b)=>a.progress-b.progress);
  let reversals=0,reverseSeconds=0,maxGap=0,gap=0,last=null,run=0,longest=0;
  for(let i=0;i<rows.length;i++){
   const r=rows[i],ds=i?Math.abs(r.s-rows[i-1].s):0;
   if(r.firstBreak===null){gap+=ds;run=0;}else{maxGap=Math.max(maxGap,gap);gap=0;run+=ds;longest=Math.max(longest,run);if(last!==null){const dt=r.firstBreak-last;if(dt<-.12){reversals++;reverseSeconds-=dt;}if(dt>1.4)gapPenalty+=(dt-1.4)*2;}last=r.firstBreak;}
  }
  maxGap=Math.max(maxGap,gap);
  const nose=rows.slice(0,5).filter(r=>r.firstBreak!==null),wing=rows.slice(5).filter(r=>r.firstBreak!==null),noseTime=nose.length?nose.reduce((s,r)=>s+r.firstBreak,0)/nose.length:30;
  const premature=wing.reduce((s,r)=>s+Math.max(0,noseTime-r.firstBreak-.3),0);
  orderPenalty+=reverseSeconds*5+premature*1.5;gapPenalty+=maxGap*2;
  branches[side]={reversals,reverseSeconds,maxGap_m:maxGap,longestConnected_m:longest,noseTime,prematureStationSeconds:premature,counts:rows.reduce((s,r)=>(s[r.status]=(s[r.status]||0)+1,s),{})};
 }
 return {score:p.score+orderPenalty+gapPenalty,profile:p,branches,orderPenalty,gapPenalty};
}
function design(geo,cfg){if(geo.role)return root.SlabPoolAdapters[geo.role].design(geo,cfg);const ps=paths(geo,cfg),sh=shoreData(geo),a=[],focus=cfg.focusBay??18;for(let i=0;i<37;i++){const side=i<focus?0:1,j=Math.abs(i-focus)*18/(side===0?focus:36-focus),gi=Math.min(17,Math.floor(j)),gf=j-gi,ga=ps[side].gates[gi],gb=ps[side].gates[gi+1],gate={x:mix(ga.x,gb.x,gf),y:mix(ga.y,gb.y,gf),s:mix(ga.s,gb.s,gf),side},c=geo.caissons[i],tr=travel(c,gate,cfg,sh);let raw=gate.s/cfg.peelSpeed-tr.tau;let amp=cfg.gain*(.90+.15*Math.sin(j/18*Math.PI))*(1+((cfg.noseBoost||1)-1)*Math.exp(-((j/5)**2)))*(1+((cfg.wingBoost||1)-1)*(j/18)**3);amp*=1+((cfg.centerBoost||1)-1)*Math.exp(-((j/1.8)**2));if(cfg.hand==='west'&&i>focus||cfg.hand==='east'&&i<focus)amp=0;a.push({...c,delay:raw,amp,target:gate,travel:tr.tau,dry:tr.dry});}
 if(cfg.fireStep!==undefined){const minRaw=Math.min(...a.map(c=>c.delay));for(let i=0;i<37;i++)a[i].delay=cfg.pointProfile?mix(a[i].delay-minRaw,Math.abs(i-focus)*(i<focus?(cfg.westFireStep??cfg.fireStep):cfg.fireStep),cfg.timingMix??1):Math.abs(i-focus)*cfg.fireStep;}
 for(let i=0;i<37;i++){const j=Math.abs(i-focus)*18/(i<focus?focus:36-focus);a[i].delay+=(i<focus?(cfg.westLaunchLag||0)*smooth(1,4,j):0)+(cfg.phaseBow||0)*Math.exp(-(((j-6)/3.0)**2))+(cfg.phaseBend||0)*Math.exp(-(((j-12)/3.0)**2));}
 const mn=Math.min(...a.map(x=>x.delay));for(const c of a)c.delay=(c.delay-mn)*(cfg.timingStretch||1);
 // Smooth only small curvature-induced timing kinks, keeping the two wings independent.
 for(let pass=0;pass<2;pass++){const before=a.map(c=>c.delay);for(let i=1;i<36;i++)if(i!==focus)a[i].delay=.75*before[i]+.125*(before[i-1]+before[i+1]);}
 for(let i=0;i<focus;i++){const w=Math.exp(-(((i-7)/3.2)**2));a[i].delay=Math.max(0,a[i].delay+(cfg.westShift||0)*w);a[i].amp*=1+((cfg.westBoost||1)-1)*w;}
 for(let i=0;i<a.length;i++){const c=a[i],progress=c.target.s/ps[i<focus?0:1].length,t=smooth(.15,.65,progress),scale=mix((cfg.targetFt??5)/5,(cfg.endTargetFt??3)/3,t);c.amp=clamp(c.amp*scale,0,4.5);}
 let maxDelta=0;for(let i=1;i<37;i++)maxDelta=Math.max(maxDelta,Math.abs(a[i].delay-a[i-1].delay));
 return {caissons:a,paths:ps,maxDelta,span:Math.max(...a.map(x=>x.delay)),method:cfg.pointProfile&&cfg.timingMix===1?'progressive outward bay-delay seed; live-carrier screening required':'straight-ray travel-time seed blended with progressive bay delays; no ray diffraction'};
}
function screen(geo,base){const trials=[];for(const reefDepth of [1.4,1.65,1.9])for(const offset of [6.5,8,9.5])for(const faceSlope of [.11,.145,.18])for(const peelSpeed of [5.5,6.5,7.5]){
 const cfg={...base,reefDepth,offset,faceSlope,peelSpeed},d=design(geo,cfg);const breakingMismatch=(base.height/reefDepth-.9)**2,delayPenalty=Math.max(0,d.maxDelta-.8)**2,spanPenalty=Math.max(0,d.span-12)**2*.1,dry=d.caissons.reduce((s,c)=>s+c.dry,0);const slopePenalty=((faceSlope-.145)/.09)**2*.08,score=breakingMismatch*4+delayPenalty*.3+spanPenalty+dry*.3+slopePenalty+Math.abs(peelSpeed-base.peelSpeed)*.015;trials.push({cfg,score,span:d.span,maxDelta:d.maxDelta,drySamples:dry});}
 trials.sort((a,b)=>a.score-b.score);return trials;
}
function createSolver(grid,cfg,recipe){
 const {N,nx,ny,dx,ids,faces,neighbors,X,Y}=grid,dep=depthField(grid,cfg),h=dep.slice(),hu=new Float64Array(N),hv=new Float64Array(N),eta=new Float32Array(N),u=new Float64Array(N),v=new Float64Array(N),h1=new Float64Array(N),q1=new Float64Array(N),r1=new Float64Array(N),Rh=new Float64Array(N),Rq=new Float64Array(N),Rr=new Float64Array(N),sx=[0,1,2,3].map(()=>new Float64Array(N)),sy=[0,1,2,3].map(()=>new Float64Array(N)),foam=new Float32Array(N),foam2=new Float32Array(N),brk=new Float32Array(N),maxEta=new Float32Array(N),minEta=new Float32Array(N),prevEta=new Float32Array(N),bayU=new Float64Array(recipe.caissons.length),times=recipe.paths.map(p=>p.gates.map(()=>null));
 const sourceFlux=grid.geo.role==='pssc'?new Float64Array(recipe.caissons.length):null,sourceHistory=sourceFlux?[{start_s:0,end_s:0,flux_m3_s:Array(recipe.caissons.length).fill(0)}]:null;
 const disp=root.BenderDispersion.create(grid),pu=new Float64Array(N),pv=new Float64Array(N),pu1=new Float64Array(N),pv1=new Float64Array(N),nextPu=new Float64Array(N),nextPv=new Float64Array(N);
 let t=0,steps=0,injected=0,sponged=0,clipped=0,abortAt=Infinity,fireOffset=0,maxGlobal=0,peakEnergy=0,peninsulaDissipatedJ=0;
 // Graded porous-apron resistance acts on momentum only. It leaves depth and mass
 // unchanged, ramps smoothly from the recovery corridor, and dissipates normal
 // momentum more strongly than along-shore return flow. Coefficients are modeled.
 const shoreWeight=new Float64Array(N);for(const k of ids){const width=cfg.shoreDampingWidth??10;shoreWeight[k]=(cfg.peninsulaDrag??!!(cfg.pointProfile&&cfg.reefPeak))?(1-smooth(.2,width,grid.pen[k]))**2*(1-smooth(0,2,grid.pen[k]-grid.edge[k])):0;}
 const mass0=ids.reduce((s,k)=>s+h[k]*dx*dx,0),bayArea=new Float64Array(recipe.caissons.length);for(const f of faces)if(f[3]>=0){const c=recipe.caissons[f[3]],proj=Math.abs(f[2]===0?c.nx:c.ny);bayArea[f[3]]+=dx*proj;}
 function pulse(tau){const pre=cfg.prePull||0,f=pre>0?(cfg.preFraction||0):0;if(tau<=0)return 0;if(tau<pre)return -f*cfg.push/pre*Math.sin(Math.PI*tau/pre)**2;tau-=pre;if(tau<cfg.push)return Math.sin(Math.PI*tau/cfg.push)**2;if(tau<cfg.push+cfg.refill)return -(1-f)*cfg.push/cfg.refill*Math.sin(Math.PI*(tau-cfg.push)/cfg.refill)**2;return 0;}
 function sample(arr,x,y){let fx=(x-grid.xmin)/dx-.5,fy=(y-grid.ymin)/dx-.5,i=Math.floor(fx),j=Math.floor(fy),a=fx-i,b=fy-j,val=0,w=0;for(let yy=0;yy<2;yy++)for(let xx=0;xx<2;xx++){if(i+xx<0||i+xx>=nx||j+yy<0||j+yy>=ny)continue;let k=(j+yy)*nx+i+xx;if(!grid.wet[k])continue;let ww=(xx?a:1-a)*(yy?b:1-b);val+=ww*arr[k];w+=ww;}return w?val/w:0;}
 function rhs(H,Q,R,now){if(sourceFlux)sourceFlux.fill(0);
  for(const k of ids){u[k]=Q[k]/Math.max(.005,H[k]);v[k]=R[k]/Math.max(.005,H[k]);eta[k]=H[k]-dep[k];Rh[k]=Rq[k]=Rr[k]=0;}
  for(let z=0;z<ids.length;z++){const k=ids[z],[w,e,s,n]=neighbors[z];if(H[k]<.2||H[w]<.12||H[e]<.12||H[s]<.12||H[n]<.12){for(let m=0;m<4;m++){sx[m][k]=0;sy[m][k]=0;}continue;}const fields=[eta,H,u,v];for(let m=0;m<4;m++){const a=fields[m];sx[m][k]=minmod(a[k]-a[w],a[e]-a[k]);sy[m][k]=minmod(a[k]-a[s],a[n]-a[k]);}sx[1][k]=clamp(sx[1][k],-2*H[k],2*H[k]);sy[1][k]=clamp(sy[1][k],-2*H[k],2*H[k]);}
  for(let i=0;i<recipe.caissons.length;i++){const c=recipe.caissons[i];bayU[i]=c.amp*pulse(now-fireOffset-c.delay)*clamp(1-(now-abortAt)/.6,0,1);}
  let flux=0;
  for(const [L,Ri,axis,bay] of faces){
   if(L<0||Ri<0){const k=L>=0?L:Ri,sgn=L>=0?1:-1,Hk=H[k],un=axis===0?u[k]:v[k],ut=axis===0?v[k]:u[k],c=bay>=0?recipe.caissons[bay]:null;let up=bay>=0?bayU[bay]*(axis===0?c.nx:c.ny):0;
    if(bay>=0){up*=c.pitch/Math.max(.1,bayArea[bay]);if(now-fireOffset>c.delay+(cfg.prePull||0)+cfg.push+cfg.refill+1)up+=-(cfg.absorption??.35)*Math.sqrt(G/dep[k])*eta[k]*(axis===0?c.nx:c.ny);}
    if(sgn>0)hllc(Hk,un,ut,Hk,2*up-un,ut);else hllc(Hk,2*up-un,ut,Hk,un,ut);
    Rh[k]-=sgn*F[0]/dx;if(axis===0){Rq[k]-=sgn*F[1]/dx;Rr[k]-=sgn*F[2]/dx;}else{Rr[k]-=sgn*F[1]/dx;Rq[k]-=sgn*F[2]/dx;}if(bay>=0){flux-=sgn*F[0]*dx;if(sourceFlux)sourceFlux[bay]-=sgn*F[0]*dx;}continue;
   }
   const ss=axis===0?sx:sy,un=axis===0?u:v,ut=axis===0?v:u,ui=axis===0?2:3,vi=axis===0?3:2;
   const el=eta[L]+.5*ss[0][L],er=eta[Ri]-.5*ss[0][Ri],hl=Math.max(0,H[L]+.5*ss[1][L]),hr=Math.max(0,H[Ri]-.5*ss[1][Ri]),zl=el-hl,zr=er-hr,zf=Math.max(zl,zr),hls=Math.max(0,el-zf),hrs=Math.max(0,er-zf);
   hllc(hls,un[L]+.5*ss[ui][L],ut[L]+.5*ss[vi][L],hrs,un[Ri]-.5*ss[ui][Ri],ut[Ri]-.5*ss[vi][Ri]);
   Rh[L]-=F[0]/dx;Rh[Ri]+=F[0]/dx;
   const fl=(F[1]+.5*G*(hl*hl-hls*hls))/dx,fr=(F[1]+.5*G*(hr*hr-hrs*hrs))/dx,ft=F[2]/dx;
   if(axis===0){Rq[L]-=fl;Rq[Ri]+=fr;Rr[L]-=ft;Rr[Ri]+=ft;}else{Rr[L]-=fl;Rr[Ri]+=fr;Rq[L]-=ft;Rq[Ri]+=ft;}
  }
  for(const k of ids){Rq[k]-=G*H[k]*(sx[0][k]-sx[1][k])/dx;Rr[k]-=G*H[k]*(sy[0][k]-sy[1][k])/dx;}
  return flux;
 }
 function getUp(f,k,H,now){const bay=f[3];if(bay<0)return 0;const c=recipe.caissons[bay],component=f[2]===0?c.nx:c.ny;let up=c.amp*pulse(now-fireOffset-c.delay)*clamp(1-(now-abortAt)/.6,0,1)*component*c.pitch/Math.max(.1,bayArea[bay]);if(now-fireOffset>c.delay+(cfg.prePull||0)+cfg.push+cfg.refill+1)up+=-(cfg.absorption??.35)*Math.sqrt(G/dep[k])*(H[k]-dep[k])*component;return up;}
 function step(maxdt=.065){let speed=1;for(const k of ids)speed=Math.max(speed,Math.hypot(hu[k],hv[k])/Math.max(.005,h[k])+Math.sqrt(G*h[k]));const dt=Math.min(maxdt,.25*dx/speed);for(const k of ids)prevEta[k]=h[k]-dep[k];disp.coefficients(dep,brk,cfg.dispersion!==false,cfg.dispersionScale??1);disp.forward(h,hu,hv,pu,pv,t,getUp);const a=rhs(h,hu,hv,t),sourceFirst=sourceFlux?.slice();
  for(const k of ids){const provisional=h[k]+dt*Rh[k];if(provisional<.005)clipped+=.5*(.005-provisional)*dx*dx;h1[k]=Math.max(.005,provisional);q1[k]=hu[k]+dt*Rq[k];r1[k]=hv[k]+dt*Rr[k];pu1[k]=pu[k]+dt*Rq[k];pv1[k]=pv[k]+dt*Rr[k];}
  disp.recover(h1,pu1,pv1,q1,r1,t+dt,getUp);
  const b=rhs(h1,q1,r1,t+dt);if(sourceHistory&&sourceHistory.length<12001)sourceHistory.push({start_s:t,end_s:t+dt,flux_m3_s:Array.from(sourceFlux,(v,i)=>(v+sourceFirst[i])*.5)});injected+=(a+b)*.5*dt;const oldStage=h1.slice();for(const k of ids){nextPu[k]=.5*(pu[k]+pu1[k]+dt*Rq[k]);nextPv[k]=.5*(pv[k]+pv1[k]+dt*Rr[k]);h1[k]=Math.max(.005,.5*(h[k]+h1[k]+dt*Rh[k]));}
  disp.recover(h1,nextPu,nextPv,q1,r1,t+dt,getUp);
  for(const k of ids){let hh=.5*(h[k]+oldStage[k]+dt*Rh[k]);if(hh<.005){clipped+=(.005-hh)*dx*dx;hh=.005;}let q=q1[k],r=r1[k];if(!Number.isFinite(hh+q+r))throw Error('Non-finite solver state');const fr=1/(1+dt*G*.014**2*Math.hypot(q,r)/hh**(7/3));q*=fr;r*=fr;if(hh<.03){const dry=smooth(.005,.03,hh);q*=dry;r*=dry;}
   const sw=shoreWeight[k];if(sw>0){const nx=grid.penNX[k],ny=grid.penNY[k],qn=q*nx+r*ny,qt=-q*ny+r*nx,kn=sw*((cfg.shoreNormalDrag??6)+(cfg.shoreQuadraticDrag??1.5)*Math.abs(qn)/hh),kt=sw*(cfg.shoreTangentialDrag??.08),an=1/(1+dt*kn),at=1/(1+dt*kt),before=q*q+r*r;q=qn*an*nx-qt*at*ny;r=qn*an*ny+qt*at*nx;peninsulaDissipatedJ+=Math.max(0,before-q*q-r*r)/(2*hh)*1000*dx*dx;}
   const beach=grid.geo.role?root.SlabPoolAdapters[grid.geo.role].sponge(grid.X[k],grid.Y[k],cfg):cfg.damping*(1-smooth(.2,3,grid.edge[k]))*(grid.Y[k]<34?1:0),damp=Math.exp(-beach*dt),e=hh-dep[k];sponged+=e*(1-damp)*dx*dx;h[k]=dep[k]+e*damp;hu[k]=q*damp;hv[k]=r*damp;eta[k]=h[k]-dep[k];maxEta[k]=Math.max(maxEta[k],eta[k]);minEta[k]=Math.min(minEta[k],eta[k]);maxGlobal=Math.max(maxGlobal,eta[k]);}
  t+=dt;steps++;
  for(let z=0;z<ids.length;z++){const k=ids[z],[w,e,s,n]=neighbors[z],grad=Math.hypot(eta[e]-eta[w],eta[n]-eta[s])/(2*dx),ratio=Math.max(0,eta[k])/dep[k];brk[k]=(1-smooth(3.0,3.8,dep[k]))*Math.max(smooth(.32,.62,ratio),smooth(.10,.28,grad)*smooth(.12,.3,ratio));const fa=sample(foam,X[k]-hu[k]/h[k]*dt,Y[k]-hv[k]/h[k]*dt);foam2[k]=Math.max(fa*Math.exp(-dt/5.5),brk[k]*.85);}
  foam.set(foam2);
  if(steps%4===0){let en=0;for(const k of ids)en+=(.5*G*eta[k]**2+.5*(hu[k]**2+hv[k]**2)/h[k])*dx*dx*1000;peakEnergy=Math.max(peakEnergy,en);for(let side=0;side<2;side++)recipe.paths[side].gates.forEach((p,i)=>{if(times[side][i]!==null)return;const e=sample(eta,p.x,p.y),d=sample(dep,p.x,p.y),br=sample(brk,p.x,p.y);if(e>Math.max(.22,d*.24)&&br>.10)times[side][i]=t;});}
  return dt;
 }
 function metrics(){let mass=0,E=0;for(const k of ids){mass+=h[k]*dx*dx;E+=(.5*G*eta[k]**2+.5*(hu[k]**2+hv[k]**2)/h[k])*dx*dx*1000;}peakEnergy=Math.max(peakEnergy,E);const rides=recipe.paths.map((p,s)=>{const ts=times[s];let bad=0,count=ts.filter(x=>x!==null).length,first=ts.find(x=>x!==null),last=[...ts].reverse().find(x=>x!==null),end=0;for(let i=1;i<ts.length;i++){if(ts[i]!==null)end=p.gates[i].s;if(ts[i]!==null&&ts[i-1]!==null&&ts[i]<ts[i-1]-.25)bad++;}return {name:p.name,gatesReached:count,totalGates:ts.length,firstBreak:first??null,lastBreak:last??null,lengthReached:end,reversals:bad,times:ts,peakAtGates:p.gates.map(q=>sample(maxEta,q.x,q.y)-sample(minEta,q.x,q.y))};});return {t,steps,dispersion:{...disp.stats},etaMax:maxGlobal,volumeResidual:(mass-mass0)-(injected-sponged+clipped),injected,sponged,clipped,peninsulaDissipatedJ,energyJ:E,peakEnergyJ:peakEnergy,rides};}
 return {grid,cfg,recipe,sourceHistory,h,hu,hv,dep,eta,foam,brk,bayU,maxEta,minEta,times,step,sample,metrics,pulse,get t(){return t},get steps(){return steps},abort(){abortAt=t},refire(){if(t-fireOffset<recipe.span+(cfg.prePull||0)+cfg.push+cfg.refill+.25)return false;fireOffset=t;abortAt=Infinity;for(const side of times)side.fill(null);maxEta.fill(0);minEta.fill(0);return true;},get lastFire(){return fireOffset},initialize(fn){for(const k of ids){let q=fn(X[k],Y[k],dep[k]);h[k]=dep[k]+(q.eta||0);hu[k]=h[k]*(q.u||0);hv[k]=h[k]*(q.v||0);eta[k]=q.eta||0;}}};
}
root.Bender={pointSection,shoreProgress,blendedShoreProgress,targetAt,profileStats,completionStats,DEFAULT,inside,near,shoreData,bathyAt,makeGrid,depthField,paths,design,screen,createSolver,waveNumber};
if(typeof module!=='undefined')module.exports=root.Bender;
})(typeof self!=='undefined'?self:globalThis);
