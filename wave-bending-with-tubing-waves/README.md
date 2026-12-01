# Artificial Surfing Waves: 35M Fluid Particle 3D SPH CFD. Linear & Nonlinear Bathymetric Profiles with Hollow tubing Waves. Early Research and Development into AI assisted Ultra-Complex Computational Fluid Dynamics CFD run.

We understand the lack of publicly available research on artificial waves, our intent is to change that. The following covers the completed native 3D SPH research case, published with source inputs, numerical evidence, a cinematic viewer and a separate full-resolution surface sample.

See the [repository README](../README.md) for installation and model boundaries.

| Recorded quantity | Value |
| --- | ---: |
| Total particles | 35,143,586 |
| Fluid particles | 26,705,290 |
| Boundary particles | 8,438,296 |
| Particle spacing | 0.10 m |
| Full-run saved states | 201 |
| Final saved time | 13.00006421579038 s |
| Public sample native parts | 150, 158, 166 |
| Surface reconstruction spacing | 0.12 m |

`run_evidence/` records the completed production run. `viewer_metadata/` describes its full saved coverage. `sample-manifest.json` describes only the three public surface states. All particle and surface counts refer to the respective data products, not display sprites.

Download the sample with `python download_sample.py`, then run `python studio/server.py` and open http://127.0.0.1:8786/.

The sample download contains exact original reconstructed geometry buffers and their source hashes. It does not contain native BI4 checkpoints, raw particle display buffers or the full 201-state surface sequence. The studio's original historical documentation describes the larger local research environment; the repository README and this file define this public distribution.
