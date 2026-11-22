from pathlib import Path
import json,hashlib
import numpy as np
ROOT=Path(__file__).resolve().parents[1];STUDIO=ROOT/'outputs/WB01_Cinematic_Studio'
m=json.loads((STUDIO/'finish/manifest.json').read_text(encoding='utf-8'));t=json.loads((STUDIO/'finish/camera_tracks.json').read_text(encoding='utf-8'))
assert m['status']=='ready' and sorted(map(int,m['frames']))==list(range(201)) and sorted(map(int,t['frames']))==list(range(201))
checks=[]
for part,rec in m['frames'].items():
    p=STUDIO/'finish'/rec['file'];assert p.stat().st_size==rec['vertex_count']*6
    with p.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==rec['normal_sha256']
    n=np.fromfile(p,'<f2').reshape(-1,3).astype(np.float32);length=np.linalg.norm(n,axis=1)
    assert np.isfinite(n).all() and np.max(np.abs(length[length>.1]-1))<.002
    assert rec['max_normal_change_deg']<15.001
    for side,sign in [('left',1),('right',-1)]:assert t['frames'][part]['graphics_targets'][side][0]*sign>0
    checks.append({'part':int(part),'vertices':len(n),'finite_normal_records':True,'normal_length_max_error':float(np.abs(length[length>.1]-1).max()),'branch_convention_preserved':True})
expected={'positions':'1c914e8f3920cc32d1b4ebcd6f8c256ca78a8ff0e97297eec0dfab95589d2937','indices':'d535bac3a17aefd3dae6a11feb4cea73d742e32284a707a403009a88ba7b8474'}
assert all(m['frames']['158']['source_sha256'][k]==v for k,v in expected.items())
report={'revision':'barrel_v4','all_201_finish_buffers_finite_and_hashed':True,'all_201_branch_targets_correct':True,'source_158_positions_and_triangles_match_baseline':True,'normal_adjustment_limit_deg':15,'source_water_rescaled_or_smoothed':False,'source_CFD_rerun':False,'checks':checks}
(ROOT/'outputs/WB01_Barrel_Finish_Verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in report.items() if k!='checks'}),flush=True)
