# wave_bending_with_tubing_waves Beach R1

Separate full-scale wave_bending_with_tubing_waves SPH candidate, 2 October 2026.

The requested event is approximately 13 seconds, showing two peeling waves and their overturning lips. The retained R4e OpenFOAM case remains the baseline; this new simulation is a water-only GPU SPH approximation, with a different effective wave generator. Matching a reference illustration is a design objective, not validation.

## Geometry changes

- Move the nominal reef offset from 14 to 18 metres and reduce point taper from 0.18 to 0.10. The breaking ledge shifts roughly 4–4.7 metres seaward.
- Replace the rigid wet peninsula edge with a continuous 1:8 beach passing through still water level and rising to an emerged crest.
- Add 25 graded momentum damping zones behind the breaking corridor. Sampled minimum active-damping clearance from the nominal reef crest is 14.71 metres. This is a numerical absorber, not resolved porous beach physics.
- Keep the full basin and physical dimensions; no mirrored half-pool or geometric/time scaling.

## Wave generation

37 recessed translating hydraulic pistons retain the source push/refill pulse shapes and reference displaced volumes. Timing and direction revisions are recorded below. They are a water-side forcing approximation, not a simulation of pneumatic machinery. Channels 34–36 are narrower to avoid intersections; their stroke/velocity accounts for their actual width. The added 7 m chambers alter emitted-wave response, so actual saved fields must be reviewed.

## Initial pilot finding and repair

The first 25 cm pilot was stopped at a saved time of 2.3 s after numerical screening failed. Native tracking established that particles initially very close to oblique piston corners crossed behind moving pistons, then accelerated and fell below the chamber floor. Piston motion itself matched the prescribed files.

The repaired initializer applies half-spacing water-centre clearance in the chambers. An isolated test of the optional native no-penetration correction produced unphysical initial accelerations over the oblique bed and was stopped; that option is disabled. All attempts and their saved frames remain preserved.

The clearance-only mDBC test also failed in the initially calm, one-layer beach shallows. The native DBC boundary formulation completed the full 13 seconds with zero particle exclusions and passed the sampled numerical screen (maximum sampled speed 10.896 m/s). DBC is the current formulation; it has a numerical wall-gap limitation, which reduces with finer spacing. No global removal of shallow beach water was applied.

## Second reef candidate

The completed first geometry pilot showed a real east-side amplitude deficit developing between 20 and 30 m alongshore. At 30 m the crest-gauge maxima were approximately 1.444 m west and 0.692 m east; these are elevations, not crest-to-trough wave heights. The nose section was a broad hump without a convincing supported overturning lip.

The second controlled pilot changes only the reef profile: depth 1.0 m at the nose tapering to 0.8 m along the arms, with a 1:4 offshore face. It retains the 18 m offset, the original driver timing/volume, and the same sloping damped beach. It completed 13 seconds with zero exclusions and a maximum sampled speed of 9.911 m/s. Nose and west-arm steepening improved, but east crest elevation still fell from 1.661 m at station20 to 0.645 m at station30. Native plan views show its strongest east lobe heading toward the beach, inside the intended reef route.

Reviewed nose sections show sloped run-up and spreading without a vertical peninsula-face jet. The 2 m beach-gauge peak fell about 18% from the first reef pilot to 0.949 m. Attenuation is not monotonic everywhere; no reflection coefficient or enclosed barrel has been established.

## Eastern timing experiment

The third controlled pilot retains Reef2 and all amplitudes, strokes, pulse durations and aiming directions. It removes only the inherited eastern delay bump: bays20–37 fire at 0.18*(bay-19) seconds; centre and west are unchanged. Maximum advance is 0.475 s. This preserves each full-cycle push/refill volume but changes instantaneous refill displacement at the 13 s cutoff. It tests a plausible steering cause; it is not a predicted barrel fix.

The completed timing pilot raised east30 crest elevation by 15.2% and east45 by 19.4%, while west30 stayed essentially unchanged. Its east30 wave remained low and rounded, so a separate direction pilot follows. Bays29–37 rotate eastward by 2, 4, 6, 8, 10, 12, 12, 10 and 8 degrees, keeping their centres, apertures, strokes and timing fixed. Exact swept-piston and channel checks pass at both spacings, all mouths remain inside the basin, and minimum chamber separation is 0.388 m. The altered wave response requires native review.

The direction pilot completed 13.000205 s with zero exclusions, finite sampled fields and maximum sampled speed 10.2685 m/s. Direction-only gains were modest: east30 crest 0.755255 m (+1.57% over timing-only), east45 0.557600 m (+3.02%), and west30 1.377280 m (−0.10%). It did not materially correct the east trajectory or demonstrate two long barrels.

The fine run proceeds as the requested exploratory resolution experiment using this best stable candidate, with that limitation recorded before launch. Ten-centimetre spacing improves the 1 m ledge from roughly four to ten particle spacings and reduces the DBC/kernel scale. This is a diagnostic reason to refine, not evidence that the east deficit will disappear. The native `production_gate.json` records the exact case hashes, comparison, rationale and remaining limitations.

## Candidate resolution and review

- Pilot: 25 cm, approximately 3 million total particles, saved every 0.1 s.
- Prepared fine direction candidate: 10 cm, 35,143,586 total particles and 26,705,290 water particles, saved every 0.065 s (201 states through 13 s). This cadence lowers output storage without changing the solver's adaptive time-step controls.
- Water surface: full 3D SPH reconstruction from every fluid particle, 1.2 times the native spacing, no smoothing; retains overhangs.
- Particle view: every native record at selected saved times. Temporal selection is documented; native checkpoints retain all saved states and original precision.
- Viewer has separate Play/Pause controls, frame/time selection, water/particle modes, camera presets and corner loading status.
- Water-only SPH cannot resolve trapped-air compression, bubbles, spray or lip sheets below several particle spacings. Numerical screening and attractive rendering do not establish physical validation or convergence.
- The 13 s window covers the nose and early/middle arms; the full far-wing event and reflected return may occur later.

The completion hook checks native completion and frame sequence, samples complete particle fields, reconstructs the surface sequence, exports particle views and gauge histories, and creates a portable review ZIP. All original native results remain in Ubuntu. The review ZIP is explicitly not a complete raw-data backup.

## Resource scope

Use the RTX 5070 for this SPH run, preserving the unrelated WEDGE CPU simulation. Fine launch checks fresh GPU headroom, particle-scaled RAM and actual Windows backing-disk capacity. Approximately 311 GB of native checkpoints are expected before derived exports. Completion does not automatically duplicate all native data into another large archive.

Measured first-pilot review storage is 5.99 GB. Fine-run preflight reserves the estimated native output plus 125 GiB for derived surfaces, selected full-particle frames and a review ZIP, plus another 25 GiB of free space. Exporters also check actual Windows backing-drive space.

Derived views are estimated near 65 GB and the compressed review ZIP near 35 GB. The ZIP includes exact motion tables, case definitions, gauges, native surface files, browser data and reproducibility scripts. All 201 original BI4 states remain in Ubuntu; do not delete the native project if those are needed.

## Native source references

The installed DualSPHysics 5.4 parser and GPU source were inspected for position-file motion, damping zones, mDBC free-slip normals and the no-penetration implementation. Solver SHA256: 81fc3f97af14d94410c2d69b13189e67eeb8dd4b1146ace67542d001f046c5f8.

Primary documentation: https://dual.sphysics.org/faq/ and https://github.com/DualSPHysics/DualSPHysics/wiki/7.-Testcases .

## Fine run completion and surface repair

The fine case completed 13.000064 seconds with all 201 saved states and zero particle exclusions. It passed the sampled numerical screen. The original native full-domain surface reconstruction omitted a northeast wedge even though its full CFD particle field was intact. The browser was displaying that defective native mesh faithfully.

All 201 surfaces have now been reconstructed with two aligned native output grids, each reading every fluid particle at the same 0.12 m spacing and Kcorr=0.5. Only exactly coincident vertices were merged. There was no CFD rerun, bathymetry change, smoothing, synthetic water filling or particle editing. The repaired viewer retains the full 20 selected particle fields and Play/Pause with corner loading status.

Independent spatial coverage and source-integrity checks passed; see Surface_Repair_Report.md and Surface_Repair_Validation.json for scope and microscopic topology exceptions. Future reconstruction reviews must compare spatial coverage against the native particle field, since successful exporter exit and valid triangles alone missed this defect. The original review ZIP remains recoverable and the raw native checkpoints remain in Ubuntu.
