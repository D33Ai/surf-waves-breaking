(function(root,factory){
  'use strict';
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.WaveReviewCore=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const MAX_FRAME_BYTES=1100000000;
  function safePath(path){
    if(typeof path!=='string'||!path||path.startsWith('/')||path.includes('\\')||path.includes('\0')||path.split('/').some(p=>p==='..'||p==='.')||/^[a-z]+:/i.test(path))throw Error('Catalog contains an invalid local data path');
    return path.split('/').map(encodeURIComponent).join('/');
  }
  function region(meta){
    let r=meta.region;
    if(!r&&Number.isFinite(meta.pool_length_m)&&Number.isFinite(meta.pool_width_m))r={xmin:0,xmax:meta.pool_length_m,ymin:-meta.pool_width_m/2,ymax:meta.pool_width_m/2,zmin:-(meta.offshore_depth_m||1),zmax:meta.domain_top_z_m||1};
    if(!r)return null;
    for(const axis of ['x','y','z'])if(!Number.isFinite(r[axis+'min'])||!Number.isFinite(r[axis+'max'])||r[axis+'max']<=r[axis+'min'])throw Error('Invalid case region on '+axis+' axis');
    return r;
  }
  function validateCatalog(value){
    if(!value||!Array.isArray(value.frames))throw Error('Missing frame catalog');
    const parts=new Set();
    for(const f of value.frames){
      if(!Number.isInteger(f.part)||f.part<0||parts.has(f.part)||!Number.isFinite(f.time_s)||f.time_s<0)throw Error('Invalid or duplicate saved frame identity');
      parts.add(f.part);
      for(const type of ['particles','surface']){
        const x=f[type];if(!x||x.available===false)continue;
        if(type==='particles'){
          safePath(x.file);
          if(!Number.isInteger(x.point_count)||x.point_count<1||x.bytes>MAX_FRAME_BYTES||x.bytes!==x.point_count*24||!Number.isInteger(x.fluid_particles)||!Number.isInteger(x.boundary_particles)||x.fluid_particles<0||x.boundary_particles<0||x.fluid_particles+x.boundary_particles!==x.point_count)throw Error('Inconsistent particle catalog or frame exceeds the 1.1 GB browser budget');
          if(x.full_particles!==true||x.display_modulus!==1)throw Error('Particle view requires an explicitly unthinned native export');
        }else{
          safePath(x.vertex_file);safePath(x.index_file);
          if(!Number.isInteger(x.vertex_count)||x.vertex_count<3||!Number.isInteger(x.index_count)||x.index_count<3||x.index_count%3||x.vertex_count>16000000||x.index_count>100000000)throw Error('Invalid surface counts');
          if(x.bytes_vertices!==undefined&&x.bytes_vertices!==x.vertex_count*28)throw Error('Surface vertex length disagrees with layout');
          if(x.bytes_indices!==undefined&&x.bytes_indices!==x.index_count*4)throw Error('Surface index length disagrees with layout');
          if(x.vertex_count*28+x.index_count*4>MAX_FRAME_BYTES)throw Error('Surface frame exceeds the 1.1 GB browser budget');
        }
      }
    }
    return value;
  }
  function availableFrames(catalog,mode){return catalog.frames.filter(f=>f[mode]&&f[mode].available!==false).slice().sort((a,b)=>a.time_s-b.time_s||a.part-b.part)}
  function nearestFrameIndex(frames,time){if(!frames.length)return -1;return frames.reduce((best,f,i)=>Math.abs(f.time_s-time)<Math.abs(frames[best].time_s-time)?i:best,0)}
  function playbackDelay(frames,index,speed){
    if(!(speed>0&&Number.isFinite(speed)))throw Error('Playback speed must be positive');
    const dt=frames[index+1]?frames[index+1].time_s-frames[index].time_s:0;
    return Math.max(0,dt)*1000/speed;
  }
  function cameraLimits(meta,distance=0){
    const r=region(meta),diagonal=r?Math.hypot(r.xmax-r.xmin,r.ymax-r.ymin,r.zmax-r.zmin):2;
    const maxDistance=Math.max(10,diagonal*6,(Number(meta.focus_distance_m)||0)*2);
    return {minDistance:.5,maxDistance,far:Math.max(100,distance+diagonal*3,maxDistance+diagonal)};
  }
  function terminalRun(progress){
    return ['stopped','failed','completed','review_ready','canceled','cancelled'].includes(progress.status)
      ||(progress.solver_complete===true&&progress.solver_running!==true);
  }
  function estimatedRemaining(progress,end){
    if(terminalRun(progress))return null;
    const physical=Number(progress.saved_time_s??progress.simulation_time_s);
    const runtime=Number(String(progress.last_native_row?.['SimRuntime [s]']??'').replaceAll(',',''));
    // Pair saved physical time with runtime recorded at that same save. A
    // heartbeat between large frames must not inflate the remaining estimate.
    if(physical>0&&Number.isFinite(physical)&&runtime>0&&Number.isFinite(runtime)&&Number.isFinite(end)&&end>0)return Math.max(0,end-physical)*runtime/physical;
    return Number.isFinite(progress.eta_s)&&progress.eta_s>=0?progress.eta_s:null;
  }
  function coverage(frames,meta,catalog,mode){
    const expected=catalog.coverage?.[mode]?.native_frames??meta.expected_native_frames;
    const complete=Number.isInteger(expected)&&frames.length===expected&&frames.every((f,i)=>f.part===i)&&catalog.statuses?.[mode]==='ready';
    const scope=mode==='particles'?'Every saved record at the selected times':'Reconstructed from native water records';
    return {expected,complete,label:scope+(complete?' · all expected saved times':` · ${frames.length} available saved times`)};
  }
  // One async load at a time. A canceled native read must settle before a new
  // read starts; late results can never replace the most recently requested frame.
  class SequentialLatest{
    constructor(){this.serial=0;this.controller=null;this.pending=Promise.resolve()}
    cancel(){this.serial++;if(this.controller)this.controller.abort();this.controller=null}
    request(load,apply,onError){
      this.cancel();const serial=this.serial,previous=this.pending;
      const task=(async()=>{
        await previous.catch(()=>{});
        if(serial!==this.serial)return false;
        const controller=new AbortController();this.controller=controller;
        try{
          const value=await load(controller.signal,()=>serial===this.serial);
          if(controller.signal.aborted||serial!==this.serial)return false;
          await apply(value);
          return true;
        }catch(error){if(serial===this.serial&&error.name!=='AbortError'){if(onError)onError(error);else throw error}return false}
        finally{if(serial===this.serial)this.controller=null}
      })();
      this.pending=task;return task;
    }
  }
  // Camera framing only. Inspect a connected patch of elevated underside
  // vertices near an independently derived broad crest-band anchor. Source
  // positions, normals and triangle indices are read, never modified.
  function selectLipCameraTargets(vertices,indices,anchors,options={}){
    const sides=['left','right'],radius=options.radius??12;
    const minHeight=(options.datum??0)+Math.max(.35,(options.dp??.1)*3.5);
    const normalMax=-.25,minCount=64,minSpan=1.5;
    const result={},candidates=[],candidateSides=[];
    for(const side of sides)result[side]={point:anchors[side].slice(),kind:'elevated-region',count:0,span:null};
    for(let off=0;off<vertices.length;off+=7){
      if(vertices[off+2]<minHeight||vertices[off+5]>normalMax)continue;
      let selected=-1,best=radius*radius;
      for(let s=0;s<2;s++){
        const a=anchors[sides[s]],d=(vertices[off]-a[0])**2+(vertices[off+1]-a[1])**2;
        if(d<best){best=d;selected=s}
      }
      if(selected>=0){candidates.push(off/7);candidateSides.push(selected)}
    }
    if(!candidates.length)return result;
    const ids=new Int32Array(vertices.length/7),parents=new Int32Array(candidates.length);
    for(let i=0;i<candidates.length;i++){ids[candidates[i]]=i+1;parents[i]=i}
    function find(i){while(parents[i]!==i){parents[i]=parents[parents[i]];i=parents[i]}return i}
    function union(a,b){if(a&&b&&candidateSides[a-1]===candidateSides[b-1])parents[find(b-1)]=find(a-1)}
    for(let i=0;i<indices.length;i+=3){
      const a=ids[indices[i]],b=ids[indices[i+1]],c=ids[indices[i+2]];
      if(a&&b)union(a,b);if(b&&c)union(b,c);if(c&&a)union(c,a);
    }
    const groups=new Map();
    for(let i=0;i<candidates.length;i++){
      const root=find(i);let group=groups.get(root);
      if(!group){group={side:sides[candidateSides[i]],count:0,sum:[0,0,0],min:[Infinity,Infinity,Infinity],max:[-Infinity,-Infinity,-Infinity]};groups.set(root,group)}
      group.count++;const off=candidates[i]*7;
      for(let j=0;j<3;j++){const v=vertices[off+j];group.sum[j]+=v;group.min[j]=Math.min(group.min[j],v);group.max[j]=Math.max(group.max[j],v)}
    }
    for(const group of groups.values()){
      const span=group.max.map((v,i)=>v-group.min[i]);
      if(group.count<minCount||Math.hypot(span[0],span[1])<minSpan)continue;
      if(group.count<=result[group.side].count)continue;
      result[group.side]={point:group.sum.map(v=>v/group.count),kind:'connected-underside',count:group.count,span};
    }
    return result;
  }
  // Retry transport interruptions only. Catalogue/length errors stay terminal.
  // Reuse one destination buffer across attempts so retries do not multiply RAM.
  async function readBinary(url,bytes,options={}){
    if(!Number.isSafeInteger(bytes)||bytes<1||bytes>MAX_FRAME_BYTES)throw Error('Invalid binary size');
    const signal=options.signal,isLatest=options.isLatest||(()=>true),fetcher=options.fetch||globalThis.fetch;
    const delays=options.delays||[250,750];
    function current(){if(signal?.aborted||!isLatest())throw new DOMException('Canceled','AbortError')}
    function transient(error){const e=new Error(error?.message||String(error));e.transientNativeRead=true;return e}
    function wait(ms){return new Promise((resolve,reject)=>{
      const abort=()=>{clearTimeout(timer);signal?.removeEventListener('abort',abort);reject(new DOMException('Canceled','AbortError'))};
      const timer=setTimeout(()=>{signal?.removeEventListener('abort',abort);try{current();resolve()}catch(e){reject(e)}},ms);
      signal?.addEventListener('abort',abort,{once:true});if(signal?.aborted)abort();
    })}
    current();const data=new Uint8Array(bytes);
    for(let attempt=0;attempt<3;attempt++){
      current();let reader=null,complete=false;
      try{
        let response;
        try{response=await fetcher(url,{signal,cache:'no-store'})}catch(e){current();if(e.name==='AbortError')throw e;throw transient(e)}
        current();
        if(!response.ok){
          const error=Error('Native file returned '+response.status);
          if(response.body)await response.body.cancel().catch(()=>{});
          if(response.status===408||response.status===429||response.status>=500)throw transient(error);
          throw error;
        }
        if(!response.body)throw Error('Native file has no response body');
        const declared=response.headers?.get('Content-Length');
        if(declared!==null&&declared!==undefined&&Number(declared)!==bytes){await response.body.cancel().catch(()=>{});throw Error('File length disagrees with its catalog')}
        reader=response.body.getReader();let offset=0;
        while(true){
          current();let chunk;
          try{chunk=await reader.read()}catch(e){current();if(e.name==='AbortError')throw e;throw transient(e)}
          current();if(chunk.done)break;
          if(offset+chunk.value.length>bytes)throw Error('File exceeds its catalog size');
          data.set(chunk.value,offset);offset+=chunk.value.length;
          options.onProgress?.(offset,bytes,attempt+1);
        }
        if(offset!==bytes)throw Error('File is shorter than its catalog size');
        current();complete=true;return data.buffer;
      }catch(e){
        current();
        if(!e.transientNativeRead)throw e;
        if(attempt===2)throw Error(e.message+' (after 3 transfer attempts)');
        options.onRetry?.(attempt+2,e);
      }finally{
        if(reader){if(!complete)await reader.cancel().catch(()=>{});reader.releaseLock()}
      }
      await wait(delays[attempt]??0);
    }
  }
  return {MAX_FRAME_BYTES,safePath,region,validateCatalog,availableFrames,nearestFrameIndex,playbackDelay,cameraLimits,terminalRun,estimatedRemaining,coverage,SequentialLatest,readBinary,selectLipCameraTargets};
});
