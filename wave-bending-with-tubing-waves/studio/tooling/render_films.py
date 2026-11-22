from pathlib import Path
import os, json, re, time, argparse, subprocess, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import moderngl
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

ROOT=Path(__file__).resolve().parents[1]
STUDIO=ROOT/'outputs/WB01_Cinematic_Studio'
SOURCE=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002/viewer/production_reef2aim')
MEDIA=STUDIO/'media'
FRAMES=ROOT/'work/film_frames'
FFMPEG='/mnt/c/Users/moore/Documents/Codex/2026-09-05/x20-i-m-going-to-send/work/lib/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe'
SIZE=(3840,2160)
LIGHT={'Sun':(-.48,.68,.55),'SunColor':(1.,.91,.74),'Zenith':(.025,.105,.21),'Horizon':(.19,.28,.34),'Water':(.004,.053,.072)}

def windows(path):return 'C:'+str(Path(path)).removeprefix('/mnt/c').replace('/','\\')
def normal(v):return v/(np.linalg.norm(v) or 1)
def view_matrix(e,t):
    z=normal(e-t);x=normal(np.cross([0,1,0],z));y=np.cross(z,x)
    return np.array([[*x,-np.dot(x,e)],[*y,-np.dot(y,e)],[*z,-np.dot(z,e)],[0,0,0,1]],np.float32)
def projection():
    f=1/np.tan(.68/2);n=.06;far=1600
    return np.array([[f/(SIZE[0]/SIZE[1]),0,0,0],[0,f,0,0],[0,0,(far+n)/(n-far),2*far*n/(n-far)],[0,0,-1,0]],np.float32)

def broad_anchors(v,meta):
    sample=v[::8];anchors={}
    for side,sign in [('left',1),('right',-1)]:
        near=np.zeros(len(sample),bool)
        for g in meta['gauges']:
            if g['location']=='crest' and g['side']==sign:near|=(sample[:,0]-g['x_m'])**2+(sample[:,1]-g['y_m'])**2<144
        keep=near&(sample[:,2]>=.25)&(sample[:,5]>=-.1);p=sample[keep,:3];weights=np.minimum(p[:,2]-.25,3)**3
        anchors[side]=np.average(p,axis=0,weights=weights) if weights.sum()>.01 else np.array([25,.0,.6]) if side=='left' else np.array([-23,41,.6])
        if side=='left' and weights.sum()<=.01:anchors[side][1]=40
    return anchors

def lip_anchors(v,indices,base):
    select=(v[:,2]>=.35)&(v[:,5]<=-.25);ids=np.flatnonzero(select)
    distances=np.stack([(v[ids,0]-base[s][0])**2+(v[ids,1]-base[s][1])**2 for s in ['left','right']],axis=1)
    side=np.argmin(distances,axis=1);within=distances[np.arange(len(ids)),side]<144;ids=ids[within];side=side[within]
    result={s:{'point':base[s],'kind':'elevated-region'} for s in base}
    if not len(ids):return result
    lookup=np.full(len(v),-1,np.int32);lookup[ids]=np.arange(len(ids));tri=lookup[indices.reshape(-1,3)]
    rows=[];cols=[]
    for a,b in [(0,1),(1,2),(2,0)]:
        edge=tri[(tri[:,a]>=0)&(tri[:,b]>=0)][:,[a,b]]
        edge=edge[side[edge[:,0]]==side[edge[:,1]]];rows.extend(edge[:,0]);cols.extend(edge[:,1])
    graph=coo_matrix((np.ones(len(rows)),(rows,cols)),shape=(len(ids),len(ids)))
    _,labels=connected_components(graph,directed=False);counts=np.bincount(labels)
    for which,s in enumerate(['left','right']):
        best=0
        for group in np.flatnonzero(counts>=64):
            selected=ids[labels==group]
            if side[np.flatnonzero(labels==group)[0]]!=which:continue
            p=v[selected,:3];span=np.ptp(p,axis=0)
            if np.hypot(span[0],span[1])>=1.5 and len(p)>best:result[s]={'point':p.mean(axis=0),'kind':'connected-underside'};best=len(p)
    return result

def shaders():
    js=(STUDIO/'studio.js').read_text();common=re.search(r'const common=`(.*?)`;',js,re.S).group(1)
    result={}
    for name in ['surfaceVS','surfaceFS','bedVS','bedFS','skyVS','skyFS']:
        text=re.search(r'const '+name+r'=`(.*?)`;',js,re.S).group(1).replace('${common}',common)
        result[name]=text.replace('#version 300 es','#version 330').replace('precision highp float;','')
    return result

def write_status(state):
    temporary=MEDIA/'manifest.tmp';temporary.write_text(json.dumps(state,indent=2));temporary.replace(MEDIA/'manifest.json')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--pilot',action='store_true');args=ap.parse_args()
    MEDIA.mkdir(exist_ok=True);FRAMES.mkdir(exist_ok=True)
    for side in ['left','right']:(FRAMES/side).mkdir(exist_ok=True)
    meta=json.loads((SOURCE/'case.json').read_text());catalog=json.loads((SOURCE/'review/manifest.json').read_text());frames=catalog['frames']
    assert len(frames)==201 and [f['part'] for f in frames]==list(range(201))
    if args.pilot:frames=[frames[120]]
    ctx=moderngl.create_standalone_context(backend='egl',require=330);code=shaders()
    water=ctx.program(vertex_shader=code['surfaceVS'],fragment_shader=code['surfaceFS'])
    bed=ctx.program(vertex_shader=code['bedVS'],fragment_shader=code['bedFS'])
    sky=ctx.program(vertex_shader=code['skyVS'],fragment_shader=code['skyFS']);skyvao=ctx.vertex_array(sky,[])
    color=ctx.renderbuffer(SIZE,components=4,samples=4);depth=ctx.depth_renderbuffer(SIZE,samples=4)
    target=ctx.framebuffer(color_attachments=[color],depth_attachment=depth);output=ctx.simple_framebuffer(SIZE,components=4)
    m=meta['reference_geometry']['meshes'][0];bedv=ctx.buffer((SOURCE/m['vertex_file']).read_bytes());bedi=ctx.buffer((SOURCE/m['index_file']).read_bytes());bedvao=ctx.vertex_array(bed,[(bedv,'3f','aPosition')],bedi,index_element_size=4)
    foammeta=json.loads((STUDIO/'effects/manifest.json').read_text());foam=ctx.texture((foammeta['width'],foammeta['height']),1,dtype='f1');foam.filter=(moderngl.LINEAR,moderngl.LINEAR);foam.repeat_x=foam.repeat_y=False
    font=ImageFont.truetype('/mnt/c/Windows/Fonts/segoeui.ttf',30);small=ImageFont.truetype('/mnt/c/Windows/Fonts/segoeui.ttf',24)
    state={'status':'rendering','resolution':list(SIZE),'native_states':201,'rendered_states':0,'renderer':ctx.info['GL_RENDERER'],'source':'production_dp100_reef2aim','surf_convention':'Rider facing shore/native -y: left=east/+x, right=west/-x','geometry_thinning':False,'whitewash':'cosmetic native surface-contact mask','movies':{}}
    if not args.pilot:write_status(state)
    trajectories={};records=[];start=time.time()
    for f in frames:
        s=f['surface'];vp=SOURCE/'review'/s['vertex_file'];ip=SOURCE/'review'/s['index_file'];assert vp.stat().st_size==s['vertex_count']*28 and ip.stat().st_size==s['index_count']*4
        v=np.fromfile(vp,dtype='<f4').reshape(-1,7);indices=np.fromfile(ip,dtype='<u4');assert np.isfinite(v).all() and indices.max()<len(v)
        anchors=lip_anchors(v,indices,broad_anchors(v,meta));vb=ctx.buffer(v.tobytes());ib=ctx.buffer(indices.tobytes());vao=ctx.vertex_array(water,[(vb,'3f 3f 1f','aPosition','aNormal','aSpeed')],ib,index_element_size=4)
        foam.write((STUDIO/'effects'/f"whitewash_{f['part']:04d}.bin").read_bytes());foam.use(0)
        for side in ['left','right']:
            a=anchors[side];raw=np.array([a['point'][0],max(.3,a['point'][2]-(0 if a['kind']=='connected-underside' else .55)),-a['point'][1]])
            if side in trajectories:
                delta=raw-trajectories[side];length=np.linalg.norm(delta);raw=trajectories[side]+delta*min(.24,1.2/max(length,.001))
            trajectories[side]=raw;t=raw;az=.45 if side=='left' else -.55;el=np.arcsin(np.clip((1.7-t[1])/16,-.5,.5));e=t+np.array([16*np.sin(az)*np.cos(el),16*np.sin(el),16*np.cos(az)*np.cos(el)])
            mat=view_matrix(e,t);proj=projection();forward=normal(t-e);right=normal(np.cross(forward,[0,1,0]));up=np.cross(right,forward)
            for program in [sky,bed,water]:
                for key,value in LIGHT.items():
                    if 'u'+key in program:program['u'+key].value=value
                if 'uExposure' in program:program['uExposure'].value=1.05
                if 'uView' in program:program['uView'].write(mat.tobytes(order='F'));program['uProjection'].write(proj.tobytes(order='F'))
            sky['uForward'].value=tuple(forward);sky['uRight'].value=tuple(right);sky['uUp'].value=tuple(up);sky['uAspect'].value=SIZE[0]/SIZE[1]
            bed['uSand'].value=(.43,.37,.25)
            for name,value in {'uEye':tuple(e),'uRoughness':.22,'uSpeedMax':max(1,int(np.ceil(s['speed_range_m_s'][1]))),'uTime':f['time_s'],'uRipples':True,'uMode':0,'uWhitewash':True,'uFoam':0,'uFoamBounds':(-100.8,-43.2,201.6,116.4)}.items():
                if name in water:water[name].value=value
            target.use();ctx.viewport=(0,0,*SIZE);target.clear(0,0,0,1);ctx.disable(moderngl.DEPTH_TEST);skyvao.render(vertices=3);ctx.enable(moderngl.DEPTH_TEST);bedvao.render();vao.render()
            ctx.copy_framebuffer(output,target);image=Image.frombytes('RGB',SIZE,output.read(components=3,alignment=1)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            d=ImageDraw.Draw(image);d.rectangle((0,2058,3840,2160),fill=(4,20,33));label='EAST / +x' if side=='left' else 'WEST / -x'
            d.text((55,2075),f"WB01  /  SURF {side.upper()}  /  {label}  /  {f['time_s']:.3f} s",font=font,fill=(209,242,244))
            d.text((55,2120),'4K · complete native mesh · rider-facing-shore directions · cosmetic blue / whitewash appearance',font=small,fill=(156,190,210))
            file=FRAMES/side/f"frame_{f['part']:04d}.png";image.save(file,compress_level=2)
            if f['part']==120:image.save(MEDIA/f'WB01_Surf_{side.title()}_4K.png')
        vao.release();vb.release();ib.release();records.append({'part':f['part'],'time_s':f['time_s'],'vertices':len(v),'triangles':len(indices)//3});del v,indices
        state['rendered_states']=len(records);state['elapsed_s']=round(time.time()-start,1)
        if f['part']%20==0 or args.pilot:print(json.dumps({'part':f['part'],'states':len(records),'total':len(frames),'elapsed_s':state['elapsed_s']}),flush=True);write_status(state) if not args.pilot else None
    (ROOT/'outputs/WB01_Film_Render_Record.json').write_text(json.dumps({**state,'frames':records},indent=2))
    if args.pilot:return
    state['status']='encoding';write_status(state);fps=200/catalog['frames'][-1]['time_s']
    for side in ['left','right']:
        name=f'WB01_Surf_{side.title()}_4K';input=windows(FRAMES/side/'frame_%04d.png')
        for extension,options in [('webm',['-c:v','libvpx-vp9','-lossless','1','-pix_fmt','gbrp','-colorspace','rgb','-color_range','pc','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','4']),('mp4',['-c:v','libx264','-crf','12','-preset','fast','-pix_fmt','yuv420p','-threads','4','-movflags','+faststart'])]:
            out=MEDIA/(name+'.'+extension);log=ROOT/'work'/f'encode_{side}_{extension}.log'
            with log.open('w') as logs:
                command=[FFMPEG,'-hide_banner','-y','-framerate',f'{fps:.9f}','-i',input,'-frames:v','201',*options,'-an',windows(out)]
                result=subprocess.run(command,stdout=logs,stderr=logs);assert result.returncode==0,log.read_text()[-5000:]
            print(json.dumps({'encoded':out.name,'bytes':out.stat().st_size}),flush=True)
        state['movies'][side]={'lossless':'/media/'+name+'.webm','compatible':'/media/'+name+'.mp4','poster':'/media/'+name+'.png','frames':201,'width':3840,'height':2160,'fps':fps,'duration_s':201/fps,'label':'Surf '+side.title()+(' · east / +x' if side=='left' else ' · west / -x')}
        write_status(state)
    state['status']='ready';state['elapsed_s']=round(time.time()-start,1);state['lossless_verification']='pending decoded RGB comparison';write_status(state)
    print(json.dumps(state),flush=True)

if __name__=='__main__':main()
