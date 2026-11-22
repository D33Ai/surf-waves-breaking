from pathlib import Path
import os,json,time,subprocess,hashlib,argparse
import numpy as np
from PIL import Image,ImageDraw,ImageFont
import moderngl
from render_films import ROOT,STUDIO,SOURCE,FFMPEG,SIZE,windows,normal,view_matrix,projection,broad_anchors,lip_anchors,shaders

MEDIA=STUDIO/'media'
FRAMES=ROOT/'work/film_frames_v3'
STYLES={'metallic':'Metallic ocean blue','hawaii':'Hawaii tropical blue'}
ANGLES={'face':'Face view','elevated':'Elevated oblique'}
LIGHT={'Sun':(-.48,.68,.55),'SunColor':(1.,.92,.79),'Zenith':(.20,.34,.43),'Horizon':(.73,.57,.38),'Water':(.004,.053,.072)}
SAND=(.66,.45,.22)

def publish(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2),encoding='utf-8');tmp.replace(path)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--pilot',action='store_true');ap.add_argument('--state',type=int,default=158);args=ap.parse_args()
    meta=json.loads((SOURCE/'case.json').read_text());catalog=json.loads((SOURCE/'review/manifest.json').read_text());states=catalog['frames']
    assert len(states)==201 and [f['part'] for f in states]==list(range(201))
    ctx=moderngl.create_standalone_context(backend='egl',require=330)
    assert 'NVIDIA' in ctx.info['GL_RENDERER'],ctx.info['GL_RENDERER']
    code=shaders();import re
    js=(STUDIO/'studio.js').read_text();common=re.search(r'const common=`(.*?)`;',js,re.S).group(1)
    for name in ['terrainVS','terrainFS']:
        code[name]=re.search(r'const '+name+r'=`(.*?)`;',js,re.S).group(1).replace('${common}',common).replace('#version 300 es','#version 330').replace('precision highp float;','')
    terrain=ctx.program(vertex_shader=code['terrainVS'],fragment_shader=code['terrainFS']);terrainv=ctx.buffer((STUDIO/'scenery/desert.vertices.bin').read_bytes());terraini=ctx.buffer((STUDIO/'scenery/desert.indices.bin').read_bytes());terrainvao=ctx.vertex_array(terrain,[(terrainv,'3f 3f','aPosition','aNormal')],terraini,index_element_size=4)
    water=ctx.program(vertex_shader=code['surfaceVS'],fragment_shader=code['surfaceFS']);bed=ctx.program(vertex_shader=code['bedVS'],fragment_shader=code['bedFS']);sky=ctx.program(vertex_shader=code['skyVS'],fragment_shader=code['skyFS']);skyvao=ctx.vertex_array(sky,[])
    color=ctx.renderbuffer(SIZE,components=4,samples=4);depth=ctx.depth_renderbuffer(SIZE,samples=4);target=ctx.framebuffer(color_attachments=[color],depth_attachment=depth);output=ctx.simple_framebuffer(SIZE,components=4)
    mesh=meta['reference_geometry']['meshes'][0];bedv=ctx.buffer((SOURCE/mesh['vertex_file']).read_bytes());bedi=ctx.buffer((SOURCE/mesh['index_file']).read_bytes());bedvao=ctx.vertex_array(bed,[(bedv,'3f','aPosition')],bedi,index_element_size=4)
    masks=json.loads((STUDIO/'effects/manifest.json').read_text());foam=ctx.texture((masks['width'],masks['height']),1,dtype='f1');foam.filter=(moderngl.LINEAR,moderngl.LINEAR);foam.repeat_x=foam.repeat_y=False;foam.use(0)
    font=ImageFont.truetype('/mnt/c/Windows/Fonts/segoeui.ttf',30);small=ImageFont.truetype('/mnt/c/Windows/Fonts/segoeui.ttf',24)
    keys=[(style,angle,side) for style in STYLES for angle in ANGLES for side in ['left','right']]
    for key in keys:(FRAMES/Path(*key)).mkdir(parents=True,exist_ok=True)
    start=time.time();trajectories={};records=[];pixel_hashes={'_'.join(k):[] for k in keys}
    progress={'status':'rendering','revision':'desert_v3','native_states':201,'rendered_states':0,'variants':8,'resolution':list(SIZE),'renderer':ctx.info['GL_RENDERER'],'geometry_thinning':False,'surroundings':'Arabian sand dunes','scenery_changes_source_water':False,'roughness':.30,'cosmetic_normal_ripples':False}
    if not args.pilot:publish(ROOT/'work/film_v3_progress.json',progress)
    for f in ([states[args.state]] if args.pilot else states):
        s=f['surface'];vp=SOURCE/'review'/s['vertex_file'];ip=SOURCE/'review'/s['index_file'];assert vp.stat().st_size==s['vertex_count']*28 and ip.stat().st_size==s['index_count']*4
        v=np.fromfile(vp,dtype='<f4').reshape(-1,7);indices=np.fromfile(ip,dtype='<u4');assert np.isfinite(v).all() and indices.max()<len(v)
        anchors=lip_anchors(v,indices,broad_anchors(v,meta));vb=ctx.buffer(v.tobytes());ib=ctx.buffer(indices.tobytes());vao=ctx.vertex_array(water,[(vb,'3f 3f 1f','aPosition','aNormal','aSpeed')],ib,index_element_size=4)
        foam.write((STUDIO/'effects'/f"whitewash_{f['part']:04d}.bin").read_bytes())
        targets={}
        for side in ['left','right']:
            a=anchors[side];raw=np.array([a['point'][0],max(.3,a['point'][2]-(0 if a['kind']=='connected-underside' else .55)),-a['point'][1]])
            if side in trajectories:
                delta=raw-trajectories[side];raw=trajectories[side]+delta*min(.24,1.2/max(np.linalg.norm(delta),.001))
            trajectories[side]=raw;targets[side]=raw
        for style,angle,side in keys:
            t=targets[side];az=.45 if side=='left' else -.55;distance=16;eye_height=1.7
            if angle=='elevated':az+=.50 if side=='left' else -.50;distance=21;eye_height=4.0
            el=np.arcsin(np.clip((eye_height-t[1])/distance,-.5,.5));e=t+np.array([distance*np.sin(az)*np.cos(el),distance*np.sin(el),distance*np.cos(az)*np.cos(el)])
            mat=view_matrix(e,t);proj=projection();forward=normal(t-e);right=normal(np.cross(forward,[0,1,0]));up=np.cross(right,forward)
            for program in [sky,bed,water,terrain]:
                for key,value in LIGHT.items():
                    if 'u'+key in program:program['u'+key].value=value
                if 'uExposure' in program:program['uExposure'].value=1.05
                if 'uView' in program:program['uView'].write(mat.tobytes(order='F'));program['uProjection'].write(proj.tobytes(order='F'))
            sky['uForward'].value=tuple(forward);sky['uRight'].value=tuple(right);sky['uUp'].value=tuple(up);sky['uAspect'].value=SIZE[0]/SIZE[1];bed['uSand'].value=SAND;terrain['uSand'].value=SAND;terrain['uEye'].value=tuple(e)
            for name,value in {'uEye':tuple(e),'uRoughness':.30,'uSpeedMax':max(1,int(np.ceil(s['speed_range_m_s'][1]))),'uTime':f['time_s'],'uRipples':False,'uMode':0,'uPalette':int(style=='hawaii'),'uWhitewash':True,'uFoam':0,'uFoamBounds':(-100.8,-43.2,201.6,116.4)}.items():
                if name in water:water[name].value=value
            target.use();ctx.viewport=(0,0,*SIZE);target.clear(0,0,0,1);ctx.disable(moderngl.DEPTH_TEST);skyvao.render(vertices=3);ctx.enable(moderngl.DEPTH_TEST);terrainvao.render();bedvao.render();vao.render();ctx.copy_framebuffer(output,target)
            image=Image.frombytes('RGB',SIZE,output.read(components=3,alignment=1)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            d=ImageDraw.Draw(image);d.rectangle((0,2058,3840,2160),fill=(4,20,33));label='EAST / +x' if side=='left' else 'WEST / -x'
            d.text((55,2075),f"WB01 / SURF {side.upper()} / {label} / {f['time_s']:.3f} s / STATE {f['part']:03d}",font=font,fill=(209,242,244))
            d.text((55,2120),f"4K · full native mesh · {STYLES[style]} · {ANGLES[angle]} · Arabian sand dunes · blended impact foam",font=small,fill=(156,190,210))
            name=f'WB01_Surf_{side.title()}_{style.title()}_{angle.title()}_4K_r3';pixel_hashes['_'.join((style,angle,side))].append(hashlib.md5(image.tobytes()).hexdigest())
            if not args.pilot:image.save(FRAMES/style/angle/side/f"frame_{f['part']:04d}.png",compress_level=1)
            if args.pilot:image.save(ROOT/'outputs'/f'Desert_Pilot_{style}_{angle}_{side}_{f["part"]}.png')
            elif f['part']==120:image.save(MEDIA/(name+'.png'))
        vao.release();vb.release();ib.release();records.append({'part':f['part'],'time_s':f['time_s'],'vertices':len(v),'triangles':len(indices)//3,'variants_rendered':8});del v,indices
        progress.update(rendered_states=len(records),elapsed_s=round(time.time()-start,1))
        if f['part']%10==0 or args.pilot:
            print(json.dumps(progress),flush=True)
            if not args.pilot:publish(ROOT/'work/film_v3_progress.json',progress)
    if args.pilot:return
    publish(ROOT/'work/film_v3_RGB_hashes.json',pixel_hashes)
    fps=200/states[-1]['time_s'];manifest={**progress,'status':'encoding','source':'production_dp100_reef2aim','surf_convention':'Rider facing shore/native -y: left=east/+x, right=west/-x','palettes':STYLES,'angles':ANGLES,'whitewash':'cosmetic contact mask with height/orientation/patch blend','all_saved_states_required':True,'movies':{}}
    for number,(style,angle,side) in enumerate(keys):
        name=f'WB01_Surf_{side.title()}_{style.title()}_{angle.title()}_4K_r3'
        for extension,options in [('webm',['-c:v','libvpx-vp9','-lossless','1','-pix_fmt','gbrp','-colorspace','rgb','-color_range','pc','-g','8','-lag-in-frames','0','-auto-alt-ref','0','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','4']),('mp4',['-c:v','libx264','-crf','12','-preset','fast','-pix_fmt','yuv420p','-g','8','-threads','4','-movflags','+faststart'])]:
            log=ROOT/'work'/f'encode_v3_{style}_{angle}_{side}_{extension}.log';out=MEDIA/(name+'.'+extension)
            with log.open('w') as logs:
                command=[FFMPEG,'-hide_banner','-y','-framerate',f'{fps:.9f}','-i',windows(FRAMES/style/angle/side/'frame_%04d.png'),'-frames:v','201','-fps_mode','passthrough',*options,'-an',windows(out)]
                result=subprocess.run(command,stdout=logs,stderr=logs);assert result.returncode==0,log.read_text()[-5000:]
            print(json.dumps({'encoded':out.name,'bytes':out.stat().st_size}),flush=True)
        manifest['movies'].setdefault(style,{}).setdefault(angle,{})[side]={'lossless':'/media/'+name+'.webm','compatible':'/media/'+name+'.mp4','poster':'/media/'+name+'.png','frames':201,'width':3840,'height':2160,'fps':fps,'duration_s':201/fps,'keyframe_interval':8}
        progress.update(status='encoding',encoded_variants=number+1,elapsed_s=round(time.time()-start,1));publish(ROOT/'work/film_v3_progress.json',progress)
    manifest.update(status='awaiting_verification',elapsed_s=round(time.time()-start,1));publish(ROOT/'work/film_v3_manifest_pending.json',manifest)
    publish(ROOT/'outputs/WB01_Film_V3_Render_Record.json',{**manifest,'frames':records})
    progress['status']='awaiting_verification';publish(ROOT/'work/film_v3_progress.json',progress)
    print(json.dumps(progress),flush=True)

if __name__=='__main__':main()
