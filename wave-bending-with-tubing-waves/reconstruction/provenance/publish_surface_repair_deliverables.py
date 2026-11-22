"""Publish reviewed repair notes and release the archive's final metadata gate."""
from pathlib import Path
import hashlib, json, os, shutil
from datetime import datetime, timezone

ROOT = Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok')
WORK = ROOT / 'work/wave_bending_with_tubing_waves_next'
OUT = ROOT / 'outputs/wave_bending_with_tubing_waves_Beach_R1'
PROJECT = Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
VIEWER = PROJECT / 'viewer/production_reef2aim'
REPAIR = PROJECT / 'surface_repair_20261003'

def atomic(path, data):
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(data, indent=2) + '\n')
    os.replace(tmp, path)

def main():
    report_path = OUT / 'Surface_Repair_Validation.json'
    audit = json.loads(report_path.read_text())
    assert audit['status'] == 'passed' and audit['pass_validation']
    assert len(audit['frames']) == 201 and len(audit['particle_coverage']) == 20
    assert audit['missing_bulk_columns'] == 0
    assert audit['native_frames_metadata_unchanged']
    assert audit['all_fluid_extent_validation']['status'] == 'passed'
    assert audit['native_topology_exceptions']['boundary_edges'] == 0
    assert audit['native_reconstruction_provenance']['native_tool_sha256_verified']
    comparisons = json.loads((REPAIR / 'comparison_progress.json').read_text())
    assert comparisons['status'] == 'comparisons_ready' and len(comparisons['completed']) == 6
    manifest_path = VIEWER / 'review/surface/manifest.json'
    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == audit['surface_manifest_sha256']
    report = (WORK / 'SURFACE_REPAIR_REPORT.md').read_text()
    report += '\n## Completed sequence verification\n\n'
    report += (f"All 201 reconstructed surface frames passed the independent buffer, triangle-index, "
               f"normal, grid-edge and joined-seam checks. All 20 full saved particle views were scanned "
               f"and their original SHA256 checksums matched. Across {audit['total_bulk_column_checks']:,} "
               f"bulk-water column checks, none lacked reconstructed surface coverage. "
               f"All 20 particle fields, including kernel support, fit within the reconstruction bounds.\n\n")
    exceptions = audit['native_topology_exceptions']
    report += (f"The native reconstruction retains microscopic nonmanifold features in "
               f"{len(exceptions['frames_checked'])} frames; the largest affected edge is "
               f"{exceptions['maximum_exception_edge_m'] * 1e6:.1f} micrometres. "
               f"Those features are away from the join, have no boundary edges, and were preserved. "
               f"Thus the result is not a claim that every frame is a manifold volume. "
               f"The final frame has no boundary or nonmanifold edges.\n\n")
    report += ("All 201 portable VTK checksums match the final catalog. The native case XML and "
               "extraction-tool checksums match their recorded provenance. All 201 native checkpoint "
               "sizes and modification timestamps remained unchanged during verification; this is not "
               "a cryptographic audit of every raw checkpoint. Six particle/surface comparison reports "
               "were regenerated against the repaired portable VTKs. See Surface_Repair_Validation.json "
               "for the full checks and their limits.\n")
    (OUT / 'Surface_Repair_Report.md').write_text(report)
    (VIEWER / 'Surface_Repair_Report.md').write_text(report)
    shutil.copy2(report_path, VIEWER / report_path.name)
    shutil.copy2(OUT / 'Viewer_Repaired.jpg', VIEWER / 'Viewer_Repaired.jpg')
    shutil.copyfile(WORK / 'START_HERE_REPAIRED.md', OUT / 'START_HERE.md')

    portable = (WORK / 'START_HERE_REPAIRED.md').read_text().split('\n\n')
    portable = [p for p in portable if not p.startswith('[Open the completed') and not p.startswith('[Geometry comparison]')]
    portable.insert(1, 'Open `Open_Extracted_Viewer.cmd` after extracting this folder. The viewer starts locally in Windows; Ubuntu is not required for this extracted copy.')
    portable = '\n\n'.join(portable).replace('The ZIP checksum and verification record are beside the archive.', 'Archive checksums are supplied beside the original ZIP.')
    (VIEWER / 'START_HERE.md').write_text(portable)

    addition = '''\n\n## Fine run completion and surface repair\n\nThe fine case completed 13.000064 seconds with all 201 saved states and zero particle exclusions. It passed the sampled numerical screen. The original native full-domain surface reconstruction omitted a northeast wedge even though its full CFD particle field was intact. The browser was displaying that defective native mesh faithfully.\n\nAll 201 surfaces have now been reconstructed with two aligned native output grids, each reading every fluid particle at the same 0.12 m spacing and Kcorr=0.5. Only exactly coincident vertices were merged. There was no CFD rerun, bathymetry change, smoothing, synthetic water filling or particle editing. The repaired viewer retains the full 20 selected particle fields and Play/Pause with corner loading status.\n\nIndependent spatial coverage and source-integrity checks passed; see Surface_Repair_Report.md and Surface_Repair_Validation.json for scope and microscopic topology exceptions. Future reconstruction reviews must compare spatial coverage against the native particle field, since successful exporter exit and valid triangles alone missed this defect. The original review ZIP remains recoverable and the raw native checkpoints remain in Ubuntu.\n'''
    for path in (OUT / 'Run_Notes.md', VIEWER / 'RUN_NOTES.md'):
        text = path.read_text() if path.exists() else ''
        marker = '\n\n## Fine run completion and surface repair'
        if marker in text:
            text = text.split(marker)[0]
        path.write_text(text.rstrip() + addition)
    provenance = VIEWER / 'provenance'
    for name in ('validate_surface_repair.py', 'validate_particle_extents.py',
                 'validate_mesh_exceptions.py', 'finalize_surface_validation_report.py',
                 'publish_surface_repair_deliverables.py', 'finish_repair_reviews.py'):
        shutil.copy2(WORK / name, provenance / name)
    for name in ('particle_extent_validation.json', 'repair_small_edge_audit.json'):
        shutil.copy2(WORK / name, provenance / name)
    state = dict(status='ready', finalized_utc=datetime.now(timezone.utc).isoformat(),
                 surface_frames=201, full_particle_frames=20, comparisons_refreshed=6,
                 native_cfd_unchanged=True, physical_validation=False,
                 independent_validation_pass=True,
                 validation_sha256=hashlib.sha256(report_path.read_bytes()).hexdigest(),
                 surface_manifest_sha256=audit['surface_manifest_sha256'])
    atomic(REPAIR / 'repair_finalized.json', state)
    print(json.dumps(state, indent=2), flush=True)

if __name__ == '__main__':
    main()
