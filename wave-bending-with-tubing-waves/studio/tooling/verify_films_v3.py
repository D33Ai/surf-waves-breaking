from pathlib import Path
import subprocess,json,hashlib,time
ROOT=Path(__file__).resolve().parents[1]
STUDIO=ROOT/'outputs/WB01_Cinematic_Studio'
FFMPEG=Path('C:/Users/moore/Documents/Codex/2026-09-05/x20-i-m-going-to-send/work/lib/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe')
start=time.time();hashes=json.loads((ROOT/'work/film_v3_RGB_hashes.json').read_text(encoding='utf-8'));manifest=json.loads((ROOT/'work/film_v3_manifest_pending.json').read_text(encoding='utf-8'))
report={'revision':'desert_v3','native_states':201,'resolution':[3840,2160],'geometry_thinning':False,'variants':{}}
for style,angles in manifest['movies'].items():
    for angle,sides in angles.items():
        for side,clip in sides.items():
            key='_'.join((style,angle,side));expected=hashes[key];assert len(expected)==201
            checks={}
            for kind in ['lossless','compatible']:
                file=STUDIO/clip[kind].lstrip('/')
                command=[str(FFMPEG),'-hide_banner','-threads','4','-i',str(file),'-map','0:v:0','-pix_fmt','rgb24','-fps_mode','passthrough','-f','framemd5','-']
                result=subprocess.run(command,capture_output=True,text=True);assert result.returncode==0,result.stderr[-4000:]
                records=[line.split(',') for line in result.stdout.splitlines() if line and not line.startswith('#')]
                assert len(records)==201,(key,kind,len(records))
                assert all(int(line[4])==3840*2160*3 for line in records)
                pts=[int(line[2]) for line in records];assert pts==list(range(201)),(key,kind,pts[:10],pts[-10:])
                actual=[line[-1].strip() for line in records];matched=sum(a==b for a,b in zip(actual,expected))
                if kind=='lossless':assert actual==expected,(key,matched)
                with file.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
                checks[kind]={'decoded_frames':201,'all_frame_timestamps_sequential':True,'decoded_dimensions':[3840,2160],'pixel_identical_frames':matched,'bytes':file.stat().st_size,'sha256':sha}
                print(json.dumps({'checked':key,'format':kind,'frames':201,'pixel_identical':matched,'elapsed_s':round(time.time()-start,1)}),flush=True)
            report['variants'][key]=checks
assert len(report['variants'])==8
report.update(all_1608_lossless_RGB_frames_match=True,all_16_movie_files_have_201_sequential_frames=True,elapsed_s=round(time.time()-start,1))
output=ROOT/'outputs/WB01_Film_V3_Verification.json';output.write_text(json.dumps(report,indent=2),encoding='utf-8')
manifest.update(status='ready',lossless_verification='All 201 decoded RGB frames match the original renders exactly for all eight variants. Both formats have sequential timestamps for every saved state.')
coast=json.loads((ROOT/'work/coastal_v2_manifest.json').read_text(encoding='utf-8'))
manifest['environments']={'desert':{'label':'Arabian sand dunes','movies':manifest['movies']},'coast':{'label':'Coastal backdrop','movies':coast['movies'],'verification':'WB01_Film_V2_Verification.json'}}
manifest['default_environment']='desert'
tmp=STUDIO/'media/manifest.tmp';tmp.write_text(json.dumps(manifest,indent=2),encoding='utf-8');tmp.replace(STUDIO/'media/manifest.json')
record=ROOT/'outputs/WB01_Film_V3_Render_Record.json';data=json.loads(record.read_text(encoding='utf-8'));data['status']='complete';data['lossless_verification']=manifest['lossless_verification'];record.write_text(json.dumps(data,indent=2),encoding='utf-8')
print(json.dumps({'status':'ready','variants':8,'frames_per_variant':201,'lossless_pixel_match':True,'elapsed_s':report['elapsed_s']}),flush=True)
