'use strict';
(()=>{
 const video=$('film');
 let manifest=null,active=false,side='right',style='metallic',angle='face',environment='desert',finish='cinematic';
 let index=120,requestedIndex=120,modeToken=0,playEpoch=0,playingFilm=false,busy=false;
 let cancelPending=null,runFrames=[];
 const locked=['clean-reflections','shadows','lighting','display','roughness','exposure','ripples','whitewash','bed','boundaries','snapshot','camera-side'];
 const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 const pickMovie=(s,a,b,e=$('environment').value,finishChoice=$('surface-finish').value)=>{const clips=manifest?.environments?.[e]?.movies||(e==='coast'?manifest?.movies:null);const base=clips?.[s]?.[a]?.[b]||(s==='metallic'&&a==='face'?clips?.[b]:null);return finishChoice==='ultra'?base?.ultra:base;};
 const movie=()=>pickMovie(style,angle,side,environment,finish);
 function lock(){
  $('studio').classList.toggle('film-active',active);
  for(const id of locked)$(id).disabled=active;
  $('film-mode').setAttribute('aria-pressed',String(active));$('explore-mode').setAttribute('aria-pressed',String(!active));
  $('film-note').hidden=!active;$('film-angle-wrap').hidden=!active;$('film-orbit').hidden=!active;
 }
 function pause(){playingFilm=false;playEpoch++;video.pause();sync();}
 function sync(){
  if(!active||!frames.length)return;
  current=frames[index];frameIndex=index;$('timeline').value=index;$('frame-time').textContent=current.time_s.toFixed(3);
  $('frame-label').textContent=`STATE ${String(current.part).padStart(3,'0')} / 200 · 201 FILM FRAMES`;
  $('geometry-label').textContent='4K · FULL NATIVE MESH RENDER';$('resolution-label').textContent='LOSSLESS RGB · EVERY SAVED FRAME';
  $('triangle-count').textContent='4K film · all 201 saved states';$('play').textContent=playingFilm?'Ⅱ':'▶';
  $('play').setAttribute('aria-label',playingFilm?'Pause 4K film':'Play 4K film');$('play').setAttribute('aria-pressed',String(playingFilm));
  $('play-status').textContent=playingFilm?'Every saved frame · pace adapts if needed':busy?'Preparing requested 4K frame…':'4K film ready · every-frame playback';
  video.dataset.presentedState=String(index);video.dataset.playbackRunFrames=JSON.stringify(runFrames);
 }
 function fail(error){busy=false;pause();if(error?.name!=='AbortError')message('Film paused: '+error.message+'. No saved state was skipped.',true);}
 async function present(i){
  if(!active)return false;
  if(cancelPending)cancelPending();
  const token=modeToken,clip=movie();i=clamp(i,0,frames.length-1);
  const target=(i+.20)/clip.fps;
  if(video.dataset.decodedState===String(i)&&video.readyState>=2&&!video.seeking&&Math.abs(video.currentTime-target)<.002){index=i;busy=false;sync();return true;}
  busy=true;sync();
  const shown=await new Promise((resolve,reject)=>{
   let finished=false,callback=null;
   const cleanup=()=>{clearTimeout(timeout);video.removeEventListener('seeked',seeked);if(callback!==null&&video.cancelVideoFrameCallback)video.cancelVideoFrameCallback(callback);if(cancelPending===cancel)cancelPending=null;};
   const complete=(ok,error)=>{if(finished)return;finished=true;cleanup();if(error)reject(error);else resolve(ok);};
   const cancel=()=>complete(false);
   cancelPending=cancel;
   const timeout=setTimeout(()=>complete(false,new Error('The browser has not presented state '+i)),12000);
   const confirmed=(now,details)=>{
    if(token!==modeToken||!active){complete(false);return;}
    const decoded=Math.round(details.mediaTime*clip.fps);
    if(decoded===i){video.dataset.confirmation='decoded-frame-callback';video.dataset.decodedState=String(decoded);complete(true);}
    else callback=video.requestVideoFrameCallback(confirmed);
   };
   const seeked=()=>{
    if(token!==modeToken||!active){complete(false);return;}
    // Browsers without frame callbacks wait for decoding and two paint turns.
    if(!video.requestVideoFrameCallback)requestAnimationFrame(()=>requestAnimationFrame(()=>{
     if(video.readyState>=2&&!video.seeking&&Math.floor(video.currentTime*clip.fps)===i){video.dataset.confirmation='seeked-and-two-paints';complete(true);}
    }));
   };
   video.addEventListener('seeked',seeked);
   if(video.requestVideoFrameCallback)callback=video.requestVideoFrameCallback(confirmed);
   video.currentTime=Math.min(target,video.duration-.001);
   if(!video.requestVideoFrameCallback&&!video.seeking)seeked();
  });
  if(shown&&token===modeToken&&active){index=i;busy=false;sync();message('');return true;}
  return false;
 }
 async function start(){
  if(!active)return;
  const run=++playEpoch;playingFilm=true;sync();
  while(active&&busy&&playingFilm&&run===playEpoch)await wait(15);
  if(!active||!playingFilm||run!==playEpoch)return;
  if(index===frames.length-1)await present(0);
  if(!active||!playingFilm||run!==playEpoch)return;
  runFrames=[index];sync();
  await wait(1000/(movie().fps*Number($('playback-speed').value)));
  while(active&&playingFilm&&run===playEpoch&&index<frames.length-1){
   const before=performance.now(),next=index+1;
   try{if(!await present(next))return;}catch(error){fail(error);return;}
   if(run!==playEpoch||!playingFilm)return;
   runFrames.push(index);sync();
   const interval=(frames[index].time_s-frames[index-1].time_s)*1000/Number($('playback-speed').value);
   await wait(Math.max(0,interval-(performance.now()-before)));
  }
  if(run===playEpoch){playingFilm=false;sync();}
 }
 async function open(which,time=7.8,m=null){
  if(m)manifest=m;
  if(!manifest||!m){try{const response=await fetch('/media/manifest.json',{cache:'no-store'});if(response.ok)manifest=await response.json();}catch{}}
  if(!manifest||manifest.status!=='ready'||manifest.revision!=='barrel_v4'){message('The revised 4K films are being prepared.');return;}
  const nextSide=['left','right'].includes(which)?which:viewSide,nextStyle=$('water-style').value,nextAngle=$('film-angle').value,nextEnvironment=$('environment').value,nextFinish=$('surface-finish').value;
  const clip=pickMovie(nextStyle,nextAngle,nextSide);if(!clip){if(active){$('water-style').value=style;$('film-angle').value=angle;$('environment').value=environment;$('surface-finish').value=finish;}message('This surface-finish film is being prepared. Explore 3D already supports it.');return;}
  pause();modeToken++;if(cancelPending)cancelPending();busy=false;runFrames=[];
  side=nextSide;viewSide=side;style=nextStyle;angle=nextAngle;environment=nextEnvironment;finish=nextFinish;video.dataset.environment=environment;video.dataset.surfaceFinish=finish;mode='surface';$('display').value='cinematic';updateFrames();
  if(clip.frames!==201)throw Error('Film catalog does not contain every saved state');
  requestedIndex=Core.nearestFrameIndex(frames,time);index=requestedIndex;
  setPlaying(false);serial++;loader.cancel();loading=false;active=true;cameraName=side;
  delete video.dataset.decodedState;video.hidden=false;canvas.hidden=true;video.poster=clip.poster;video.src=clip.lossless;$('film-download').href=clip.compatible;video.load();busy=true;
  $('camera-label').textContent=(side==='left'?'SURF LEFT · EAST':'SURF RIGHT · WEST')+' / '+(finish==='ultra'?'ULTRA METALLIC / ':'')+(angle==='face'?'BARREL FILM':'CLOSE OBLIQUE FILM');
  $('camera-note').textContent='Rider facing shore. Choose a film angle, or Orbit this state in 3D for free movement.';
  for(const button of document.querySelectorAll('[data-camera]'))button.setAttribute('aria-pressed',String(button.dataset.camera===side));
  $('playback-speed').value='1';lock();sync();message('Opening the lossless 4K film…');
 }
 async function close(){
  if(!active)return;
  pause();modeToken++;if(cancelPending)cancelPending();const at=frames[index].time_s;
  active=false;busy=false;video.hidden=true;canvas.hidden=false;lock();setPlaying(false);mode='surface';$('display').value='cinematic';updateFrames();
  if(!bedBuffer)await loadBed();await loadFrame(Core.nearestFrameIndex(frames,at));
  if(active)return;setCamera(side);
  applyNativeAngle(angle);
 }
 video.addEventListener('loadedmetadata',()=>{if(active)present(requestedIndex).catch(fail);});
 video.addEventListener('error',()=>{if(active)fail(new Error('This browser could not decode the lossless film. Use the compatible MP4 download or Explore 3D'));});
 $('film-mode').addEventListener('click',()=>open(cameraName,current?.time_s??7.8).catch(fail));$('explore-mode').addEventListener('click',()=>close().catch(fail));
 $('environment').addEventListener('change',()=>{if(active)open(side,frames[index].time_s).catch(fail);});
 $('water-style').addEventListener('change',()=>{if(active)open(side,frames[index].time_s).catch(fail);});
 $('film-angle').addEventListener('change',()=>{if(active)open(side,frames[index].time_s).catch(fail);});$('surface-finish').addEventListener('change',()=>{if(active)open(side,frames[index].time_s).catch(fail);});
 $('film-orbit').addEventListener('click',()=>close().then(()=>{if(!active){freeCamera();canvas.focus();dirty=true;}}).catch(fail));
 video.addEventListener('keydown',event=>{if([' ','ArrowLeft','ArrowRight'].includes(event.key)){event.preventDefault();if(event.key===' ')toggle();else step(event.key==='ArrowRight'?1:-1);}});
 document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();});
 async function seek(time){pause();await present(Core.nearestFrameIndex(frames,time));}
 async function step(delta){pause();await present(index+delta);}
 function toggle(){if(playingFilm)pause();else start().catch(fail);}
 window.WB01Film={get active(){return active},open,close,seek(time){seek(time).catch(fail);},step(delta){step(delta).catch(fail);},toggle,speed(){},get state(){return{active,side,style,angle,finish,index,time:frames[index]?.time_s,playing:playingFilm,busy,runFrames:runFrames.slice()};}};
})();
