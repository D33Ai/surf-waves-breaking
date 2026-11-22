#!/usr/bin/env python3
"""Export native wave_bending_with_tubing_waves Beach R1 SWL gauges after verified solver completion.

The elevations and peak times are gauge diagnostics. They do not establish a
crest-to-trough wave height, an enclosed barrel, or a physically validated wave.
"""
from __future__ import annotations

import os
os.environ['OMP_NUM_THREADS'] = '2'
os.environ['OPENBLAS_NUM_THREADS'] = '2'
os.environ['MKL_NUM_THREADS'] = '2'
os.environ['NUMEXPR_NUM_THREADS'] = '2'
os.environ['MPLBACKEND'] = 'Agg'

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import numpy as np


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def atomic_json(path, value):
    temporary = path.with_name('.' + path.name + '.tmp')
    with temporary.open('w', encoding='utf-8') as handle:
        json.dump(value, handle, separators=(',', ':'), allow_nan=False)
        handle.write('\n')
    os.replace(temporary, path)


def gauge_location(config, metadata=None):
    """Use declared geometry identity; never infer a branch by reflecting x/y."""
    metadata = metadata or {}
    match = re.fullmatch(r'(west|east)_(\d+(?:\.\d+)?)_(offshore|crest|inshore)', config['id'])
    branch = match.group(1) if match else None
    along = float(match.group(2)) if match else None
    location = match.group(3) if match else ('beach' if config['id'].startswith('nose_beach_') else
                                          'source' if config['id'].startswith('driver_') else 'unclassified')
    if metadata:
        for axis in ('x', 'y'):
            if axis+'_m' in metadata and abs(float(metadata[axis+'_m'])-config[axis+'_m']) > 1e-6:
                raise ValueError('Case manifest and XML gauge coordinates disagree: '+config['id'])
        if 'side' in metadata:
            if metadata['side'] not in (-1, 1):
                raise ValueError('Gauge side must be -1 (west) or +1 (east)')
            declared = 'west' if metadata['side'] == -1 else 'east'
            if branch and branch != declared:
                raise ValueError('Gauge side conflicts with its name: '+config['id'])
            branch = declared
        if 'alongshore_m' in metadata:
            declared = float(metadata['alongshore_m'])
            if not math.isfinite(declared) or declared < 0 or (along is not None and abs(along-declared) > 1e-6):
                raise ValueError('Invalid or conflicting gauge alongshore distance: '+config['id'])
            along = declared
        if metadata.get('location'):
            if match and metadata['location'] != location:
                raise ValueError('Gauge location conflicts with its name: '+config['id'])
            location = str(metadata['location'])
    result = dict(config, branch=branch, side=(-1 if branch == 'west' else 1 if branch == 'east' else None),
                  alongshore_m=along, location=location,
                  geometry_identity_source='case_manifest.gauges with name consistency checks' if metadata else 'Gauge name convention')
    return result


def read_case(case):
    case = Path(case).resolve()
    xml = case if case.suffix == '.xml' else Path(str(case) + '.xml')
    root = ET.parse(xml).getroot()
    parameters = {item.get('key'): item.get('value')
                  for item in root.findall('execution/parameters/parameter')}
    configs = []
    for item in root.findall('execution/special/gauges/swl'):
        p0, p2 = item.find('point0'), item.find('point2')
        if p0 is None or p2 is None:
            raise ValueError('Gauge lacks point0 or point2: ' + str(item.get('name')))
        start = [float(p0.get(axis)) for axis in ('x', 'y', 'z')]
        end = [float(p2.get(axis)) for axis in ('x', 'y', 'z')]
        if not np.isfinite(start + end).all():
            raise ValueError('Nonfinite gauge coordinates')
        if not np.allclose(start[:2], end[:2], atol=1e-9):
            raise ValueError('This exporter requires vertical SWL gauges')
        configs.append(dict(id=item.get('name'), x_m=start[0], y_m=start[1],
                            line_z_min_m=start[2], line_z_max_m=end[2]))
    if not configs:
        raise ValueError('No native SWL gauges configured')
    if any(not item['id'] or '/' in item['id'] or '\\' in item['id'] for item in configs):
        raise ValueError('Invalid gauge name in XML')
    if len({item['id'] for item in configs}) != len(configs):
        raise ValueError('Duplicate gauge names in XML')
    manifest_path = xml.parent/'case_manifest.json'
    manifest_data = manifest_path.read_bytes() if manifest_path.is_file() else None
    manifest = json.loads(manifest_data) if manifest_data else {}
    declared = {}
    for gauge in manifest.get('gauges', []):
        name = gauge.get('name', gauge.get('id'))
        if not name or name in declared:
            raise ValueError('Missing or duplicate gauge name in case manifest')
        declared[name] = gauge
    configs = [gauge_location(item, declared.get(item['id'])) for item in configs]
    return dict(xml_path=str(xml), target_time_s=float(parameters['TimeMax']),
                output_interval_s=float(parameters.get('TimeOut', '.04')),
                manifest_path=str(manifest_path) if manifest_data else None,
                manifest_sha256=hashlib.sha256(manifest_data).hexdigest() if manifest_data else None,
                name=manifest.get('name', 'wave_bending_with_tubing_waves Beach R1'),
                configurations=sorted(configs, key=lambda item: (item['x_m'], item['y_m'])))


def complete_native_run(run, target):
    log_path = run / 'Run.out'
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    if '[Simulation finished' not in log or 'Finished execution (code=0).' not in log:
        raise RuntimeError('Gauge export requires the native successful-completion markers')
    progress = run / 'RunPARTs.csv'
    rows = []
    if progress.is_file():
        content = progress.read_text(errors='replace')
        for row in csv.DictReader(io.StringIO(content.lstrip('#')), delimiter=';'):
            try:
                value = float(row['TimeStep [s]'])
                if math.isfinite(value):
                    rows.append(value)
            except (KeyError, TypeError, ValueError):
                continue
    if not rows or max(rows) < target - 1e-4:
        raise RuntimeError('Native final saved time has not reached the configured duration')
    return max(rows)


def parse_native_gauge(path, config):
    """Keep every finite native sample; expose invalid rows instead of hiding them."""
    source = path.read_bytes()
    content = source.decode('utf-8-sig', errors='replace')
    lines = content.splitlines()
    trailing_incomplete = bool(content and not content.endswith(('\n', '\r')))
    if trailing_incomplete:
        lines = lines[:-1]
    if not lines:
        raise ValueError('Gauge CSV is empty: ' + str(path))
    lines[0] = lines[0].lstrip('#')
    reader = csv.DictReader(io.StringIO('\n'.join(lines)), delimiter=';')
    required = {'time [s]', 'swlx [m]', 'swly [m]', 'swlz [m]'}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError('Unsupported native gauge CSV header: ' + str(path))
    values, invalid_rows, repeated_times = [], 0, 0
    for row in reader:
        try:
            value = [float(row[key]) for key in ('time [s]', 'swlx [m]', 'swly [m]', 'swlz [m]')]
            if not np.isfinite(value).all() or value[0] < 0:
                raise ValueError('Invalid numeric gauge row')
        except (ValueError, TypeError, KeyError):
            invalid_rows += 1
            continue
        values.append(value)
    if not values:
        raise ValueError('No finite native gauge samples: ' + str(path))
    array = np.asarray(values, dtype=np.float64)
    nonmonotonic = bool(np.any(np.diff(array[:, 0]) < 0))
    # Preserve all native sample arrays. Interpolation functions separately require strict times.
    repeated_times = int(np.count_nonzero(np.diff(array[:, 0]) == 0))
    time_s, zeta = array[:, 0], array[:, 3]
    initial = float(zeta[0])
    delta = zeta - initial
    top, bottom = int(np.argmax(zeta)), int(np.argmin(zeta))
    threshold = .05
    first_rise = None
    for index in np.flatnonzero(delta >= threshold):
        if index == 0:
            first_rise = float(time_s[index])
        else:
            dz = delta[index] - delta[index - 1]
            weight = (threshold - delta[index - 1]) / dz if dz else 1.
            first_rise = float(time_s[index - 1] + weight * (time_s[index] - time_s[index - 1]))
        break
    location_error = float(np.max(np.hypot(array[:, 1] - config['x_m'], array[:, 2] - config['y_m'])))
    result = dict(config)
    result.update(source_csv=str(path), source_sha256=hashlib.sha256(source).hexdigest(),
                  samples=len(array), initial_offset_m=initial, initial_reference_time_s=float(time_s[0]),
                  initial_reference_is_t0=abs(float(time_s[0])) <= 1e-9,
                  summary=dict(maximum_zeta_m=float(zeta[top]), time_of_maximum_s=float(time_s[top]),
                               minimum_zeta_m=float(zeta[bottom]), time_of_minimum_s=float(time_s[bottom]),
                               maximum_above_initial_m=float(delta[top]),
                               minimum_below_initial_m=float(delta[bottom]),
                               first_rise_above_threshold_s=first_rise,
                               apparent_peak_time_s=float(time_s[top]) if delta[top] >= threshold else None,
                               peak_at_record_endpoint=top in (0, len(array) - 1)),
                  quality=dict(invalid_rows=invalid_rows, incomplete_trailing_row=trailing_incomplete,
                               nonmonotonic_time=nonmonotonic, repeated_times=repeated_times,
                               maximum_xy_deviation_m=location_error,
                               samples_outside_gauge_z_span=int(np.count_nonzero(
                                   (zeta < config['line_z_min_m'] - 1e-6) |
                                   (zeta > config['line_z_max_m'] + 1e-6)))),
                  time_series=dict(time_s=time_s.tolist(), zeta_m=zeta.tolist(),
                                   zeta_minus_initial_m=delta.tolist()))
    return result


def branch_pairs(gauges):
    """Compare matching declared crest stations; no assumed geometric symmetry."""
    lookup = {}
    for gauge in gauges:
        if gauge.get('location') != 'crest' or gauge.get('branch') not in ('west', 'east') or gauge.get('alongshore_m') is None:
            continue
        key = (gauge['branch'], round(gauge['alongshore_m'], 8))
        if key in lookup:
            raise ValueError('Ambiguous crest station pairing: '+str(key))
        lookup[key] = gauge
    pairs = []
    distances = sorted({key[1] for key in lookup})
    for distance in distances:
        west, east = lookup.get(('west', distance)), lookup.get(('east', distance))
        identity = dict(alongshore_m=distance, west_id=west['id'] if west else None,
                        east_id=east['id'] if east else None,
                        pairing_basis='Same declared distance along each branch from the nose, at crest gauge locations; not reflected coordinates or assumed equivalent physics')
        if west is None or east is None:
            pairs.append(dict(identity, available=False, reason='No matching crest station on the other branch'))
            continue
        if any(g['quality']['nonmonotonic_time'] or g['quality']['repeated_times'] for g in (west, east)):
            pairs.append(dict(identity, available=False, reason='Nonmonotonic or repeated native sample times'))
            continue
        tw, zw = (np.asarray(west['time_series'][key]) for key in ('time_s', 'zeta_m'))
        te, ze = (np.asarray(east['time_series'][key]) for key in ('time_s', 'zeta_m'))
        keep = (tw >= te[0]) & (tw <= te[-1])
        if not keep.any():
            pairs.append(dict(identity, available=False, reason='Native sample time windows do not overlap'))
            continue
        common, west_z = tw[keep], zw[keep]
        east_z = np.interp(common, te, ze)
        difference = west_z-east_z
        peak = int(np.argmax(np.abs(difference)))
        west_peak, east_peak = (g['summary']['apparent_peak_time_s'] for g in (west, east))
        pairs.append(dict(identity, available=True,
                          convention='west minus east, native absolute SWL elevation',
                          interpolation='East trace linearly interpolated onto overlapping west native sample times for difference statistics only; no extrapolation or smoothing. Plots use each original native time series.',
                          max_abs_difference_m=float(np.max(np.abs(difference))),
                          time_of_max_abs_difference_s=float(common[peak]),
                          signed_difference_at_max_abs_m=float(difference[peak]),
                          rms_difference_m=float(np.sqrt(np.mean(difference**2))),
                          mean_difference_m=float(np.mean(difference)),
                          peak_elevation_difference_m=west['summary']['maximum_zeta_m']-east['summary']['maximum_zeta_m'],
                          peak_time_difference_s=(west_peak-east_peak) if west_peak is not None and east_peak is not None else None,
                          time_series=dict(time_s=common.tolist(), west_zeta_m=west_z.tolist(),
                                           east_zeta_m=east_z.tolist(), difference_m=difference.tolist())))
    return pairs


def build_review(run, case_info):
    gauges, missing, errors = [], [], []
    for config in case_info['configurations']:
        path = run / ('GaugesSWL_' + config['id'] + '.csv')
        if not path.is_file():
            missing.append(config['id'])
            continue
        try:
            gauges.append(parse_native_gauge(path, config))
        except (OSError, ValueError) as error:
            errors.append(dict(id=config['id'], error=str(error)))
    if not gauges:
        raise ValueError('No readable gauge traces')
    peak_gauge = max(gauges, key=lambda item: item['summary']['maximum_zeta_m'])
    arrivals = [dict(id=item['id'], x_m=item['x_m'], y_m=item['y_m'], branch=item.get('branch'),
                     alongshore_m=item.get('alongshore_m'), location=item.get('location'),
                     apparent_peak_time_s=item['summary']['apparent_peak_time_s'],
                     first_rise_above_threshold_s=item['summary']['first_rise_above_threshold_s'],
                     maximum_zeta_m=item['summary']['maximum_zeta_m'],
                     maximum_above_initial_m=item['summary']['maximum_above_initial_m']) for item in gauges]
    invalid = sum(g['quality']['invalid_rows'] for g in gauges)
    target = case_info['target_time_s']
    # Gauge cadence may end one native gauge interval before the final solver checkpoint.
    short = [g['id'] for g in gauges if g['time_series']['time_s'][-1] < target - .025]
    return dict(schema_version=2, created_utc=stamp(), name=case_info.get('name','wave_bending_with_tubing_waves Beach R1'), run=str(run), case_xml=case_info['xml_path'],
                case_manifest=case_info.get('manifest_path'), case_manifest_sha256=case_info.get('manifest_sha256'),
                gauge_count_expected=len(case_info['configurations']), gauge_count_exported=len(gauges),
                target_time_s=target, gauge_time_min_s=min(g['time_series']['time_s'][0] for g in gauges),
                gauge_time_max_s=max(g['time_series']['time_s'][-1] for g in gauges),
                data_kind='Native DualSPHysics SWL samples along configured vertical gauge lines',
                units=dict(time='s', position='m', elevation='m'),
                initial_reference='First finite native sample per location; zeta_minus_initial_m subtracts that sample only',
                arrival_threshold_m=.05,
                arrival_method='Apparent peak is time of the maximum native SWL elevation if it rises at least 0.05 m above its initial sample. First rise is the first linear threshold crossing; neither identifies a unique physical crest.',
                spatial_interpretation='Gauge map is discrete measurements at configured x/y positions; no unmeasured fluid surface is reconstructed here',
                maximum_sample=dict(id=peak_gauge['id'], x_m=peak_gauge['x_m'], y_m=peak_gauge['y_m'],
                                    zeta_m=peak_gauge['summary']['maximum_zeta_m'],
                                    time_s=peak_gauge['summary']['time_of_maximum_s']),
                quality=dict(missing_gauges=missing, unreadable_gauges=errors,
                             invalid_rows=invalid, short_gauges=short,
                             all_expected_gauges_present=not missing and not errors,
                             all_expected_gauges_reach_end=not missing and not errors and not short),
                limitations=[
                    'SWL is a native gauge estimate. Disconnected jets, spray, and overturning water can influence the reported elevation.',
                    'Maximum SWL elevation is not a confirmed crest-to-trough wave height or evidence of an enclosed barrel.',
                    'Peak-time differences are apparent gauge timing; no crest identity, propagation speed, or causal symmetry is inferred.',
                    'No smoothing, display thinning, or clipping is applied to the exported native gauge traces.',
                    'Water-only SPH excludes trapped-air dynamics and these diagnostics do not establish physical validation.'
                ], gauges=gauges, symmetry_pairs=[],
                symmetry_pairs_note='Legacy reflected-y pairing is intentionally unused for this asymmetric wave_bending_with_tubing_waves geometry.',
                branch_pairs=branch_pairs(gauges), crest_arrival=arrivals,
                branch_timing={branch: sorted([a for a in arrivals if a['branch']==branch and a['location']=='crest' and a['alongshore_m'] is not None], key=lambda a:a['alongshore_m']) for branch in ('west','east')},
                nose_beach_gauge_ids=[g['id'] for g in gauges if g.get('location')=='beach'],
                overview_png='gauge_overview.png', branch_histories_png='gauge_branch_histories.png',
                branch_peaks_png='gauge_branch_peaks.png')


def save_plot(figure, output):
    import matplotlib.pyplot as plt
    temporary = output.with_name('.'+output.name+'.tmp.png')
    figure.savefig(temporary, dpi=150, facecolor='white')
    plt.close(figure)
    os.replace(temporary, output)


def plot_overview(review, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    gauges = review['gauges']
    figure, axes = plt.subplots(2, 2, figsize=(16, 10), constrained_layout=True)
    figure.suptitle(review.get('name','wave_bending_with_tubing_waves')+' · native gauge diagnostics', fontsize=18, weight='bold')
    ax = axes[0, 0]
    beach = sorted([g for g in gauges if g.get('location') == 'beach'], key=lambda g:g['id'])
    for gauge in beach:
        ax.plot(gauge['time_series']['time_s'], gauge['time_series']['zeta_m'], lw=1.2, label=gauge['id'])
    ax.set(title='Nose beach · native water-level history', xlabel='Simulation time (s)', ylabel='Native SWL elevation (m)')
    ax.axhline(0, color='#64748b', lw=.7); ax.grid(alpha=.18)
    if beach: ax.legend(fontsize=8)
    else: ax.text(.5,.5,'No configured nose-beach gauges available',ha='center',transform=ax.transAxes)
    ax = axes[0, 1]
    dots = ax.scatter([g['x_m'] for g in gauges], [g['y_m'] for g in gauges],
                     c=[g['summary']['maximum_zeta_m'] for g in gauges], cmap='viridis', s=45,
                     edgecolors='white', linewidths=.4)
    figure.colorbar(dots, ax=ax, label='Maximum sampled native SWL (m)', shrink=.85)
    ax.set(title='Discrete native gauge locations · no spatial interpolation', xlabel='Native x (m)', ylabel='Native y (m)')
    ax.set_aspect('equal',adjustable='box'); ax.grid(alpha=.13)
    for ax, branch in zip(axes[1], ('west','east')):
        rows = review['branch_timing'][branch]
        for key, label, marker, color in [('apparent_peak_time_s','Time of maximum, rise ≥0.05 m','o','#334a80'),
                                          ('first_rise_above_threshold_s','First rise ≥0.05 m','^','#138379')]:
            found = [r for r in rows if r[key] is not None]
            if found: ax.scatter([r['alongshore_m'] for r in found], [r[key] for r in found], marker=marker, color=color, s=40, label=label)
        ax.set(title=branch.title()+' crest stations · sampled peak / first-rise timing',
               xlabel='Declared distance along this branch from nose (m)', ylabel='Simulation time (s)')
        ax.grid(alpha=.18)
        if ax.collections: ax.legend(fontsize=8)
        else: ax.text(.5,.5,'No valid station rise ≥0.05 m in this record',ha='center',transform=ax.transAxes)
    figure.supxlabel('Timing markers do not track a unique crest or establish propagation speed, causal symmetry, or a barrel. Maximum elevation may include spray.', fontsize=9, color='#475569')
    save_plot(figure, output)


def plot_branch_histories(review, output):
    import matplotlib.pyplot as plt
    pairs = review['branch_pairs']
    lookup = {g['id']:g for g in review['gauges']}
    count = max(1,len(pairs)); columns = min(2,count)
    rows = int(math.ceil(count/columns))
    figure, axes = plt.subplots(rows, columns, figsize=(16, max(4,3*rows)), squeeze=False, constrained_layout=True)
    figure.suptitle(review.get('name','wave_bending_with_tubing_waves')+' · paired crest-station histories', fontsize=17, weight='bold')
    for ax, pair in zip(axes.flat,pairs):
        for branch, color, style in [('west','#246f9d','-'),('east','#bf7040','--')]:
            gauge = lookup.get(pair[branch+'_id'])
            if gauge:
                ax.plot(gauge['time_series']['time_s'],gauge['time_series']['zeta_m'], color=color,linestyle=style,lw=1.2,label=branch.title()+' · '+gauge['id'])
        ax.set(title=f'Declared alongshore station {pair["alongshore_m"]:g} m',xlabel='Simulation time (s)',ylabel='Native SWL elevation (m)')
        ax.axhline(0,color='#64748b',lw=.6); ax.grid(alpha=.18); ax.legend(fontsize=8)
        if not pair['available']: ax.text(.02,.02,pair['reason'],fontsize=7,transform=ax.transAxes,color='#945d2c')
    for ax in list(axes.flat)[len(pairs):]: ax.set_axis_off()
    if not pairs: axes.flat[0].text(.5,.5,'No branch crest stations could be paired',ha='center',transform=axes.flat[0].transAxes)
    figure.supxlabel('Each trace uses its original native samples. Equal declared distances are comparison stations, not assumed mirror images or equivalent wave paths.',fontsize=9,color='#475569')
    save_plot(figure,output)


def plot_branch_peaks(review, output):
    import matplotlib.pyplot as plt
    figure, axes = plt.subplots(1,2,figsize=(15,5),constrained_layout=True)
    for ax,key,title in zip(axes,('maximum_zeta_m','maximum_above_initial_m'),('Maximum native SWL elevation','Maximum rise from first native sample')):
        for branch,color,marker in [('west','#246f9d','o'),('east','#bf7040','^')]:
            rows=review['branch_timing'][branch]
            if rows: ax.scatter([r['alongshore_m'] for r in rows],[r[key] for r in rows],color=color,marker=marker,label=branch.title(),s=45)
        ax.set(title=title,xlabel='Declared distance along each branch from nose (m)',ylabel='Elevation (m)'); ax.grid(alpha=.18)
        if ax.collections: ax.legend()
    figure.suptitle(review.get('name','wave_bending_with_tubing_waves')+' · discrete crest-station maxima',fontsize=17,weight='bold')
    figure.supxlabel('Markers are independent local gauge maxima, possibly at different times. They do not define a continuous crest, crest-to-trough wave height, or validated breaking wave.',fontsize=9,color='#475569')
    save_plot(figure,output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--case', type=Path, required=True, help='Generated case base path or XML')
    parser.add_argument('--output', type=Path, required=True, help='Output directory, normally viewer/gauges')
    args = parser.parse_args(argv)
    run, output = args.run.resolve(), args.output.resolve()
    case = read_case(args.case)
    final_time = complete_native_run(run, case['target_time_s'])
    review = build_review(run, case)
    review['solver_final_saved_time_s'] = final_time
    review['solver_complete_verified'] = True
    output.mkdir(parents=True, exist_ok=True)
    plot_overview(review, output / 'gauge_overview.png')
    plot_branch_histories(review, output / 'gauge_branch_histories.png')
    plot_branch_peaks(review, output / 'gauge_branch_peaks.png')
    atomic_json(output / 'gauge_review.json', review)
    print(json.dumps(dict(gauges=review['gauge_count_exported'], expected=review['gauge_count_expected'],
                          maximum_sample=review['maximum_sample'], quality=review['quality'], output=str(output))))
    # The report remains available, but missing/corrupt or truncated gauges are a completion-hook failure.
    quality = review['quality']
    return 0 if quality['all_expected_gauges_present'] and quality['all_expected_gauges_reach_end'] and quality['invalid_rows'] == 0 else 2


if __name__ == '__main__':
    raise SystemExit(main())
