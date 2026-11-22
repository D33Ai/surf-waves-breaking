# wave_bending_with_tubing_waves native simulation viewer

This is a separate, reusable local viewer. It has no dependency on Deathpeak
geometry or the preserved WB01 R4e results. It displays computed saved water
states only. Until those states exist, it shows the declared domain and any
explicitly supplied reference solids, labeled as prescribed geometry.

The **Play** and **Pause** buttons are separate. Playback uses the actual saved
physical-time gaps and never interpolates particle positions or invents frames.
Loading, validation, and error messages stay in the lower-right corner of the
3D viewport. Pause cancels an incoming frame and keeps the last completed frame.
Seeking or changing mode cancels stale requests; a new read waits for the old
read to settle. The viewer retains no CPU frame cache and only one GPU frame.
An incoming CPU frame may coexist with the previous GPU frame. A frame is
limited to 1.1 GB and reference geometry to 250,000 triangles.

After extraction, use `Open_Extracted_Viewer.cmd` on Windows, or
`python3 serve_review.py` on Ubuntu. These files start a loopback-only server;
they are not invoked by the viewer itself. A `file://` page cannot fetch the
binary data. No external network, packages, or CDN are needed by the browser.

## Integration files

```
index.html, viewer_core.js, viewer.js, gauges.js
case.json
progress.json
native_audit.json                         optional, copied by publisher
geometry/                                optional explicit reference solids
review/manifest.json                      combined published catalog
review/particles/manifest.json, frame_XXXX.bin
review/surface/manifest.json, frame_XXXX.vertices.bin, frame_XXXX.indices.bin
review/surface/surface_XXXX.vtk
gauges/gauge_review.json                  optional verified gauge analysis
```

### case.json

Required for a meaningful view:

```json
{
  "name": "wave_bending_with_tubing_waves SPH candidate",
  "stage": "production",
  "dp_m": 0.04,
  "end_time_s": 13.0,
  "expected_native_frames": 326,
  "region": {"xmin": 0, "xmax": 20, "ymin": -4, "ymax": 4, "zmin": -2, "zmax": 4},
  "particle_counts": {"Fluid": 1234567},
  "generated_boundary": 123456,
  "focus_native": [10, 0, 0.5],
  "focus_distance_m": 8,
  "slice_center_native_y": 0,
  "axis_unit_m": 1,
  "limitations": ["Exploratory water-only SPH; physical validation is pending."]
}
```

The values above demonstrate the schema; **they are not a proposed case or
computed result**. Supply the real domain, counts, duration, and saved cadence.
If `region` is absent, explicit `pool_length_m`, `pool_width_m`,
`offshore_depth_m`, and `domain_top_z_m` can define the reference box. Native
coordinates are metres with z upward. Only the graphics axis order changes to
x,z,-y, a proper rotation that keeps north upward in the top view; physical distances and field values are unchanged. The slice is
centred at `slice_center_native_y`, or the middle of the declared y extent.

### Explicit reference solids

No analytical reef is synthesized from legacy parameters. Supply:

```json
{
  "reference_geometry": {
    "description": "Prescribed bed mesh exported from the case definition; not a water surface.",
    "meshes": [{
      "label": "Bed",
      "vertex_file": "geometry/bed.xyz.bin",
      "vertex_count": 1000,
      "index_file": "geometry/bed.indices.bin",
      "index_count": 5400,
      "color": [0.19, 0.255, 0.28]
    }]
  }
}
```

Reference vertices contain three little-endian float32 native coordinates per
vertex; indices are little-endian uint32 triangles. Counts must match file
lengths. Small meshes may instead contain `positions: [[x,y,z], ...]` (or a
flat xyz array) and `indices: [i,j,k, ...]`. These replace the file/count fields.
Meshes have no implicit transform. Record any approximation in the description.
No supplied mesh means domain outline and axes only.

### progress.json

Compatible with the tracked CFD supervisor: `status`, `stage`,
`simulation_time_s`, `end_time_s`, `frames_saved`, `elapsed_s`, `eta_s`,
`updated_utc`, `solver_complete`, `postprocess_status`, `error`, and `gpu`
(`name`, `utilization_percent`, `memory_used_mib`, `memory_total_mib`). ETA is
shown as a recorded estimate. A completed portable snapshot should set
`solver_complete: true`, `postprocess_status: "ready"`, `status: "review_ready"`.

### Native exports

Use the existing Ubuntu scientific Python and installed native tools. These
commands do not modify solver inputs or BI4 checkpoints:

```
python export_particles.py --run RUN --helper NATIVE_HELPER \
  --case-xml CASE.xml --output VIEWER/review/particles --dp ACTUAL_DP \
  --parts all --interval 0

python export_surface.py --run RUN --case-xml CASE.xml --binary ISOSURFACE \
  --output VIEWER/review/surface --node-spacing CHOSEN_GRID \
  --parts all --interval 0 --start 0 --end ACTUAL_END_TIME

python publish_review.py --project VIEWER
```

Explicit selected native parts are also supported (`--parts 0,100,200`) for either exporter; these indices are authoritative and bypass nominal time bounds. Time-window and cadence selection otherwise allow 0.001 s of adaptive save-time overshoot. The
UI calls these selected saved times; it does not claim a complete particle
history. To show full-window coverage, supply `expected_native_frames` and all
contiguous native parts. `--interval 0` preserves every saved frame, including
adaptive-step endpoint overshoot. Surface export requires successful native
completion. Export native surfaces sequentially with the default two CPU
threads, after checking a representative surface against its native particles.
For an intentionally stopped diagnostic run only, surface export also accepts
`--allow-stopped-review --parts 0,20`. It requires stopped/not-running status,
keeps incomplete-run provenance in both catalogs and viewer notes, and never
updates solver status. This mode cannot request `--parts all`.

Particle browser records are six little-endian float32 values:
`x,y,z,speed,density,kind` (24 bytes). Kind is 0 fluid, 1 fixed, 2 moving,
3 floating, 4 unclassified boundary. Every saved record is retained, including
boundaries and off-camera particles. Float64 coordinate conversion error is
measured and recorded. Native IDs, velocity vectors, and precision remain in
BI4; optional exact dumps retain the helper's full `8+44*N` layout.

Surfaces contain xyz, normal xyz, and interpolated speed (28 bytes per vertex),
plus uint32 indices. IsoSurface reconstructs the native kernel-sum contour on
a full 3D node grid, allowing overhangs. Conversion uses exact vertex merging
and normals only: no smoothing, decimation, heightfield, or artificial wave.
Grid choice and contour threshold can affect thin sheets and cavities. Native
VTK, logs, hashes, source counts, and conversion metadata remain alongside the
browser buffers. The UI separately labels source particles and mesh triangles.

Gauge analysis uses `gauges/gauge_review.json` with
`gauges: [{id,x_m,y_m,time_series:{time_s,zeta_m,zeta_minus_initial_m}}]`.
Every available station is selectable. Native `swlz [m]` is elevation; `swlx`
must never be treated as elevation. Elevation is distinct from crest-to-trough
wave height. The optional native audit uses `screening_pass`, `frames`,
`max_reviewed_speed_m_s`, `excluded_fraction`, and `screening_limits`; failed
screening is displayed explicitly and is never presented as physical validation.

### Particle / reconstructed-surface diagnostic stills

After exporting the same native part to both formats, use the existing Ubuntu
scientific Python (NumPy, VTK, SciPy, Matplotlib):

```
python compare_review.py --particles VIEWER/review/particles/frame_XXXX.bin \
  --surface VIEWER/review/surface/surface_XXXX.vtk \
  --case CASE_DIRECTORY/case_manifest.json \
  --out VIEWER/review/comparison_XXXX --time SAVED_TIME
```

`--out` is a new directory, not a PNG filename. It receives `sections.png`,
`plan_contours.png`, `comparison.json`, and a short README. Existing nonempty
comparison directories are preserved. Adjacent exporter catalogs check the
part, time, counts, and particle hash when available; missing identity evidence
is disclosed. The case and surface hashes are recorded too.

The particle file is memory-mapped and scanned in 250,000-record chunks. Every
fluid point inside each section's one-dp-thick slab and declared along-section
extent is plotted without ID thinning. Native speed and density are retained
in the scan. VTK contours are exact plane intersections of the saved 3D mesh;
there is no smoothing, decimation, invented wave, or heightfield conversion.
Surface loading needs VTK memory: an explicit 1 GiB file cap and available-RAM
preflight apply. The default retained limit is two million points per section;
exceeding it fails explicitly instead of thinning the data. Run sequentially
after simulation, with two VTK threads.

Default sections are x=0 along native y=-15..55 m and west/east cuts through
the actual `west_45_crest` / `east_45_crest` gauges, directed from each matching
inshore station toward its offshore station, with along limits -20..30 m.
Missing gauge pairs use explicitly labeled x=-25/+25 fallback sections.
For another case, supply `review_sections` in the case manifest:

```json
{"review_sections":[{"name":"Section label","origin_xy_m":[0,0],
  "direction_xy":[0,1],"along_min_m":-15,"along_max_m":55,
  "basis":"Purpose and orientation of this declared section"}]}
```

`comparison.json` separates particle counts/elevations, mesh contour extents,
and contour-to-particle support distances. Distances above two dp are a
geometric attention heuristic only. Maximum particle elevation may be spray;
neither that value nor these plots certify wave height, a barrel, overhang
topology, convergence, or physical validation. Horizontal stills show exact
mesh cuts at SWL, SWL+0.5, +1.0, and +1.5 m.

## Checks

Run `node --test tests/viewer_core.test.js` and
`python tests/export_format_test.py` and `python tests/compare_review_test.py`.
The last test uses the existing scientific stack for a tiny synthetic VTK and
full CLI check, skipping that one test when those libraries are unavailable.
These check cancellation races, single
read concurrency, saved-time playback, truthful temporal coverage, local paths,
data sizes, every UI hook, separate Play/Pause, corner-only loading, particle
fields, and 13-second adaptive checkpoint selection. Browser/WebGL controls
still need a real rendered check after the parent workflow starts a server.
