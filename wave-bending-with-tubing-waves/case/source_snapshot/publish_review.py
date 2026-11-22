#!/usr/bin/env python3
"""Atomically combine published particle/surface catalogs for the local viewer."""
from pathlib import Path
import argparse,csv,datetime,json,os


def atomic(path,payload):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(payload,indent=2,allow_nan=False)+'\n');os.replace(temp,path)


def gauges(project,run):
    series=[]
    files=sorted(run.glob('GaugesSWL_*.csv')) if run else []
    for path in files:
        lines=path.read_text(errors='replace').splitlines()
        # DualSPHysics uses semicolon-separated time and SWL fields. Locate the
        # actual labeled header; do not treat arbitrary numeric columns as SWL.
        header=next((i for i,line in enumerate(lines) if 'time' in line.lower() and ('swl' in line.lower() or 'elevation' in line.lower())),None)
        if header is None:continue
        rows=list(csv.reader(lines[header:],delimiter=';'))
        labels=[v.strip().lower() for v in rows[0]]
        ti=next((i for i,v in enumerate(labels) if 'time' in v),None)
        yi=next((i for i,v in enumerate(labels) if v in ('swlz[m]','swlz [m]','swl [m]','elevation [m]','elevation[m]')),None)
        if ti is None or yi is None:continue
        samples=[]
        for row in rows[1:]:
            try:samples.append([float(row[ti]),float(row[yi])])
            except (ValueError,IndexError):pass
        if samples:series.append(dict(label=path.stem,unit='m',samples=samples,source=str(path)))
    if series:atomic(project/'review/gauges.json',dict(series=series,note='Native gauge output. A local elevation gauge does not by itself measure breaking wave height.'))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project',required=True,type=Path);a=p.parse_args()
    review=a.project/'review';review.mkdir(parents=True,exist_ok=True)
    case_path=a.project/'case.json'
    case=json.loads(case_path.read_text()) if case_path.is_file() else {}
    frames={};notes=[];statuses={};coverage={};root_run=None;grid=None
    for kind,directory in [('surface','surface'),('particles','particles')]:
        path=review/directory/'manifest.json'
        if not path.exists():continue
        data=json.loads(path.read_text());statuses[kind]=data.get('status')
        candidate_run=Path(data['run']) if data.get('run') else None
        if root_run is not None and candidate_run is not None and candidate_run != root_run:
            raise ValueError('Particle and surface catalogs belong to different native runs')
        if candidate_run is not None:root_run=candidate_run
        coverage[kind]=dict(native_frames=case.get('expected_native_frames'),
                            selected_frames=len(data.get('frames',[])),
                            available_frames=sum(bool(f.get('available')) for f in data.get('frames',[])),
                            requested_parts=data.get('requested_parts'),
                            requested_interval_s=data.get('requested_frame_interval_s'))
        if kind=='surface':grid=data.get('grid_spacing_m')
        if data.get('diagnostic_stopped_run'):
            note='Selected diagnostic states from a stopped, incomplete native run. Ready exports do not mean the simulation completed.'
            if note not in notes:notes.append(note)
        if data.get('error'):notes.append(f'{kind} export: {data["error"]}')
        for source in data.get('frames',[]):
            if not source.get('available'):continue
            part=source['part'];f=frames.setdefault(part,dict(part=part,time_s=source['time_s']))
            if abs(f['time_s']-source['time_s'])>1e-6:raise ValueError('Catalog times disagree for the same native part')
            value=dict(source)
            for key in ['file','vertex_file','index_file','vtk_file','exact_native_dump']:
                if key in value:value[key]=directory+'/'+value[key]
            if kind=='surface':value['grid_spacing_m']=data['grid_spacing_m']
            f[kind]=value
    payload=dict(schema_version=2,title=case.get('name','wave_bending_with_tubing_waves'),statuses=statuses,coverage=coverage,surface_grid_spacing_m=grid,
                 updated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),notes=notes,
                 frames=sorted(frames.values(),key=lambda f:f['time_s']))
    audit=a.project/'native_audit.json'
    if audit.exists():
        evidence=json.loads(audit.read_text())
        payload['native_audit']=evidence
        for key in ['warnings','limitations']:
            for note in evidence.get(key,[]):notes.append(str(note))
        payload['events']=evidence.get('events',[])
    atomic(review/'manifest.json',payload);gauges(a.project,root_run)
    print(json.dumps(dict(frames=len(frames),statuses=statuses)))


if __name__=='__main__':main()
