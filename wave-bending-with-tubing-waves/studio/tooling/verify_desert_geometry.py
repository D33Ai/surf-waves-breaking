from pathlib import Path
import hashlib,json
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002/viewer/production_reef2aim')
f=json.loads((SOURCE/'review/manifest.json').read_text())['frames'][158]['surface']
v=np.fromfile(SOURCE/'review'/f['vertex_file'],dtype='<f4').reshape(-1,7)
i=(SOURCE/'review'/f['index_file']).read_bytes()
actual={'positions':hashlib.sha256(v[:,:3].copy().tobytes()).hexdigest(),'indices':hashlib.sha256(i).hexdigest()}
expected={'positions':'1c914e8f3920cc32d1b4ebcd6f8c256ca78a8ff0e97297eec0dfab95589d2937','indices':'d535bac3a17aefd3dae6a11feb4cea73d742e32284a707a403009a88ba7b8474'}
assert actual==expected,(actual,expected)
terrain=np.fromfile(ROOT/'outputs/WB01_Cinematic_Studio/scenery/desert.vertices.bin',dtype='<f4').reshape(-1,6)
outside=(terrain[:,0]<=-101.04)|(terrain[:,0]>=101.04)|(terrain[:,1]<=-43.44)|(terrain[:,1]>=73.44)
assert outside.all()
report={'source_state':158,'source_geometry_identical_before_and_after':True,'vertex_positions_and_indices_sha256':actual,'water_vertices':len(v),'water_triangles':len(i)//12,'dune_vertices':len(terrain),'dunes_outside_native_water_footprint':True,'source_solver_rerun':False,'water_mesh_smoothed_or_displaced':False,'changes':'independent cosmetic scenery, calmer roughness and optional reflection texture disabled by default'}
(ROOT/'outputs/WB01_Desert_Geometry_Verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report),flush=True)
