# wave_bending_with_tubing_waves surface export repair

The missing wedge was in the original native IsoSurface reconstruction. The completed CFD particle field was intact: 26,705,290 water particles, zero exclusions, and all 201 saved states through 13.000064 seconds. No solver rerun, particle editing, artificial water filling, or bathymetry change was used for this repair.

The original native VTK and browser mesh matched exactly after their documented conversion. Both contained the defect. Changing the extraction thread count and giving explicit full-basin bounds did not repair it. Restricting the output grid to a smaller spatial area did, even with all native fluid particles still supplied. These tests isolate a full-domain reconstruction limitation; they do not establish the proprietary tool's exact internal cause.

The repaired method uses two adjacent native 3D output grids, meeting at x=0. Both use the same 0.12 m node spacing and Kcorr=0.5 isovalue, and both read every native fluid particle. There is no particle selection at the join, so neighboring particle contributions remain available on both sides. The native triangle sets are appended and only exactly coincident vertices are merged. The interface supports overhangs. No smoothing, decimation, hole-filling, or heightfield substitution is used.

The common grid covers x=-100.8 to 100.8 m, y=-43.2 to 73.2 m, and z=-4.2 to 8.04 m. The x=0 split shares the same y/z grid. Each repaired frame is checked for boundary-edge points at this join. Browser buffers and portable VTK files use the same exact-merged topology.

Independent final-frame verification scanned all 35,143,586 saved records, including all 26,705,290 water records. All 12,257 bulk water columns had repaired surface coverage, including all 574 columns in the former missing region. The triangle edge maximum was 0.207716 m, consistent with the 0.12 m reconstruction grid. The browser mesh had zero boundary or nonmanifold edges. Its 26,715.89 m³ enclosed volume differed by 0.092% from the saved-particle sum of mass/density, 26,691.31 m³. This is a reconstruction consistency check, not physical validation of the wave design.

The original review ZIP is retained as a recoverable backup in the task's work/wave_bending_with_tubing_waves_next/retained_before_surface_repair folder. Original native BI4 data and all simulation inputs remain unchanged in Ubuntu. The replacement review ZIP contains the repaired surfaces and the unchanged full-particle exports.

The old full-domain surface catalog and extraction logs are retained under `provenance/superseded_full_domain_surface_export` in the corrected viewer package. They are explicitly labeled superseded. Commands for the corrected surfaces are recorded in the current surface catalog's `native_tiles` entries and corresponding tile logs.

Future export checks should compare spatial coverage against native particles. A complete frame count, finite vertices, valid triangle indices and successful native exporter exit did not detect this missing region.

## Completed sequence verification

All 201 reconstructed surface frames passed the independent buffer, triangle-index, normal, grid-edge and joined-seam checks. All 20 full saved particle views were scanned and their original SHA256 checksums matched. Across 233,579 bulk-water column checks, none lacked reconstructed surface coverage. All 20 particle fields, including kernel support, fit within the reconstruction bounds.

The native reconstruction retains microscopic nonmanifold features in 6 frames; the largest affected edge is 80.5 micrometres. Those features are away from the join, have no boundary edges, and were preserved. Thus the result is not a claim that every frame is a manifold volume. The final frame has no boundary or nonmanifold edges.

All 201 portable VTK checksums match the final catalog. The native case XML and extraction-tool checksums match their recorded provenance. All 201 native checkpoint sizes and modification timestamps remained unchanged during verification; this is not a cryptographic audit of every raw checkpoint. Six particle/surface comparison reports were regenerated against the repaired portable VTKs. See Surface_Repair_Validation.json for the full checks and their limits.
