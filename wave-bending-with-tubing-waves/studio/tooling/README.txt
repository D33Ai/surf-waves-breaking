Archived production scripts - October 12, 2026

These are the scripts used for the delivered whitewash, films and verification.
They preserve historical absolute paths and assume the original work/ location.
Review and adapt ROOT, SOURCE, OUTPUT and FFMPEG before executing copied scripts.
Do not run them automatically when opening the studio.

build_whitewash.py: Python, NumPy and SciPy; reads native surfaces only.
render_films.py: Python, NumPy, SciPy, Pillow, moderngl and glcontext, plus FFmpeg.
It uses the actual studio GLSL shaders and the existing native mesh buffers.
Rendering ran in Ubuntu-24.04 with:
GALLIUM_DRIVER=d3d12
MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA
LD_LIBRARY_PATH=/usr/lib/wsl/lib
PYTHONPATH=<task root>/work/glpackages
The renderer confirmed D3D12 (NVIDIA GeForce RTX 5070).
Source-frame images were written to <task root>/work/film_frames/left and right.

verify_films.py: Windows Python, Pillow and FFmpeg; decodes every movie frame
to RGB and compares hashes with the original rendered PNGs. Both lossless RGB
WebM films matched all 201 frames exactly. The CRF 12 MP4 copies are lossy.

Keep the original native source unchanged. Rendering is an appearance pass,
not a new SPH computation. Branch directions are fixed by LEFT_RIGHT_CONVENTION.

V2 update: render_films_v2.py reuses render_films.py helpers and emits eight
complete films: two palettes x two angles x two surf branches. The revised
surface shader blends contact whiteness by height, upward-facing orientation
and soft patches, retaining blue rebound/lip detail. No geometry is modified.
verify_films_v2.py checks every decoded RGB frame against the original render
hash and requires all 201 timestamps to be sequential in both file formats.
The studio every-frame player waits for decoded-frame callbacks and adapts pace.
Movie files remain ordinary fixed-angle videos. Free orbit loads matching 3D.

V3: dune scenery is a separate mesh outside the basin. render_films_v3.py uses
the unchanged native surface buffers and the same actual viewer shaders. All
201 states are required in each desert film. verify_films_v3.py checks every
decoded lossless RGB frame and timestamp before publishing the merged desert /
coastal film catalog. The v2 coastal films remain as previously verified.
make_desert_scenery.py is cosmetic only. diagnose_wave_contours.py compares local
native particle slabs and both reconstructions; it is not a physical validation.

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
