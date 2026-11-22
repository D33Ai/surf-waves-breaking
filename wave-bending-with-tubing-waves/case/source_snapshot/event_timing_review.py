"""Approximate linear gravity-wave travel screen. No CFD or outcome prediction."""
import json
from pathlib import Path
import numpy as np
import geometry as g
import chambers as ch

R=g.ROOT
paths=json.loads((R/'event_paths.json').read_text())
G=9.81

def travel(start,stop,N=512):
    q=(np.arange(N)+.5)/N
    p=start[None,:]+q[:,None]*(stop-start)[None,:]
    f=g.features(p[:,0],p[:,1]); h=-g.revised_from_features(f)
    wet=f['inside']&(h>0)
    ds=np.linalg.norm(stop-start)/N
    valid=np.maximum(h,.10)
    shallow=float(np.sum(ds/np.sqrt(G*valid)))
    omega=2*np.pi/(2*g.CFG['push'])
    k=omega/np.sqrt(G*valid)
    for _ in range(16):
        kh=k*valid;th=np.tanh(kh)
        k=np.maximum(1e-7,k-(G*k*th-omega*omega)/(G*th+G*k*valid*(1-th*th)))
    phase=float(np.sum(ds/(omega/k)))
    return {'straight_length_m':float(np.linalg.norm(stop-start)),
        'shallow_water_travel_s':shallow,'linear_phase_travel_T6p2_s':phase,
        'minimum_depth_on_path_m':float(h.min()),'mean_depth_on_path_m':float(h.mean()),
        'dry_samples':int((~wet).sum()),'sample_count':N}

rows=[]
for i,c in enumerate(g.CAISSONS):
    side=0 if i<18 else 1;gate=paths['revised'][side]['gates'][abs(i-18)]
    start=ch.CENTERS[i]+ch.NORMALS[i]*ch.MOUTH_U
    stop=np.array([gate['x'],gate['y']]);tr=travel(start,stop)
    tpeak=c['delay']+g.CFG['push']/2
    peaktravel=(ch.MOUTH_U-ch.REAR_U-float(ch.displacement(tpeak,i)))/np.sqrt(G*ch.DEPTH)
    firsttravel=(ch.MOUTH_U-ch.REAR_U)/np.sqrt(G*ch.DEPTH)
    rows.append({'source_bay':i+1,'side':'west' if side==0 else 'east',
        'reef_path_distance_m':float(gate['s']),'target_xy_m':stop.tolist(),
        'delay_s':c['delay'],'pulse_peak_at_piston_s':tpeak,
        'chamber_first_disturbance_travel_s':firsttravel,
        'chamber_at_peak_position_travel_s':float(peaktravel),
        'first_small_disturbance_arrival_s':c['delay']+firsttravel+tr['shallow_water_travel_s'],
        'peak_command_linear_travel_arrival_s':tpeak+peaktravel+tr['linear_phase_travel_T6p2_s'],
        'peak_command_shallow_travel_arrival_s':tpeak+peaktravel+tr['shallow_water_travel_s'],**tr})

summary={}
for side in ['west','east']:
    ss=sorted([q for q in rows if q['side']==side],key=lambda q:q['reef_path_distance_m'])
    reached=[q for q in ss if q['peak_command_linear_travel_arrival_s']<=13]
    summary[side]={'source_defined_total_reef_path_m':paths['revised'][0 if side=='west' else 1]['length'],
        'approx_peak_reached_distance_by_13s_m':max([q['reef_path_distance_m'] for q in reached],default=0),
        'far_endpoint_peak_command_arrival_s':ss[-1]['peak_command_linear_travel_arrival_s'],
        'far_endpoint_first_disturbance_arrival_s':ss[-1]['first_small_disturbance_arrival_s']}

report={'scope':'Approximate linear gravity-wave travel on straight paths through actual revised bed, not CFD results or a breaking/barrel guarantee.',
    'assumptions':['Full-scale metres and seconds, g=9.81m/s².',
        'No refraction, diffraction, nonlinear crest-speed adjustment, dispersion of full pulse spectrum, wave interference or breaking delay.',
        'Small-disturbance speed sqrt(g*h); alternate peak timing uses linear phase speed for6.2s period.',
        'Peak chamber transit uses piston position at its source command peak; chamber dynamic response remains unresolved by this estimate.',
        'A finite-amplitude crest may travel faster than this linear screen; actual saved fields decide timing.'],
    'path_lengths_m':{s:paths['revised'][i]['length'] for i,s in enumerate(['west','east'])},
    'summary':summary,'bays':rows,
    'suggested_native_times_s':[0,.5,1,2,3,4,4.5,5,5.5,6,6.5,7,8,9,10,11,12,13],
    'review_sections':[{'label':'nose long section','plane':'x=0.62m','range':'y=15..65m'},
        {'label':'cross-basin nose crest','plane':'y=49.5m','range':'x=-20..20m'},
        {'label':'paired shoulder sections','plane':'local shoreline normal at shore arc distance10,20,30,45,60m on both branches','range':'shoreline to nominal reef offset+10m'},
        {'label':'beach reflection','plane':'nose water column and adjacent plan view','range':'shoreline distance2,4,8,12m; correlate with offshore return velocity and crest arrivals'}]}
(R/'event_timing_review.json').write_text(json.dumps(report,indent=2))
print(json.dumps({'summary':summary,'selected_bays':[q for q in rows if q['source_bay'] in [1,7,13,17,19,21,25,31,37]]},indent=2))
