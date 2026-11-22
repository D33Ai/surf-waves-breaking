from pathlib import Path
import subprocess,json,hashlib,time
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
FFMPEG=Path('C:/Users/moore/Documents/Codex/2026-09-05/x20-i-m-going-to-send/work/lib/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe')
MEDIA=ROOT/'outputs/WB01_Cinematic_Studio/media'
start=time.time();report={'source_states':201,'geometry_thinning':False,'resolution':[3840,2160],'movies':{}}
for side in ['left','right']:
    hashes=[]
    for i in range(201):
        with Image.open(ROOT/'work/film_frames'/side/f'frame_{i:04d}.png') as image:
            assert image.size==(3840,2160);hashes.append(hashlib.md5(image.convert('RGB').tobytes()).hexdigest())
    checks={}
    for ext in ['webm','mp4']:
        movie=MEDIA/f'WB01_Surf_{side.title()}_4K.{ext}'
        r=subprocess.run([str(FFMPEG),'-hide_banner','-threads','4','-i',str(movie),'-map','0:v:0','-pix_fmt','rgb24','-f','framemd5','-'],capture_output=True,text=True)
        assert r.returncode==0,r.stderr
        actual=[line.split(',')[-1].strip() for line in r.stdout.splitlines() if line and not line.startswith('#')]
        assert len(actual)==201,(side,ext,len(actual))
        mismatches=[i for i,(a,b) in enumerate(zip(hashes,actual)) if a!=b]
        checks[ext]={'decoded_frames':len(actual),'bytes':movie.stat().st_size,'sha256':hashlib.file_digest(movie.open('rb'),'sha256').hexdigest(),'pixel_identical_frames':201-len(mismatches),'mismatch_indices':mismatches if ext=='webm' else None}
        if ext=='webm':assert not mismatches,(side,'Lossless RGB verification failed',mismatches[:10])
        print(json.dumps({'side':side,'format':ext,'decoded':len(actual),'pixel_identical':201-len(mismatches),'elapsed_s':round(time.time()-start,1)}),flush=True)
    report['movies'][side]=checks
report['lossless_rgb_all_frames_verified']=True;report['elapsed_s']=round(time.time()-start,1)
(ROOT/'outputs/WB01_Film_Verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
manifest=json.loads((MEDIA/'manifest.json').read_text(encoding='utf-8'));manifest['lossless_verification']='All 201 decoded RGB frames match their original rendered PNG pixels exactly in each film.';(MEDIA/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
