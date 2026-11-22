# WB-01 source, assumptions and evidence limits

## Source identity and baseline

The source is the uploaded `wave_bending_with_tubing_waves_Current.html`, internal revision `reference-tube-v21`, paired with `SlabLab_bender_local_VOF_request.json`. The display title contains v16, which is not substituted for the internal revision. Exact original-file hashes are in `reports/source_hashes.json`; originals and extracted numerical modules are retained under `source/`.

All 37 delay/amplitude entries and active session.cfg values match. The exact values are retained rather than regenerated from a generic equal-delay array. The active absorption value is 0.85; the 0.80 unapplied editor value remains in the original request, separate from the active baseline. The contradictory request checklist asking for two waves/recovery is not the scope of this package. The requested case is one firing, initial peak and early dual bend.

No site source, deployment, database, existing CFD case or learning registry was modified. No background remote worker was established.

## Geometry

Source coordinates: x east, y north, z upward in metres; still water z=0; bed z=-h(x,y). glTF uses a different axis convention and is not fed directly into the CFD mesh. The executed bed evaluator is the current `bathyAt` implementation, including its smooth peninsula progress and generation apron.

The source outline was simplified at a declared 0.002 m tolerance to remove almost-collinear numerical artifacts before triangulation. Actual measured Hausdorff change is about 0.000709 m; plan-area change is about 0.002873 m². The original outline remains available. This is not a surveyed physical boundary.

The plan mesh uses a roughly 1 m background lattice and 0.4 m central sampling, with boundary edge recovery. The final reference bed has 40,135 sampled vertices and 78,959 triangles. The closed fluid/air surface has 163,050 triangles. Every closed-surface edge has two opposing uses, and signed volume is positive. This verifies surface topology, not a native finite-volume mesh.

The air top is z=4 m. All plan boundaries remain in the domain rather than cutting off downstream water at an invented local outflow. Bed and sidewalls are no-slip, rigid and impermeable, with a wall-function treatment. There are no explicit filter grates, chamber baffles, proprietary pneumatic geometries or calibrated porous absorbers. Native `checkMesh`, boundary, aperture, volume and refinement gates must pass on Ubuntu.

## Caisson translation

The live implementation defines idealized water-boundary velocity commands, not hardware pressure commands. For caisson i, with local time tau=t-delay_i:

- tau<=0: u_command=0.
- 0<tau<3.1: u_command=amp_i sin²(pi tau/3.1).
- 3.1<=tau<14.1: u_command=-amp_i (3.1/11) sin²(pi(tau-3.1)/11).
- later: u_command=0.

This active recipe has no pre-pull. The stored amplitudes already include gain; gain is not applied twice. All source directions follow the recovered individual inward normals. Tabulation has spacing no larger than 0.02 s, with exact phase endpoints and linear time interpolation between samples. Full-cycle numerical integral cancellation is tested; it does not force the fluid volume to be back at its initial value at the earlier cutoff.

The CFD uses **effective full-depth water-side boundary cuts**, not known manufacturer mouth dimensions. Cuts are assigned along the recovered array, from the source bed to z=0. Their numerical aperture width comes from the boundary partition, and speed is normalized using the **measured native projected area** to preserve the assumed reference area, pitch_i * 3.5 m. This reference is a declared translation from the depth-averaged generation trench. Actual mouth velocity, pressure, air volume, loss coefficients, valve motion, compressor capacity and shared-header response are not identified by this model.

Forcing normalization preserves the intended still-water discharge integral under that effective-aperture assumption. It does not prove that the delivered 3D near-field wave equals the depth-averaged live model or a commercial caisson. Drying, pressure response and near-field vorticity can differ. The first CFD is therefore an exploratory source/reef test; near-source gauges must be compared before interpreting differences downstream as a barrel-only renderer error.

The last push ends at approximately 6.34916 s, and the last refill ends at 17.34916 s. The 12.5-second window retains every portion of refill that falls inside it. The source's active-absorption correction does not activate until delay+push+refill+1, which is later than this window. It is therefore not needed for this case's requested interval.

## Deliberate differences from the live model

The live carrier includes mass-removing beach sponge terms and empirical graded peninsula drag. They are NOT silently presented as resolved hardware or copied into this volume-conserving 3D domain. No-slip geometry, viscous/wall treatment and WALE LES instead act in the CFD. This makes shoreline/recovery attenuation a known comparison difference, including possible early reflected feedback. It must be considered when interpreting arrival and breaking errors. A later matched absorber study should identify physical or explicitly numerical equivalents.

No prescribed breaking index, throwScale, constructed barrel surface, artificial foam, bubble population or velocity clipping is used to create a barrel in CFD. Those visual/ROM controls do not constitute 3D physical boundary data.

## Reduced-order screen and chosen observation window

The recovered live carrier/hybrid was executed on its 1.5 m grid, from still water through approximately 18.01 s. The report is `reports/ro_screen.json`. Its initial detections near 4 s and selected early-bend detections broadly within 5-11 s guide the 12.5 s planning endpoint and refinement placement. They are not CFD results, physical validation, or proof that both bends will barrel in this shorter native run.

Nominal critical spacing is 0.125 m only within the three declared boxes. A lip only a few cells thick is not quantitatively resolved. No adjustment to prettify the CFD geometry or hide these resolution limits is permitted. Reaching the end time is not an automatic successful-wave label.

## Quality and evidence

The numerical configuration follows the previously used OpenCFD v2506/interFoam/WALE family, while applying a new geometry, source boundary and mesh. This is not equivalent to the prior cnoidal-inlet reef run. Alpha tolerance remains 1e-8; none of the earlier strict verifier failures is reclassified as passed.

FieldMinMax diagnostics are sampled every 20 global steps, not continuous mathematical bounds. Flux and volume diagnostics are sampled every 10. Reports must retain that sampling limitation. Full raw solver logs remain available. A synthetic unit test caught a VTK secondary-clipped-output issue; the initializer now uses two independent clips and checks each cut cell's wet+dry volume partition.

The water-balance audit derives native water flux from `(rhoPhi-rho_air*phi)/(rho_water-rho_air)` at all 37 source patches and the atmosphere. It reports unavailable when necessary fields are missing, not a zero flux. Its trapezoidal time integration is sampled and requires sensitivity review; the proposed 0.005 normalized tolerance is a gate for review, not mesh/time-step convergence. It does not validate energy, pressure impacts or flow morphology.

The case resolves the numerical water/air interface and uses a subgrid turbulence closure. It does not resolve all turbulent scales, air compressibility, acoustic impact loading or sub-grid bubbles. Local impact pressures and entrainment remain particularly uncertain. A later reference promotion requires matched forcing, mesh/time sensitivity, mass balance, boundary review and quantity-specific comparisons; physical validation requires measurements.

## Viewer and retained data

The water surface is extracted from native alpha.water=0.5. Connectivity is retained after deterministic triangulation; viewer vertices are stored as float32, with original coordinate type and maximum conversion roundoff recorded per frame. Native surface files remain unchanged; there is no decimation, positional smoothing, mirroring or temporal interpolation. Vertex normals affect illumination only. Point-attached interface samples are used directly; existing cell-attached surface samples are adjacent-face averaged only when necessary and that conversion is recorded. Missing physical arrays remain unavailable/gray, not inferred.

The sampled source bed and schematic caisson blocks are render references, separate from solved water geometry. Cosmetic colors do not change measurements. Frames, original surface hashes, binary hash, actual time labels, checkpoint fields, phase diagnostics, source inputs and logs retain provenance.

## Verification performed during authoring

Geometry and code checks were executed locally. Tests on a one-cell native-format cube recovered a water-volume fraction of 0.25 to floating-point precision. This is file/geometry initialization testing, not a fluid solve. Viewer I/O tests used synthetic fixtures, explicitly labelled as such, and preserved all test vertex positions across material changes. File-URL navigation was blocked by sandbox browser policy, so the browser tests used the same self-contained HTML through inline content injection under Xvfb. No external graphical resources are required at runtime.

OpenFOAM is not installed in the authoring runtime. Attempts to inspect the online OpenCFD documentation were blocked with HTTP 403; version-specific dictionaries were instead checked against the captured working v2506 case configuration and source-level construction. No native execution or time-to-solution claim was verified here. Local gates are mandatory, not a formality.
