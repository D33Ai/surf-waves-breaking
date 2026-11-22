"""Source/corridor timing geometry audit, not a propagation solver."""
import json
from pathlib import Path
import numpy as np
import geometry as g
base=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
case=json.loads((base/'cases/pilot_dp250_reef2/case_manifest.json').read_text())
gauges={a['name']:a for a in case['gauges']}
ports=[]
for i,c in enumerate(g.CAISSONS):
    target=c['target'];n=g.near(np.array(target['x']),np.array(target['y']),g.PENINSULA)
    arc=g.PEN_ARC[n['i']]+n['t']*(g.PEN_ARC[n['i']+1]-g.PEN_ARC[n['i']])
    row=dict(bay=i+1,side='west' if i<18 else 'east',delay=c['delay'],amp=c['amp'],
        nominal_target_peninsula_distance_m=float(abs(arc-g.NOSE_ARC)),
        next_delay_step=None if i==36 else g.CAISSONS[i+1]['delay']-c['delay'])
    for station in (20,30):
        gauge=gauges[f'east_{station}_crest'];v=np.array([gauge['x_m']-c['x'],gauge['y_m']-c['y']]);normal=np.array([c['nx'],c['ny']]);
        row[f'east{station}_bearing_error_deg']=float(np.degrees(np.arccos(np.clip(v@normal/np.linalg.norm(v),-1,1))))
        row[f'east{station}_range_m']=float(np.linalg.norm(v))
    ports.append(row)
out={'gauges':{k:v for k,v in gauges.items() if 'east_20_' in k or 'east_30_' in k},'ports':ports}
(Path(__file__).parent/'audit_reef2/source_corridor_Reef2.json').write_text(json.dumps(out,indent=2))
print(json.dumps(out,indent=2))
