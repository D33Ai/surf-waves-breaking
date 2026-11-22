WB01 BARREL PRESENTATION — REVISION 4
October 12, 2026

The new presentation makes the wave fill more of the view and separates the
barrel opening from the illuminated lip using a deeper blue colour range.

Barrel face: approximately 11 m from the target, with a 1.15 m nominal eye.
Close oblique: approximately 14 m away, with a 2.2 m nominal eye. The eye is
raised when nearby native surface samples require clearance. Camera targets
follow the outboard underside of the actual saved surface and are gently eased.
They are viewing cues, not validated surfer paths or measurements of surfability.
Surf left stays east/+x, and surf right stays west/-x for a rider facing shore/-y.

The cinematic blue spectrum follows illumination, surface orientation, elevation
and actual sun occlusion. Navy and cobalt show shaded folds; brighter blues and
turquoise show the illuminated face and lip. The separate native-speed view
continues to show the recorded speed field.

Barrel shadows come from the full native surface, rendered into an 8192 x 8192
depth map on the retained workstation. No dark cavity or wave geometry is
invented. Soft depth comparisons and a bias suppress fine shadow-map artifacts;
these are rendering approximations, not a new optical or two-phase CFD model.

Clean reflections filter only shading normals over existing connected edges.
The edge radius is 0.26 m, the initial feature-angle threshold is 35 degrees,
and two averaging passes are limited to a final 15-degree normal adjustment.
The additional display normals use float16 storage. Native coordinates, native
normals, speed and every triangle stay in their original buffers. The checkbox
can restore original normals. Contour bumps and native splash geometry remain.

The previous blended cosmetic impact-whitewash mask remains. It preserves blue
lip and rebound details; this single-phase run has no simulated air or foam field.
Arabian sand dunes and the coastal backdrop remain selectable, as do Metallic
ocean blue and Hawaii tropical blue.

Sixteen new 4K film variants cover two environments x two palettes x two angles
x two surf branches. Every variant requires all 201 native states, full source
vertices and triangles, and four-sample antialiasing. Lossless RGB files are
checked against their original renders; compatible MP4s preserve every state but
use lossy compression. Every-frame playback adapts pace rather than skipping.
Orbit this state in 3D loads the same source state and matching camera profile.

The source run, reef and water shape are unchanged. No solver was rerun, no
surface positions were smoothed, and the wave was not scaled up. Original wide
films remain as separate historical files. The current V4 studio zip contains
the current films, scenery, reflection-normal cache, viewer and verification.
Native water/particle buffers remain in the original source viewer archive.

The compact Drive reuse package contains setup, reference code, camera tracks,
normal-cache metadata and verification rather than the large normal cache or
movie files. The supplied tooling can regenerate the cache from the retained
native viewer meshes. Original workstation paths must be adjusted on another PC.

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


WB01 ULTRA SHINY METALLIC — REVISION 5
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
