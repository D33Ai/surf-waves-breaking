#!/usr/bin/env python3
"""Compare full exported native particles with exact cuts of a saved VTK surface.

No solver, reconstruction, browser, smoothing, or particle thinning is performed.
The 24-byte browser particle file is a display-precision derivative of native BI4.
"""
from __future__ import annotations
import os
os.environ.setdefault('OMP_NUM_THREADS', '2')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('VTK_SMP_MAX_THREADS', '2')
import argparse
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
import tempfile
import numpy as np


@dataclass
class Section:
    name: str
    origin: np.ndarray
    direction: np.ndarray
    along_min: float
    along_max: float
    basis: str

    @property
    def normal(self):
        return np.array([-self.direction[1], self.direction[0]])

    def project(self, positions):
        delta = np.asarray(positions)[:, :2] - self.origin
        return delta @ self.direction, delta @ self.normal

    def metadata(self):
        return dict(name=self.name, origin_xy_m=self.origin.tolist(),
                    direction_xy=self.direction.tolist(), plane_normal_xy=self.normal.tolist(),
                    along_min_m=self.along_min, along_max_m=self.along_max, basis=self.basis)


def make_section(name, origin, direction, limits, basis):
    origin, direction = np.asarray(origin, dtype=float), np.asarray(direction, dtype=float)
    if origin.shape != (2,) or direction.shape != (2,) or not np.isfinite([*origin, *direction, *limits]).all():
        raise ValueError('Section coordinates and limits must be finite 2D vectors')
    length = np.linalg.norm(direction)
    if length <= 1e-12 or limits[1] <= limits[0]:
        raise ValueError('Section direction/extent is degenerate')
    return Section(str(name), origin, direction / length, float(limits[0]), float(limits[1]), str(basis))


def sections_from_case(case):
    """Use explicit planes, or central and actual west/east gauge-normal planes."""
    if case.get('review_sections'):
        result = [make_section(s['name'], s['origin_xy_m'], s['direction_xy'],
                               [s['along_min_m'], s['along_max_m']],
                               s.get('basis', 'Explicit case.review_sections metadata'))
                  for s in case['review_sections']]
        if not 1 <= len(result) <= 8:
            raise ValueError('Provide between one and eight review sections')
        return result
    result = [make_section('Centre x=0', [0, 0], [0, 1], [-15, 55],
                           'Explicit wave_bending_with_tubing_waves central section x=0; ordinate is native y')]
    gauges = case.get('gauges', [])
    def find(side, role):
        for g in gauges:
            name = re.sub('[^a-z0-9]', '', str(g.get('name', g.get('id', ''))).lower())
            if side in name and '45' in name and role in name:
                xy = [g.get('x_m', g.get('x')), g.get('y_m', g.get('y'))]
                if all(isinstance(v, (int, float)) and math.isfinite(v) for v in xy):
                    return np.array(xy, dtype=float)
        return None
    for side, fallback_x in [('west', -25), ('east', 25)]:
        shore, sea, crest = find(side, 'inshore'), find(side, 'offshore'), find(side, 'crest')
        if shore is not None and sea is not None:
            origin = crest if crest is not None else (shore + sea) / 2
            result.append(make_section(side.title()+' peel 45', origin, sea-shore, [-20, 30],
                                       f'Case {side}_45 inshore-to-offshore gauge pair; positive coordinate points offshore'))
        else:
            result.append(make_section(side.title()+f' fallback x={fallback_x}', [fallback_x, 0],
                                       [0, 1], [-15, 55],
                                       'Fallback vertical x section: gauge-normal pair unavailable; not an inferred shoreline normal'))
    return result


def producer_entry(source, field):
    path = source.parent / 'manifest.json'
    if not path.is_file():
        return None, None
    manifest = json.loads(path.read_text())
    matches = [f for f in manifest.get('frames', []) if Path(f.get(field, '')).name == source.name]
    if len(matches) > 1:
        raise ValueError('Duplicate producer entries for '+source.name)
    return manifest, matches[0] if matches else None


def scan_particles(path, sections, dp, chunk_size=250000, max_section_points=2000000):
    """Read all records in bounded chunks; retain every fluid point in each slab."""
    before = path.stat()
    if before.st_size == 0 or before.st_size % 24:
        raise ValueError('Particle input must contain whole 24-byte xyz/speed/density/kind records')
    count = before.st_size // 24
    arrays = [[] for _ in sections]
    selected_counts = [0] * len(sections)
    kinds = np.zeros(5, dtype=np.int64)
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    speed_max, density_min, density_max = 0., np.inf, -np.inf
    digest = hashlib.sha256()
    data = np.memmap(path, '<f4', mode='r', shape=(count, 6))
    try:
        for start in range(0, count, chunk_size):
            records = data[start:min(count, start+chunk_size)]
            if not np.isfinite(records).all():
                raise ValueError('Nonfinite source record; no invalid particles were silently discarded')
            digest.update(memoryview(records).cast('B'))
            code = records[:, 5]
            if np.any(code < 0) or np.any(code > 4) or np.any(code != np.floor(code)):
                raise ValueError('Particle kind codes must be integers from 0 to 4')
            kinds += np.bincount(code.astype(np.uint8), minlength=5)
            fluid = records[code == 0]
            if not len(fluid):
                continue
            lo = np.minimum(lo, fluid[:, :3].min(axis=0))
            hi = np.maximum(hi, fluid[:, :3].max(axis=0))
            speed_max = max(speed_max, float(fluid[:, 3].max()))
            density_min = min(density_min, float(fluid[:, 4].min()))
            density_max = max(density_max, float(fluid[:, 4].max()))
            for i, section in enumerate(sections):
                along, offset = section.project(fluid[:, :3])
                mask = ((np.abs(offset) <= dp/2 + 1e-9)
                        & (along >= section.along_min) & (along <= section.along_max))
                selected_counts[i] += int(mask.sum())
                if selected_counts[i] > max_section_points:
                    raise MemoryError('Section exceeds the configured point budget; narrow its declared extent. No thinning was applied.')
                if mask.any():
                    # along, z, speed, density, signed normal distance
                    arrays[i].append(np.column_stack((along[mask], fluid[mask, 2:5], offset[mask])).astype(np.float32))
    finally:
        data._mmap.close()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise RuntimeError('Particle input changed while it was being examined')
    if not kinds[0]:
        raise ValueError('No fluid records in the supplied particle file')
    result = [np.vstack(parts) if parts else np.empty((0, 5), np.float32) for parts in arrays]
    metadata = dict(record_count=count, fluid_records=int(kinds[0]), boundary_records=int(kinds[1:].sum()),
                    kind_counts=kinds.tolist(), sha256=digest.hexdigest(),
                    fluid_bounds_min_m=lo.tolist(), fluid_bounds_max_m=hi.tolist(),
                    maximum_fluid_speed_m_s=speed_max, fluid_density_range_kg_m3=[density_min, density_max],
                    all_source_records_scanned=True, slab_full_width_m=dp, display_thinning=False)
    return result, metadata


def clip_segments(segments, lower, upper):
    """Clip 2D (along,z) line segments to a declared along-section interval."""
    segments = np.asarray(segments, dtype=float).reshape(-1, 2, 2)
    result = []
    for segment in segments:
        a, b = segment
        delta = b-a
        if abs(delta[0]) < 1e-14:
            if lower <= a[0] <= upper:
                result.append(segment)
            continue
        u, v = sorted(((lower-a[0])/delta[0], (upper-a[0])/delta[0]))
        start, end = max(0., u), min(1., v)
        if end >= start:
            result.append([a+start*delta, a+end*delta])
    return np.asarray(result, dtype=float).reshape(-1, 2, 2)


def surface_cut(mesh, origin, normal):
    import vtk
    from vtk.util.numpy_support import vtk_to_numpy
    plane = vtk.vtkPlane()
    plane.SetOrigin(*map(float, origin)); plane.SetNormal(*map(float, normal))
    cutter = vtk.vtkCutter()
    cutter.SetCutFunction(plane); cutter.SetInputData(mesh); cutter.GenerateTrianglesOff(); cutter.Update()
    cut = cutter.GetOutput()
    if not cut.GetNumberOfPoints() or not cut.GetNumberOfLines():
        return np.empty((0, 2, 3), dtype=float)
    points = vtk_to_numpy(cut.GetPoints().GetData())
    offsets = vtk_to_numpy(cut.GetLines().GetOffsetsArray())
    connectivity = vtk_to_numpy(cut.GetLines().GetConnectivityArray())
    segments = []
    for start, stop in zip(offsets[:-1], offsets[1:]):
        line = points[connectivity[start:stop]]
        for i in range(len(line)-1):
            segments.append(line[i:i+2])
    return np.asarray(segments, dtype=float).reshape(-1, 2, 3)


def support_summary(distances, dp):
    distances = np.asarray(distances, dtype=float)
    if not len(distances):
        return dict(evaluated_points=0, nearest_distance_percentiles_m=None,
                    attention_threshold_m=2*dp, fraction_above_attention_threshold=None)
    return dict(evaluated_points=len(distances), nearest_distance_percentiles_m={
        label:float(value) for label, value in zip(['p50', 'p95', 'max'], np.percentile(distances, [50, 95, 100]))},
        attention_threshold_m=2*dp, fraction_above_attention_threshold=float(np.mean(distances > 2*dp)))


def available_ram():
    try:
        line = next(s for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'))
        return int(line.split()[1])*1024
    except (OSError, StopIteration, ValueError):
        return None


def read_mesh(path, maximum_mib):
    import vtk
    from vtk.util.numpy_support import vtk_to_numpy
    size = path.stat().st_size
    if size > maximum_mib*1024**2:
        raise MemoryError('VTK exceeds the explicit surface-file budget; no mesh decimation was applied')
    free = available_ram()
    estimated = size*8 + 768*1024**2
    if free is not None and free < estimated:
        raise MemoryError(f'VTK memory preflight requires approximately {estimated/1024**3:.1f} GiB available; has {free/1024**3:.1f}')
    if hasattr(vtk, 'vtkSMPTools'):
        vtk.vtkSMPTools.Initialize(2)
    reader = vtk.vtkPolyDataReader(); reader.SetFileName(str(path)); reader.Update()
    source = reader.GetOutput()
    if reader.GetErrorCode() or not source.GetNumberOfPoints() or not source.GetNumberOfPolys():
        raise ValueError('The supplied VTK is not a nonempty polygonal surface')
    values = vtk_to_numpy(source.GetPoints().GetData())
    for start in range(0, len(values), 250000):
        if not np.isfinite(values[start:start+250000]).all():
            raise ValueError('Nonfinite surface coordinates')
    triangles = vtk.vtkTriangleFilter(); triangles.SetInputData(source)
    triangles.PassLinesOff(); triangles.PassVertsOff(); triangles.Update()
    mesh = vtk.vtkPolyData(); mesh.ShallowCopy(triangles.GetOutput())
    return mesh


def atomic_json(path, value):
    temp = path.with_suffix('.json.tmp')
    temp.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    os.replace(temp, path)


def save_figure(figure, destination):
    temporary = destination.with_name('.'+destination.name+'.tmp')
    figure.savefig(temporary, format='png', dpi=170, facecolor='white')
    os.replace(temporary, destination)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--particles', type=Path, required=True)
    parser.add_argument('--surface', type=Path, required=True)
    parser.add_argument('--case', type=Path, required=True, help='JSON case manifest, not the generated solver XML')
    parser.add_argument('--out', type=Path, required=True, help='New comparison directory, normally one directory per native part')
    parser.add_argument('--time', type=float, required=True, help='Physical saved time; checked against adjacent producer catalogs when available')
    parser.add_argument('--max-surface-mib', type=float, default=1024)
    parser.add_argument('--max-section-points', type=int, default=2000000)
    args = parser.parse_args(argv)
    if (not math.isfinite(args.time) or args.time < 0 or not math.isfinite(args.max_surface_mib)
            or args.max_surface_mib <= 0 or args.max_section_points < 1):
        parser.error('Time and resource limits must be finite and valid')
    case_path, particles_path, surface_path = args.case.resolve(), args.particles.resolve(), args.surface.resolve()
    case_data = case_path.read_bytes()
    case = json.loads(case_data)
    dp, swl = float(case['dp_m']), float(case.get('still_water_z_m', 0.))
    if not math.isfinite(dp) or dp <= 0 or not math.isfinite(swl):
        raise ValueError('Case dp_m and still-water level are invalid')
    sections = sections_from_case(case)
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        raise FileExistsError('Existing comparison preserved: '+str(out))
    out.mkdir(parents=True, exist_ok=True)
    report = dict(status='examining', time_s=args.time, case=str(case_path), particles=str(particles_path),
                  surface=str(surface_path), case_sha256=hashlib.sha256(case_data).hexdigest(),
                  dp_m=dp, still_water_z_m=swl, sections=[], warnings=[],
                  automated_barrel_classification=False, overhang_status='Requires visual review of exact contour and native particles',
                  limitations=[
                      'This is a comparison of saved derivatives, not an additional CFD solve or physical validation.',
                      'The 24-byte input contains display-precision float32 positions and native-derived speed/density; BI4 remains the precision source.',
                      'Native particles are projected from a slab of total thickness one dp; the mesh contour is an exact zero-thickness plane intersection.',
                      'Every fluid record in each declared slab and along-section interval is plotted; there is no ID thinning or smoothing.',
                      'Mesh contours include water interfaces against solids and any disconnected fragments, not only the top free surface.',
                      'Maximum particle elevation may be detached spray and is not measured wave height.',
                      'Two-dp support distance is a disclosed geometric attention heuristic, not a convergence, overhang, or barrel test.',
                      'Horizontal mesh cuts are actual 3D contour intersections; they do not form a heightfield or establish connected cavity topology.'
                  ])
    try:
        pcat, pentry = producer_entry(particles_path, 'file')
        scat, sentry = producer_entry(surface_path, 'vtk_file')
        for name, entry in [('particles', pentry), ('surface', sentry)]:
            if entry and abs(float(entry['time_s'])-args.time) > .001:
                raise ValueError(name+' producer time does not match requested comparison time')
        if pentry and sentry and pentry['part'] != sentry['part']:
            raise ValueError('Particle and surface native parts differ')
        if pcat and scat and pcat.get('run') and scat.get('run') and pcat['run'] != scat['run']:
            raise ValueError('Particle and surface catalogs belong to different native runs')
        report['producer_metadata'] = dict(particle_entry=pentry, surface_entry=sentry,
                                           particle_run=pcat.get('run') if pcat else None,
                                           surface_run=scat.get('run') if scat else None)
        if not pentry or pentry.get('full_particles') is not True or pentry.get('display_modulus') != 1:
            report['warnings'].append('Full native-record completeness is not independently established by adjacent producer metadata; every supplied fluid record is still used.')
        if not sentry:
            report['warnings'].append('Surface time/part identity is supplied by the caller; no adjacent matching VTK producer entry was found.')
        if pentry:
            report['time_s'] = float(pentry['time_s']); report['native_part'] = pentry['part']
        clouds, particle_info = scan_particles(particles_path, sections, dp, max_section_points=args.max_section_points)
        if pentry:
            for key, actual in [('point_count', particle_info['record_count']), ('fluid_particles', particle_info['fluid_records'])]:
                if key in pentry and pentry[key] != actual:
                    raise ValueError('Particle count disagrees with producer '+key)
            if pentry.get('sha256') and pentry['sha256'] != particle_info['sha256']:
                raise ValueError('Particle file hash differs from its producer catalog')
        report['particle_scan'] = particle_info
        surface_before = surface_path.stat()
        mesh = read_mesh(surface_path, args.max_surface_mib)
        from scipy.spatial import cKDTree
        contour_arrays = []
        for section, cloud in zip(sections, clouds):
            raw = surface_cut(mesh, [*section.origin, swl], [*section.normal, 0.])
            if len(raw):
                flat = raw.reshape(-1, 3)
                along, _ = section.project(flat)
                projected = np.column_stack((along, flat[:, 2])).reshape(-1, 2, 2)
                contour = clip_segments(projected, section.along_min, section.along_max)
            else:
                contour = np.empty((0, 2, 2))
            contour_arrays.append(contour)
            cut_points = np.unique(contour.reshape(-1, 2), axis=0)
            distances = cKDTree(cloud[:, :2]).query(cut_points, workers=1)[0] if len(cloud) and len(cut_points) else np.empty(0)
            section_report = section.metadata()
            section_report.update(selected_fluid_records=len(cloud), contour_segments=len(contour),
                native_max_z_m=float(cloud[:, 1].max()) if len(cloud) else None,
                native_max_speed_m_s=float(cloud[:, 2].max()) if len(cloud) else None,
                contour_z_range_m=[float(cut_points[:, 1].min()), float(cut_points[:, 1].max())] if len(cut_points) else None,
                support_comparison=support_summary(distances, dp))
            report['sections'].append(section_report)
            if not len(cloud) or not len(contour):
                report['warnings'].append(section.name+': empty native slab or mesh cut; no morphology conclusion can be drawn here.')
        with tempfile.TemporaryDirectory(prefix='.plot-config-', dir=out) as config:
            os.environ['MPLCONFIGDIR'] = config
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
            from matplotlib.collections import LineCollection
            plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False})
            fig, axes = plt.subplots(len(sections), 2, figsize=(18, max(4, 3*len(sections))), squeeze=False, constrained_layout=True)
            for i, (section, cloud, contour) in enumerate(zip(sections, clouds, contour_arrays)):
                for j, ax in enumerate(axes[i]):
                    if j == 0 and len(cloud):
                        ax.scatter(cloud[:, 0], cloud[:, 1], s=1.8, color='#167ca8', alpha=.52, linewidths=0,
                                   rasterized=True, label=f'All {len(cloud):,} fluid records in dp-thick slab')
                    if len(contour):
                        ax.add_collection(LineCollection(contour, colors='#c64135' if j == 0 else '#25384a',
                                                         linewidths=.85, label='Exact reconstructed 3D mesh cut'))
                    ax.axhline(swl, color='#75848c', linestyle=':', linewidth=.7, label='Nominal still-water level')
                    lows = [swl-1]; highs = [swl+1]
                    if len(cloud): lows.append(float(cloud[:, 1].min())); highs.append(float(cloud[:, 1].max()))
                    if len(contour): lows.append(float(contour[:, :, 1].min())); highs.append(float(contour[:, :, 1].max()))
                    ax.set(xlim=(section.along_min, section.along_max), ylim=(min(lows)-dp, max(highs)+dp),
                           xlabel='Along section (m); positive direction recorded in comparison.json', ylabel='Native z (m)',
                           title=section.name+(' | particles + mesh contour' if j == 0 else ' | mesh contour only'))
                    ax.set_aspect('equal', adjustable='box'); ax.grid(alpha=.15); ax.legend(fontsize=7, loc='upper right')
            fig.suptitle(f'{case.get("name", "wave_bending_with_tubing_waves")} | saved t={report["time_s"]:.6f} s | dp={dp:g} m\n'
                         'No ID thinning. Particle slabs have width dp; contours are exact plane intersections. Visual evidence, not barrel certification.', fontsize=12)
            save_figure(fig, out/'sections.png'); plt.close(fig)
            fig, ax = plt.subplots(figsize=(12, 9), constrained_layout=True)
            levels = [swl, swl+.5, swl+1., swl+1.5]
            plan_info = []
            for level, color in zip(levels, ['#277da8', '#42a596', '#e79b36', '#cb4a46']):
                segments = surface_cut(mesh, [0, 0, level], [0, 0, 1])
                plan_info.append(dict(z_m=level, segment_count=len(segments)))
                if len(segments):
                    ax.add_collection(LineCollection(segments[:, :, :2], colors=color, linewidths=.75,
                                                     label=f'Exact mesh intersection at z={level:g} m'))
            for section, color in zip(sections, ['#252c39', '#8456a4', '#c86c31'] * 3):
                endpoints = section.origin+np.array([section.along_min, section.along_max])[:, None]*section.direction
                ax.plot(endpoints[:, 0], endpoints[:, 1], '--', color=color, linewidth=1, label=section.name)
            bounds = mesh.GetBounds(); region = case.get('region', {})
            ax.set(xlim=(region.get('xmin', bounds[0]), region.get('xmax', bounds[1])),
                   ylim=(region.get('ymin', bounds[2]), region.get('ymax', bounds[3])),
                   xlabel='Native x (m)', ylabel='Native y (m)',
                   title=f'Saved t={report["time_s"]:.6f} s | horizontal cuts through the full 3D reconstructed mesh\n'
                         'Contour lines are computed water-boundary intersections, not a heightfield or a barrel classifier.')
            ax.set_aspect('equal', adjustable='box'); ax.grid(alpha=.15); ax.legend(fontsize=8, loc='upper right')
            save_figure(fig, out/'plan_contours.png'); plt.close(fig)
        digest = hashlib.sha256()
        with surface_path.open('rb') as handle:
            for chunk in iter(lambda: handle.read(4*1024**2), b''):
                digest.update(chunk)
        surface_after = surface_path.stat()
        if (surface_before.st_size, surface_before.st_mtime_ns) != (surface_after.st_size, surface_after.st_mtime_ns):
            raise RuntimeError('Surface input changed while it was being examined')
        report.update(status='ready_for_visual_review', surface_sha256=digest.hexdigest(),
                      surface_points=mesh.GetNumberOfPoints(), surface_triangles=mesh.GetNumberOfPolys(),
                      horizontal_cuts=plan_info, figures=['sections.png', 'plan_contours.png'])
        atomic_json(out/'comparison.json', report)
        (out/'README.txt').write_text('NATIVE PARTICLE / RECONSTRUCTED SURFACE COMPARISON\n\n'
            'Open sections.png and plan_contours.png. comparison.json records the exact planes, one-dp slab width, '
            'selected counts, producer evidence, source hashes, and geometric attention thresholds.\n'
            'Every supplied fluid record inside each declared slab is plotted. No ID thinning or wave geometry generation occurs.\n'
            'Maximum particle elevation can be spray. These figures do not classify a barrel or establish physical validation.\n', encoding='utf-8')
        print(json.dumps(dict(status=report['status'], output=str(out), time_s=report['time_s'],
                             section_particle_counts=[len(x) for x in clouds], warnings=report['warnings'])), flush=True)
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}')
        atomic_json(out/'comparison.json', report)
        raise


if __name__ == '__main__':
    main()
