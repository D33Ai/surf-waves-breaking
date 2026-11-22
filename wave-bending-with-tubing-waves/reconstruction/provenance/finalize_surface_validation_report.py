"""Combine independently obtained supplemental checks into this audit's report."""
import hashlib,json,os
from pathlib import Path

ROOT=Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok')
WORK=ROOT/'work/wave_bending_with_tubing_waves_next'
REPORT=ROOT/'outputs/wave_bending_with_tubing_waves_Beach_R1/Surface_Repair_Validation.json'
PROJECT=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')

def main():
    report=json.loads(REPORT.read_text())
    extents=json.loads((WORK/'particle_extent_validation.json').read_text())
    topology=json.loads((WORK/'repair_small_edge_audit.json').read_text())
    manifest_path=PROJECT/'viewer/production_reef2aim/review/surface/manifest.json'
    manifest=json.loads(manifest_path.read_text())
    tool_hash=hashlib.sha256(Path(manifest['native_tool']).read_bytes()).hexdigest()
    if tool_hash!=manifest['native_tool_sha256']:raise ValueError('Native extraction binary hash changed')
    expected_parts=[f['part'] for f in report['particle_coverage']]
    if [f['part'] for f in extents['frames']]!=expected_parts:raise ValueError('Extent audit fields differ from coverage fields')
    flagged=[f['part'] for f in report['frames'] if f['recorded_open_or_nonmanifold_edges']]
    if [f['part'] for f in topology['frames_checked']]!=flagged:raise ValueError('Topology exception audit incomplete')
    if not all(f['recorded_count']==f['independent_count'] for f in topology['frames_checked']):raise ValueError('Topology metadata mismatch')
    passed=report['pass_validation'] and extents['status']=='passed' and topology['boundary_edges']==0 and topology['maximum_exception_edge_m']<.001
    report.update(status='passed' if passed else 'review_required',pass_validation=passed,
        all_fluid_extent_validation=extents,
        all_fluid_extent_report_sha256=hashlib.sha256((WORK/'particle_extent_validation.json').read_bytes()).hexdigest(),
        native_topology_exceptions=topology,
        native_topology_report_sha256=hashlib.sha256((WORK/'repair_small_edge_audit.json').read_bytes()).hexdigest())
    report['native_reconstruction_provenance']=dict(
        native_run=manifest['run'],source_manifest=str(manifest_path),native_tool=manifest['native_tool'],
        native_tool_sha256_verified=tool_hash,particle_selection=manifest['particle_selection'],
        reconstruction_inputs=manifest['reconstruction_inputs'],tile_bounds=manifest['tile_bounds'],
        final_frame_commands=[tile['command'] for tile in manifest['frames'][-1]['native_tiles']],
        provenance_scope='Both native extraction commands checked for every frame; this report retains final-frame examples. Full per-frame command provenance remains in the saved surface manifest.')
    report['method']['native_integrity']=report['method']['native_integrity'].replace('All201','All 201').replace('all20','all 20')
    tmp=REPORT.with_suffix('.json.tmp');tmp.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');os.replace(tmp,REPORT)
    print(json.dumps({'status':report['status'],'surfaces':len(report['frames']),'particle_fields':len(report['particle_coverage']),
        'missing_bulk_columns':report['missing_bulk_columns'],'flagged_nonmanifold_frames':len(flagged),
        'maximum_nonmanifold_edge_m':topology['maximum_exception_edge_m'],'report':str(REPORT)}),flush=True)

if __name__=='__main__':main()
