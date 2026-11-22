SLABLAB / DEATHPEAK + WEDGE / HIFI v4

Open SlabLab_DeathPeak_Wedge_v4_HiFi.html in a full WebGL 2 browser.
The standalone HTML contains its renderer, both numerical wave replays, and all
visual effects. There is no installation, build step, CDN or required asset fetch.
An attachment/document preview may not execute the application.

GRAPHICS
The Graphics button opens the new rendering controls.
Balanced: 49,059 surface vertices; 16,000 secondary-particle slots.
High: 144,231 surface vertices; 48,000 secondary-particle slots.
Ultra: 299,863 surface vertices; 96,000 secondary-particle slots.
High is the initial desktop tier; Balanced is the initial small-screen/touch tier.
Density changes the submitted render-particle budget. Source masks, lifetimes and
occlusion determine which particles are visible. These counts are NOT a count of
physical fluid particles.

Use "Reconstructed water surface" for shaded water, foam and spray. Switch to
"Surface particle study" to inspect sample points on the reconstructed sheet;
this is not a volumetric SPH particle cloud. Wet-reflection and microdetail sliders
adjust lighting/shading without altering the wave geometry or measured heights.
Use Balanced or lower the particle density when playback is too slow on your device.

WAVE CONTROLS
DeathPeak and Wedge Left Chip-In retain their v3 embedded replays and instant
switching. Wedge begins playing its chip-in stage on selection. Mushy Whitewash,
Overturn and Barrel pause at their respective saved bookmarks. Drag to orbit,
scroll/pinch to zoom. The numerical-field-only checkbox in Tune disables the
folded lip and cosmetic particles. Height and speed diagnostics also suppress
cosmetic particle emission.

MODEL BOUNDARY
The numerical kernel, bathymetry/recipe source, both metadata blocks and both
packed replays are unchanged from the supplied v3 file (hashes checked).
No new SPH/VOF simulation, grid refinement, CFD validation or surfability validation
was performed. Foam sprites and short ballistic droplet trajectories are secondary
visual reconstruction, driven by the current render surface and local field.
The static architectural/sky reflection probe is not dynamic ray tracing of the
wave. Procedural foam advection and micro-normals improve appearance, not numerical
accuracy. The original measured central wave heights remain 5.96 ft (DeathPeak)
and 5.35 ft (Wedge); the requested 6.0/5.5 ft labels remain design targets.

TESTING
Chromium with real WebGL 2 rendering through Mesa software rasterization, desktop
1440x1000 and mobile viewport 390x844. Quality controls, six back-and-forth preset
switches, phase bookmarks, playback, particle density/toggle, reflection/detail
sliders, surface-point view, raw/mesh/bathymetry toggles, no particles in still water,
and deterministic particle rendering after rewind were checked. No captured
JavaScript/shader errors or GL errors. A final mobile CSS check confirmed no
horizontal overflow, separated hero stats/bank indicators, and non-intercepting
toasts. Mobile testing was viewport emulation, not a physical phone. Frame rate
on a specific device is not guaranteed. Local solver re-simulation was not rerun
as part of this render-only upgrade; its numerical source is unchanged.

See verification.json for the recorded checks and provenance.json for component hashes.
