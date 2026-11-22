from pathlib import Path
import datetime, hashlib, json, shutil, zipfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs'
STUDIO=OUT/'WB01_Cinematic_Studio'

def save(path,text):
    path.write_text(text,encoding='utf-8')

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

checks=json.loads((OUT/'WB01_Film_Ultra_Verification.json').read_text(encoding='utf-8'))
ui=json.loads((OUT/'WB01_Film_Ultra_UI_Verification.json').read_text(encoding='utf-8'))
assert checks['all_3216_lossless_RGB_frames_match']
assert checks['all_32_movie_files_have_201_sequential_frames']
assert checks['all_201_source_vertex_and_index_buffers_unchanged']
assert ui['every_saved_state_played_in_order'] and ui['all_sixteen_ultra_variants_presented']
assert ui['existing_cinematic_film_verified'] and ui['native_free_orbit_finish_preserved']

notes='''WB01 ULTRA SHINY METALLIC — REVISION 5
Updated October 12, 2026.

Surface finish is separate from Blue palette. Cinematic sheen retains the
previous appearance. Ultra shiny metallic retains the selected Metallic ocean
blue or Hawaii tropical blue spectrum with polished conductor-style shading,
sharp sun highlights and enhanced blue sky/horizon reflections. Reflection
roughness is fixed at 0.025 in this finish; switching back restores the previous
cinematic roughness. The disabled roughness control shows the effective value.
This is an artistic appearance option, not a physical water/metal optics model.
The current reflection sky is analytic; it is not ray tracing of the full scene.

The selected native wave state, scale, coordinates, normals, speed and all
triangles remain unchanged. The separate reflection-normal cache, camera tracks,
native water shadow map and blended cosmetic whitewash are the retained V4
versions. Whitewash keeps its soft blend and blue lip/rebound detail. Native
speed and neutral surface views continue to use original source normals.
No CFD solver was rerun. Surf left stays east/+x; surf right stays west/-x for
the rider facing shore/native -y. Viewing direction never swaps these names.

FILMS AND VERIFICATION
Sixteen additional 4K ultra-finish variants cover two palettes, two angles,
two surf branches and both desert/coastal surroundings. Each renders every
original vertex and triangle in all 201 saved states at 3840 x 2160 with 4x MSAA.
All 3,216 decoded lossless RGB frames matched their original rendered pixels.
The 16 lossless WebM files and 16 compatible MP4 files all contain 201 sequential
states. MP4 compression is lossy. Existing V4 films remain as the cinematic
finish. Browser playback presented states 0 through 200 in order; all 16 ultra
choices retained the selected state. Playback adapts pace to decoding capacity
instead of skipping. Orbit this state in 3D preserves the finish and source time.

INSTALLING THE UPDATE
WB01_Cinematic_Studio_Ultra_Update_V5.zip is an update for the retained V4
studio bundle. Extract it beside the V4 bundle and merge its WB01_Cinematic_Studio
folder into the existing folder. Preserve the existing V4 films, finish-normal
cache, scenery and effects. Restart the local WB01 web server after replacing
server.py, then use Open_Studio.cmd or Open_Studio.ps1. Native water and particle
buffers still come from the separate original native viewer archive/local WSL
run. The update ZIP deliberately excludes these large unchanged assets.

For direct viewing append finish=ultra to the viewer URL. Append explore=1
for native geometry and free orbit. The current local launch URL is
http://127.0.0.1:8786/?environment=desert&palette=hawaii&finish=ultra&angle=elevated&camera=right&time=10.270

The compact reuse ZIP contains setup, current reference code, camera/cache
metadata, reproduction scripts, checks and stills. It excludes large movies,
normal-cache binaries and native CFD data. Source paths in the tooling are
workstation-specific and must be adapted on another computer. The original
38 GB Drive archive upload is separate and has not been monitored here.
'''
save(OUT/'WB01_Ultra_Update_Notes.txt',notes)
save(STUDIO/'README.txt',(STUDIO/'README.txt').read_text(encoding='utf-8')+'\n\n'+notes)
save(OUT/'WB01_Viewer_Update_Notes.txt',(STUDIO/'README.txt').read_text(encoding='utf-8'))

tooling=STUDIO/'tooling'
for name in ['render_films_ultra.py','verify_films_ultra.py','clear_verified_ultra_cache.py','package_ultra_v5.py','add_ultra_finish.py','refine_ultra_finish.py']:
    shutil.copy2(ROOT/'work'/name,tooling/name)
shutil.copy2(ROOT/'work/film_ultra_RGB_hashes.json',tooling/'film_ultra_RGB_hashes.json')
shutil.copytree(ROOT/'work/studio_v4_reference',tooling/'studio_v4_reference',dirs_exist_ok=True)
save(tooling/'README.txt',(tooling/'README.txt').read_text(encoding='utf-8')+'''
V5: ultra shiny metallic finish
render_films_ultra.py reuses the V4 full-geometry renderer and render_films.py
helpers, reads the current actual viewer shaders and sets uUltra=true. It writes
new *_Ultra_4K_r5 files without replacing V4 films. Existing camera tracks,
normal-cache records, scenery and whitewash masks are reused unchanged.
verify_films_ultra.py decodes all 32 new movie files and requires all original
RGB hashes, frame counts and timestamps before merging the ultra choices into
the existing ready catalog. Native vertex/index hashes are checked in every
state. studio_v4_reference/ retains the original application source. add/refine
scripts record the appearance change and are one-time implementation references;
the renderer uses the final studio.js rather than rerunning these patch scripts.
Copied scripts assume their original task work/ location. Adapt ROOT/SOURCE/
FFMPEG and dependencies explicitly before reproduction on another workstation.
''')

names=['WB01_Ultra_Update_Notes.txt','WB01_Film_Ultra_Verification.json',
       'WB01_Film_Ultra_Render_Record.json','WB01_Film_Ultra_UI_Verification.json',
       'WB01_Ultra_Viewer.png','WB01_Ultra_4K.png','WB01_Ultra_Cache_Cleanup.json']
for name in names:
    shutil.copy2(OUT/name,STUDIO/'verification'/name)

reuse=OUT/'WB01_35M_Reuse_Package'
ref=reuse/'cinematic_update_2026-10-12_v5'
ref.mkdir(exist_ok=True)
static=['README.txt','LEFT_RIGHT_CONVENTION.txt','index.html','studio.css','studio.js','film.js',
        'viewer_core.js','server.py','Open_Studio.cmd','Open_Studio.ps1']
for name in static:
    shutil.copy2(STUDIO/name,ref/name)
for name in ['tooling','verification','effects','scenery']:
    shutil.copytree(STUDIO/name,ref/name,dirs_exist_ok=True)
(ref/'finish').mkdir(exist_ok=True)
for name in ['manifest.json','camera_tracks.json']:
    shutil.copy2(STUDIO/'finish'/name,ref/'finish'/name)
shutil.copy2(STUDIO/'media/manifest.json',ref/'FILM_MANIFEST_REFERENCE.json')
save(ref/'REFERENCE_ONLY.txt','Reference code, settings and verification. Large movies, display-normal binaries and native CFD data are separate artifacts.\n')
start=reuse/'START_HERE.txt'
save(start,start.read_text(encoding='utf-8')+'\nLATEST: cinematic_update_2026-10-12_v5/README.txt.\nUltra shiny metallic finish for both blue palettes and all film views; source geometry unchanged.\n')

catalog=json.loads((STUDIO/'media/manifest.json').read_text(encoding='utf-8'))
assert catalog['ultra_status']=='ready'
media=[]
for env in catalog['environments'].values():
    for angles in env['movies'].values():
        for sides in angles.values():
            for base in sides.values():
                for kind in ['lossless','compatible','poster']:
                    media.append(STUDIO/base['ultra'][kind].lstrip('/'))
assert len(media)==48 and len(set(media))==48

def make_zip(destination,files,base,stored=False):
    files=sorted(files)
    needed=sum(p.stat().st_size for p in files)
    assert shutil.disk_usage(OUT).free>needed+512*1024**2,'Insufficient packaging space'
    sums=destination.with_suffix('.SHA256SUMS.txt')
    save(sums,'\n'.join(digest(p)+'  '+p.relative_to(base).as_posix() for p in files)+'\n')
    with zipfile.ZipFile(destination,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as archive:
        for p in files:
            archive.write(p,p.relative_to(base),compress_type=zipfile.ZIP_STORED if stored and p.parent.name=='media' else zipfile.ZIP_DEFLATED)
        archive.write(sums,sums.name)
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
    sha=digest(destination)
    save(destination.with_name(destination.name+'.sha256'),sha+'  '+destination.name+'\n')
    return {'file':destination.name,'bytes':destination.stat().st_size,'files':len(files)+1,'sha256':sha,'crc_pass':True}

report={'revision':'ultra_v5','recorded_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
reuse_files=[p for p in reuse.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='SHA256SUMS.txt']
report['reuse']=make_zip(OUT/'WB01_35M_Reuse_Package.zip',reuse_files,OUT)
print(json.dumps({'reuse':report['reuse']}),flush=True)

delta=[STUDIO/name for name in static]+[STUDIO/'media/manifest.json']+media
delta += [STUDIO/'verification'/name for name in names]
delta += [STUDIO/'tooling'/name for name in ['render_films.py','render_films_ultra.py','verify_films_ultra.py','film_ultra_RGB_hashes.json','README.txt']]
delta += [STUDIO/'finish/manifest.json',STUDIO/'finish/camera_tracks.json']
install=OUT/'INSTALL_ULTRA_UPDATE.txt'
save(install,'This is a V5 update for WB01_Cinematic_Studio_V4.zip. Merge the enclosed WB01_Cinematic_Studio folder into the retained V4 folder, preserving original films, normal cache and native data. Restart the local WB01 web server after replacing server.py. Read WB01_Cinematic_Studio/README.txt for exact reuse and source requirements.\n')
delta.append(install)
report['studio_update']=make_zip(OUT/'WB01_Cinematic_Studio_Ultra_Update_V5.zip',delta,OUT,stored=True)
report['base_v4_bundle_required']=True
save(OUT/'WB01_Ultra_Package_Verification.json',json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
