"""Matched read-only comparisons of saved native pilot gauges."""
from pathlib import Path
import argparse,csv,json
import numpy as np

ROOT=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
def read(stage,name):
    text=(ROOT/'runs'/stage/f'GaugesSWL_{name}.csv').read_text()
    lines=text.splitlines()
    if not text.endswith(('\r','\n')):lines=lines[:-1]
    lines[0]=lines[0].lstrip('#')
    rows=[]
    for r in csv.DictReader(lines,delimiter=';'):
        try:rows.append([float(r['time [s]']),float(r['swlz [m]'])])
        except(ValueError,KeyError,TypeError):pass
    a=np.array(rows);return a[np.isfinite(a).all(axis=1)]

def compare(first,second):
    manifest=json.loads((ROOT/'cases'/second/'case_manifest.json').read_text())
    entries=[]
    for g in manifest['gauges']:
        name=g['name'];a=read(first,name);b=read(second,name)
        common=min(a[-1,0],b[-1,0]);a=a[a[:,0]<=common];b=b[b[:,0]<=common]
        pa=a[np.argmax(a[:,1])];pb=b[np.argmax(b[:,1])]
        entries.append(dict(gauge=name,common_cutoff_s=float(common),
            first_peak_eta_m=float(pa[1]),first_peak_time_s=float(pa[0]),second_peak_eta_m=float(pb[1]),second_peak_time_s=float(pb[0]),
            eta_change_m=float(pb[1]-pa[1]),eta_change_percent=float(100*(pb[1]/pa[1]-1)) if pa[1] else None,
            peak_time_change_s=float(pb[0]-pa[0]),first_final_eta_m=float(a[-1,1]),second_final_eta_m=float(b[-1,1])))
    return dict(first_stage=first,second_stage=second,
        interpretation='Native maxima above z=0, not crest-to-trough heights. Data windows explicitly recorded; no temporal extrapolation.',gauges=entries)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--first',required=True);p.add_argument('--second',required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    result=compare(args.first,args.second);args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,indent=2))
    for r in result['gauges']:
        if r['gauge'].startswith('nose_beach') or r['gauge'].endswith('crest'):
            print(json.dumps(r))
