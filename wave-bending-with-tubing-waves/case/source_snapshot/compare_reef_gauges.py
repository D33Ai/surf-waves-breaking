"""Read partial/completed native gauges for matched pilot review."""
from pathlib import Path
import json,csv
import numpy as np
base=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002/runs')
def read(stage,name):
    text=(base/stage/f'GaugesSWL_{name}.csv').read_text()
    lines=text.splitlines()
    if not text.endswith(('\r','\n')):lines=lines[:-1]
    lines[0]=lines[0].lstrip('#')
    rows=[]
    for r in csv.DictReader(lines,delimiter=';'):
        try:rows.append([float(r['time [s]']),float(r['swlz [m]'])])
        except(ValueError,KeyError,TypeError):pass
    return np.array(rows)
names=['west_00_crest']+[f'{side}_{station:02d}_{loc}' for station in (10,20,30,45) for side in ('west','east') for loc in ('offshore','crest','inshore')]
out=[]
for name in names:
    r1=read('pilot_dp250_dbc',name);r2=read('pilot_dp250_reef2',name)
    cutoff=min(r1[-1,0],r2[-1,0]);rr1=r1[r1[:,0]<=cutoff];rr2=r2[r2[:,0]<=cutoff]
    p1=rr1[np.argmax(rr1[:,1])];p2=rr2[np.argmax(rr2[:,1])]
    out.append(dict(gauge=name,common_cutoff_s=float(cutoff),r1_peak_eta_m=float(p1[1]),r1_peak_time_s=float(p1[0]),
        reef2_peak_eta_m=float(p2[1]),reef2_peak_time_s=float(p2[0]),eta_change_m=float(p2[1]-p1[1]),time_change_s=float(p2[0]-p1[0])))
result={'note':'Max surface elevations relative to z=0, not crest-to-trough heights. Partial Reef2 comparison window explicitly recorded.', 'gauges':out}
(Path(__file__).parent/'audit_reef2/gauge_comparison_Reef2.json').write_text(json.dumps(result,indent=2))
for r in out:
    if r['gauge'].endswith('crest') or '_30_' in r['gauge']:
        print(r)
