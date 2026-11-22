# Surf Waves Breaking

**Wave simulation, reef geometry and native breaking-wave visualization by Kellar Moore, D33.AI.**

Two research projects exploring how wave timing, bathymetry and geometry shape a breaking surf wave.

![Wave Bending with Tubing Waves, native SPH surface at 10.270 seconds](wave-bending-with-tubing-waves/studio/verification/WB01_Ultra_4K.png)

| Project | Method | Public contents |
| --- | --- | --- |
| [DeathPeak](deathpeak/) | Nonlinear depth-integrated wave model with three-bank forcing and a reconstructed breaking lip | Standalone interactive viewer, embedded numerical replays, editable solver source, recipe, run report and original verification records |
| [Wave Bending with Tubing Waves](wave-bending-with-tubing-waves/) | Completed 3D, water-only SPH run; 35,143,586 total particles | Production case inputs, 37 motion tables, geometry/build/export source, gauges, completion evidence, cinematic viewer and three original full-resolution surface states |

## Open DeathPeak

Download the repository, then open **`deathpeak/index.html`** in a current Chrome or Edge browser. It is self-contained, with no installation or external asset download. An HTML preview on GitHub does not execute the app.

Choose DeathPeak or Wedge Left Chip-In; orbit the camera, scrub saved time, inspect the numerical field, and use Graphics to select Balanced, High or Ultra. The Tune panel can re-simulate the included depth-integrated model in a browser worker.

The numerical kernel, bathymetry and recipe are also available as readable files under [`deathpeak/source/`](deathpeak/source/).

## Open Wave Bending with Tubing Waves

The repository carries the source and evidence. Three large, unchanged reconstructed surface states are distributed in the [v1.0.0 release](https://github.com/D33Ai/surf-waves-breaking/releases/tag/v1.0.0) so they do not inflate Git history.

With Python 3.10 or newer, run from the repository root:

```sh
python wave-bending-with-tubing-waves/download_sample.py
python wave-bending-with-tubing-waves/studio/server.py
```

Open **http://127.0.0.1:8786/**. The first command verifies the release ZIP's SHA-256 before extraction. The viewer requires WebGL 2 and enough graphics memory for a complete native surface, approximately two million vertices. Use the previous/next buttons to inspect the three selected states; playback follows their saved physical timestamps and does not invent intermediate surfaces.

The sample contains native parts **150, 158 and 166**, near **9.750, 10.270 and 10.790 seconds**. Each includes all of its reconstructed vertices and triangles, with no decimation, smoothing or height rescaling. Film playback and raw-particle mode are outside this public sample.

## Recorded results and model boundaries

**DeathPeak:** the included run report records a 160 × 144 numerical grid, a 19-second target window and a central crest-to-trough estimate of 1.818 m, approximately 5.96 ft. The nonlinear depth-integrated model includes longitudinal weak dispersion and omits lateral dispersion. The overturning lip, barrel cavity and fine foam are visual reconstructions; this project is not a resolved SPH or VOF barrel simulation. The accompanying Wedge replay records a central estimate of approximately 5.35 ft.

**Wave Bending with Tubing Waves:** the production run records **26,705,290 fluid particles + 8,438,296 boundary particles**, **0.10 m particle spacing**, and **201 saved states through 13.000064 seconds**. Reconstructed surfaces use a **0.12 m grid** and exact coincident-vertex merging. Sampled numerical screening and recorded completion checks are preserved. Water-only SPH does not resolve trapped air or a foam field; cinematic whitewash, lighting and shading are appearance effects. Neither project claims experimental validation or demonstrated mesh convergence.

The full native checkpoints are approximately **311 GB**; the complete portable viewer/results archive is approximately **38 GB**. These full datasets are outside this repository and release. Original full-run catalogs are retained under `viewer_metadata/` as evidence; the public sample has its own explicit coverage catalog.

## Repository guide

| Path | Contents |
| --- | --- |
| `deathpeak/index.html` | Working standalone simulation/replay viewer |
| `deathpeak/source/` | Extracted numerical kernel, pool definition and recipe source |
| `deathpeak/recipe.json`, `run-report.json` | Parameters, diagnostics and model boundary |
| `wave-bending-with-tubing-waves/case/` | Production XML, motion tables and source snapshot |
| `wave-bending-with-tubing-waves/reconstruction/` | Native surface extraction and reconstruction work |
| `wave-bending-with-tubing-waves/studio/` | Cinematic WebGL viewer and appearance assets |
| `wave-bending-with-tubing-waves/run_evidence/` | Recorded completion and numerical screening |
| `wave-bending-with-tubing-waves/viewer_metadata/` | Full-run metadata, not the full binary dataset |
| `wave-bending-with-tubing-waves/sample-manifest.json` | Exact public sample times and source mesh hashes |

Historical build and analysis scripts preserve research workflow assumptions. They require review and installation of the named scientific tools before a solver rerun. Viewing the supplied results does not launch a simulation.

## Attribution and reuse

Research and project work: **Kellar Moore / D33.AI**. Included third-party software and documentation retain their own notices; see [NOTICE.md](NOTICE.md). Public visibility does not add a blanket license to the original project code, geometry or data.
