# wave_bending_with_tubing_waves Beach R1

Open `Open_Extracted_Viewer.cmd` after extracting this folder. The viewer starts locally in Windows; Ubuntu is not required for this extracted copy.

The fine simulation completed 13.000064 seconds and saved all 201 expected states. It used 35,143,586 particles, including 26,705,290 water particles, at 10 cm spacing. The native run recorded zero particle exclusions and passed its sampled numerical screen. This is not a convergence study or physical validation of the wave design.

The water-surface export has been repaired. Its original missing wedge came from the native surface reconstruction over the full domain; the saved CFD particles were intact. The replacement uses two adjacent native 3D reconstruction grids, with all water particles contributing, the same 0.12 m spacing and the same isovalue. Exactly coincident vertices are joined without smoothing or filling invented water. See the [repair report](Surface_Repair_Report.md) and [validation record](Surface_Repair_Validation.json).

The viewer contains all 201 reconstructed water surfaces and full particle views at 20 selected times. It has Play/Pause, camera controls, cross-section clipping, water-speed coloring and gauge histories. Loading messages stay in the lower-right corner. Frames are saved simulation states; playback does not interpolate new wave shapes.

For a portable copy, extract `wave_bending_with_tubing_waves_Beach_R1_Viewer_and_Results.zip` and open `wave_bending_with_tubing_waves_Viewer/Open_Extracted_Viewer.cmd`. Follow its Python instructions if Windows Python is unavailable. This opens a local Windows viewer; the extracted package does not require Ubuntu. Keep the extracted files together. Archive checksums are supplied beside the original ZIP.

The ZIP contains viewer exports, gauges, run metadata and reconstruction provenance. It is not a full native-data backup. Approximately 311 GB of original native checkpoints remain in `/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002/runs/production_dp100_reef2aim/data` in Ubuntu-24.04. Keep those files for future reconstruction or numerical analysis.

This candidate has an extended reef and sloping, damped peninsula beach. The reviewed pilot showed improved nose/west steepening and a weaker east arm. Two long enclosed barrels have not been established by this export repair. The full particle and gauge evidence remain available for a separate physical review.
