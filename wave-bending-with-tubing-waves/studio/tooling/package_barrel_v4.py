from pathlib import Path
import datetime, hashlib, json, shutil, zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs'
STUDIO = OUT / 'WB01_Cinematic_Studio'

def save(path, text):
    path.write_text(text, encoding='utf-8')

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

checks = json.loads((OUT / 'WB01_Film_V4_Verification.json').read_text(encoding='utf-8'))
ui = json.loads((OUT / 'WB01_Film_V4_UI_Verification.json').read_text(encoding='utf-8'))
assert checks['all_3216_lossless_RGB_frames_match']
assert checks['all_32_movie_files_have_201_sequential_frames']
assert checks['all_201_source_vertex_and_index_buffers_unchanged']
assert ui['every_saved_state_played_in_order']
assert ui['all_sixteen_variants_presented']
assert ui['native_free_orbit_verified']

notes = (OUT / 'WB01_Barrel_Update_Notes.txt').read_text(encoding='utf-8')
notes += '''
DELIVERY VERIFICATION
All 3,216 decoded lossless RGB frames matched the rendered pixels exactly.
All 32 movie files contain 201 sequential saved states at 3840 x 2160.
Source vertex and triangle buffers matched their pre-render hashes in every
state. Browser playback presented states 0 through 200 in order, and all 16
environment/palette/angle/branch choices loaded at the retained state.

LAUNCH AND REUSE
Open_Studio.cmd or Open_Studio.ps1 starts the read-only loopback viewer.
The original local WSL source viewer provides native water and particle data.
The V4 studio ZIP contains current V4 movies, all 201 reflection-normal cache
files, scenery, effects, camera tracks, source code and verification. Historical
wide films remain in the local studio and previous V3 ZIP; they are excluded
from the V4 bundle. The compact reuse ZIP has no native simulation, large
normal-cache files or movies. Tooling includes the scripts and exact shaders
used for this revision. See tooling/README.txt before reproducing the films.
The separate original 38 GB Drive archive upload has not been monitored here.
'''
save(STUDIO / 'README.txt', notes)
save(OUT / 'WB01_Viewer_Update_Notes.txt', notes)

tooling = STUDIO / 'tooling'
tooling.mkdir(exist_ok=True)
for name in [
    'prepare_barrel_finish.py', 'prepare_finish_all.py', 'verify_barrel_finish.py',
    'render_films_v4.py', 'verify_films_v4.py', 'package_barrel_v4.py',
    'clear_verified_v4_cache.py', 'v4_surfaceVS.glsl', 'v4_surfaceFS.glsl',
    'v4_shadow_helpers.js',
]:
    shutil.copy2(ROOT / 'work' / name, tooling / name)
shutil.copy2(ROOT / 'work/film_v4_RGB_hashes.json', tooling / 'film_v4_RGB_hashes.json')
shutil.copytree(ROOT / 'work/studio_v3_reference', tooling / 'studio_v3_reference', dirs_exist_ok=True)
tooling_notes = (tooling / 'README.txt').read_text(encoding='utf-8')
if 'V4: barrel presentation' not in tooling_notes:
    tooling_notes += '''
V4: barrel presentation
prepare_finish_all.py imports prepare_barrel_finish.py and writes a separate
float16 shading-normal cache and all 201 camera tracks. It uses two CPU workers
and preserves source positions, normals, speed and triangle buffers. Cache
preparation took about 4.6 minutes on the retained workstation. A new computer
must have the full native surface archive and adjust original workspace paths.
verify_barrel_finish.py checks finite normal records, capped adjustments,
fixed branch convention and the retained state-158 source baseline.

render_films_v4.py imports render_films.py and uses the actual studio shaders.
It renders all 201 original meshes into 16 views with 4x MSAA, an 8192-pixel
water shadow map, both environments and both palettes. The WSL environment
listed above uses the RTX 5070. It then encodes lossless VP9 RGB WebM and CRF12
compatible MP4. film_v4_RGB_hashes.json records every original RGB image hash.
verify_films_v4.py decodes all movie frames, checks dimensions and timestamps,
requires every lossless frame to match, then publishes the ready catalog.
Browser UI verification is recorded separately. Intermediate PNG images are
removed only after the lossless movies have passed complete pixel validation.
The full source meshes, final films and verification are retained.

Copied scripts are production references and retain original path assumptions.
Run them from the original task work/ directory or adapt ROOT and dependencies
explicitly; do not execute them automatically when opening the viewer. The
normal preparation, GPU rendering and packaging are separate steps. No solver
is started by these tools. studio_v3_reference/ preserves the old viewer code.
'''
save(tooling / 'README.txt', tooling_notes)

verification = STUDIO / 'verification'
verification.mkdir(exist_ok=True)
for name in [
    'WB01_Barrel_Finish_Verification.json', 'WB01_Barrel_Finish_Record.json',
    'WB01_Barrel_Update_Notes.txt', 'WB01_Film_V4_Verification.json',
    'WB01_Film_V4_Render_Record.json', 'WB01_Film_V4_UI_Verification.json',
    'WB01_Barrel_Viewer.png', 'WB01_Barrel_4K.png', 'WB01_Render_V4_Cache_Cleanup.json',
]:
    shutil.copy2(OUT / name, verification / name)

reuse = OUT / 'WB01_35M_Reuse_Package'
reference = reuse / 'cinematic_update_2026-10-12_v4'
reference.mkdir(exist_ok=True)
for name in [
    'README.txt', 'LEFT_RIGHT_CONVENTION.txt', 'index.html', 'studio.css',
    'studio.js', 'film.js', 'viewer_core.js', 'server.py',
    'Open_Studio.cmd', 'Open_Studio.ps1',
]:
    shutil.copy2(STUDIO / name, reference / name)
for name in ['tooling', 'verification', 'effects', 'scenery']:
    shutil.copytree(STUDIO / name, reference / name, dirs_exist_ok=True)
(reference / 'finish').mkdir(exist_ok=True)
for name in ['manifest.json', 'camera_tracks.json']:
    shutil.copy2(STUDIO / 'finish' / name, reference / 'finish' / name)
shutil.copy2(STUDIO / 'media/manifest.json', reference / 'FILM_MANIFEST_REFERENCE.json')
save(reference / 'REFERENCE_ONLY.txt',
     'Reference code, camera tracks, cache metadata, scenery, effects and verification. '
     'Large movies, display-normal binaries and native water/particle buffers are separate.\n')
start = reuse / 'START_HERE.txt'
text = start.read_text(encoding='utf-8')
if 'LATEST: cinematic_update_2026-10-12_v4' not in text:
    save(start, text + '\nLATEST: cinematic_update_2026-10-12_v4/README.txt.\n'
         'Close barrel camera, real lip shadows, graded blues and filtered shading normals.\n'
         'All 201 native states and source geometry preserved; all 16 lossless films verified.\n')

manifest = json.loads((STUDIO / 'media/manifest.json').read_text(encoding='utf-8'))
assert manifest['status'] == 'ready' and manifest['revision'] == 'barrel_v4'
current_media = {'media/manifest.json'}
for environment in manifest['environments'].values():
    for angles in environment['movies'].values():
        for sides in angles.values():
            for movie in sides.values():
                for kind in ['lossless', 'compatible', 'poster']:
                    current_media.add(movie[kind].lstrip('/'))
assert len(current_media) == 49

def files_in(folder, current_only=False):
    files = []
    for path in folder.rglob('*'):
        if not path.is_file() or '__pycache__' in path.parts:
            continue
        rel = path.relative_to(folder).as_posix()
        if rel == 'SHA256SUMS.txt' or rel.startswith('SHA256SUMS_V4'):
            continue
        if current_only and rel.startswith('media/') and rel not in current_media:
            continue
        files.append(path)
    return sorted(files)

def package(folder, destination, current_only=False):
    files = files_in(folder, current_only)
    needed = sum(p.stat().st_size for p in files)
    assert shutil.disk_usage(OUT).free > needed + 512 * 1024**2, 'Insufficient packaging space'
    sums = folder / ('SHA256SUMS_V4.txt' if current_only else 'SHA256SUMS.txt')
    save(sums, '\n'.join(digest(p) + '  ' + p.relative_to(folder).as_posix() for p in files) + '\n')
    files.append(sums)
    with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED,
                         compresslevel=6, allowZip64=True) as archive:
        for path in files:
            rel = path.relative_to(folder)
            compression = zipfile.ZIP_STORED if current_only and rel.parts[0] == 'media' else zipfile.ZIP_DEFLATED
            archive.write(path, path.relative_to(OUT), compress_type=compression)
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
    sha = digest(destination)
    save(destination.with_name(destination.name + '.sha256'), sha + '  ' + destination.name + '\n')
    return {'file': destination.name, 'files': len(files), 'bytes': destination.stat().st_size,
            'sha256': sha, 'crc_pass': True, 'current_v4_media_only': current_only}

report = {'revision': 'barrel_v4', 'recorded_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
report['reuse'] = package(reuse, OUT / 'WB01_35M_Reuse_Package.zip')
print(json.dumps({'reuse': report['reuse']}), flush=True)
report['studio'] = package(STUDIO, OUT / 'WB01_Cinematic_Studio_V4.zip', current_only=True)
save(OUT / 'WB01_Viewer_Package_V4_Verification.json', json.dumps(report, indent=2))
print(json.dumps(report), flush=True)
