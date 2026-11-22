from pathlib import Path
import subprocess,json,hashlib,time
ROOT=Path(__file__).resolve().parents[1];STUDIO=ROOT/'outputs/WB01_Cinematic_Studio'
FFMPEG=Path('C:/Users/moore/Documents/Codex/2026-09-05/x20-i-m-going-to-send/work/lib/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe')
start=time.time();hashes=json.loads((ROOT/'work/film_ultra_RGB_hashes.json').read_text(encoding='utf-8'));manifest=json.loads((ROOT/'work/film_ultra_manifest_pending.json').read_text(encoding='utf-8'))
report={'revision':'ultra_v5','native_states':201,'resolution':[3840,2160],'geometry_thinning':False,'variants':{}}
for environment,env in manifest['environments'].items():
    for style,angles in env['movies'].items():
        for angle,sides in angles.items():
            for side,clip in sides.items():
                key='_'.join((environment,style,angle,side));expected=hashes[key];assert len(expected)==201;checks={}
                for kind in ['lossless','compatible']:
                    file=STUDIO/clip[kind].lstrip('/')
                    cmd=[str(FFMPEG),'-hide_banner','-threads','4','-i',str(file),'-map','0:v:0','-pix_fmt','rgb24','-fps_mode','passthrough','-f','framemd5','-']
                    r=subprocess.run(cmd,capture_output=True,text=True);assert r.returncode==0,r.stderr[-4000:]
                    lines=[line.split(',') for line in r.stdout.splitlines() if line and not line.startswith('#')]
                    assert len(lines)==201 and all(int(line[4])==3840*2160*3 for line in lines)
                    assert [int(line[2]) for line in lines]==list(range(201)),(key,kind)
                    actual=[line[-1].strip() for line in lines];matched=sum(a==b for a,b in zip(actual,expected))
                    if kind=='lossless':assert actual==expected,(key,matched)
                    with file.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
                    checks[kind]={'decoded_frames':201,'all_frame_timestamps_sequential':True,'decoded_dimensions':[3840,2160],'pixel_identical_frames':matched,'bytes':file.stat().st_size,'sha256':sha}
                    print(json.dumps({'checked':key,'format':kind,'frames':201,'pixel_identical':matched,'elapsed_s':round(time.time()-start,1)}),flush=True)
                report['variants'][key]=checks
assert len(report['variants'])==16
record_path=ROOT/'outputs/WB01_Film_Ultra_Render_Record.json';record=json.loads(record_path.read_text(encoding='utf-8'))
assert [f['part'] for f in record['frames']]==list(range(201)) and all(f['source_buffer_hashes_unchanged'] for f in record['frames'])
report.update(all_3216_lossless_RGB_frames_match=True,all_32_movie_files_have_201_sequential_frames=True,all_201_source_vertex_and_index_buffers_unchanged=True,elapsed_s=round(time.time()-start,1))
(ROOT/'outputs/WB01_Film_Ultra_Verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
manifest.update(status='ready',lossless_verification='All 3216 decoded RGB frames match their original renders exactly; all 32 files contain every saved state with sequential timestamps.')
catalog=json.loads((STUDIO/'media/manifest.json').read_text(encoding='utf-8'))
assert catalog['revision']=='barrel_v4' and catalog['status']=='ready'
for environment,env in manifest['environments'].items():
    for style,angles in env['movies'].items():
        for angle,sides in angles.items():
            for side,clip in sides.items():
                catalog['environments'][environment]['movies'][style][angle][side]['ultra']=clip
catalog['movies']=catalog['environments']['desert']['movies']
catalog.update(ultra_status='ready',ultra_revision='ultra_v5',surface_finishes={'cinematic':'Cinematic sheen','ultra':'Ultra shiny metallic'},ultra_verification=manifest['lossless_verification'])
tmp=STUDIO/'media/manifest.tmp';tmp.write_text(json.dumps(catalog,indent=2),encoding='utf-8');tmp.replace(STUDIO/'media/manifest.json')
record.update(status='complete',lossless_verification=manifest['lossless_verification']);record_path.write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps({'status':'ready','variants':16,'frames_per_variant':201,'lossless_pixel_match':True,'elapsed_s':report['elapsed_s']}),flush=True)
