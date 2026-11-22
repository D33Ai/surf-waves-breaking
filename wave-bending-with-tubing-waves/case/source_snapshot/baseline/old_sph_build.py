#!/usr/bin/env python3
"""Build the WB01 R4 physical case for DualSPHysics, never an imposed barrel.

SI coordinates stay unchanged. Fluid/solid particles sample the exact archived
piecewise planar bed; thus physical surfaces are shared, discretizations are not.
Caisson surfaces are split into their actual straight segments, without flattening
curvature or rotating the archived CFD velocity vectors onto segment normals.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import numpy as np
from scipy.spatial import cKDTree
import matplotlib
matplotlib.use('Agg')
from matplotlib.tri import Triangulation

ROOT = Path(__file__).resolve().parents[1]


def node(parent, tag, **kw):
    return ET.SubElement(parent, tag, {k: str(v) for k, v in kw.items()})


def xyz(parent, tag, point, **kw):
    return node(parent, tag, **dict(zip(('x', 'y', 'z'), map(lambda v: f'{v:.15g}', point))), **kw)


def port_groups(edges):
    """Merge connected exactly collinear plan edges, preserving curved apertures."""
    by_start = {e['vertex_ids'][0]: i for i, e in enumerate(edges)}
    used = set()
    groups = []
    for i, edge in enumerate(edges):
        if i in used or not edge['port']:
            continue
        # Walk back to the first edge in this connected same-normal segment.
        by_end = {e['vertex_ids'][1]: j for j, e in enumerate(edges)}
        j = i
        seen = set()
        while j not in seen:
            seen.add(j)
            previous = by_end.get(edges[j]['vertex_ids'][0])
            if previous is None or previous in used:
                break
            a, b = edges[previous], edges[j]
            if a['port'] != b['port'] or np.linalg.norm(np.array(a['inward_xy']) - b['inward_xy']) > 1e-8:
                break
            j = previous
        first = j
        ids = []
        while j not in used:
            e = edges[j]
            if e['port'] != edges[first]['port'] or np.linalg.norm(np.array(e['inward_xy']) - edges[first]['inward_xy']) > 1e-8:
                break
            used.add(j)
            ids.append(j)
            j = by_start.get(e['vertex_ids'][1], first)
        a = np.asarray(edges[ids[0]]['a'])
        b = np.asarray(edges[ids[-1]]['b'])
        normal = np.r_[edges[first]['inward_xy'], 0.]
        length = float(np.linalg.norm(b[:2] - a[:2]))
        if abs(a[2] + 3.5) > 1e-9 or abs(b[2] + 3.5) > 1e-9:
            raise ValueError('This matched case expects the archived flat -3.5 m port floors.')
        groups.append(dict(port=edges[first]['port'], a=a.tolist(), b=b.tolist(),
                           inward=normal.tolist(), length=length, area=3.5 * length,
                           source_edge_indices=ids))
    groups.sort(key=lambda g: (g['port'], g['a'][0], g['a'][1]))
    if len(groups) > 128:
        raise ValueError('Port segment count exceeds the bundled 128-zone solver capacity.')
    return groups



def configure_inlets(groups, dp):
    """Nearest-count seed lattice; reduce only zones that fail native spacing.

    At the light spacing, one fewer column than floor(length/dp) is allowed
    where exterior buffer rows converge around a physical corner. At least
    two centers are retained, on the original aperture plane. The resulting
    discrete aperture error is recorded per source; velocities are never scaled.

    This is an inlet-particle discretization, not a change to physical surfaces
    or the CFD velocity vector tables. Every center remains on its source plane.
    """
    for g in groups:
        # Two centers need one dp of physical span, not two full dp cells.
        # Seed area errors are audited below without rescaling velocities.
        if g['length'] < dp:
            raise ValueError('Particle spacing exceeds a physical inlet segment span.')
        g['seed_columns_floor'] = max(2, int(math.floor(g['length'] / dp + 1e-10)) - 1)
        g['seed_columns'] = max(2, round(g['length'] / dp))
        g['seed_rows'] = max(2, int(math.floor(3.5 / dp + 1e-10)))
    for iteration in range(256):
        buffers, tags = [], []
        for i, g in enumerate(groups):
            a, b = np.asarray(g['a']), np.asarray(g['b'])
            tangent = (b-a) / g['length']
            n = g['seed_columns']
            s = .5 * (g['length'] - (n-1)*dp) + np.arange(n)*dp
            for layer in range(4):
                buffers.append(a[None,:2] + s[:,None]*tangent[None,:2] - layer*dp*np.asarray(g['inward'])[:2])
                tags.extend([i]*n)
        coords = np.concatenate(buffers)
        pairs = cKDTree(coords).query_pairs(.71*dp)
        if not pairs:
            for g in groups:
                g['seed_columns_removed_for_buffer_clearance'] = max(2, round(g['length']/dp)) - g['seed_columns']
            return
        involved = {tags[p] for pair in pairs for p in pair}
        choices = [i for i in involved if groups[i]['seed_columns'] > groups[i]['seed_columns_floor']]
        if not choices:
            raise ValueError('Inlet buffer layout fails native 0.7dp clearance; refine dp.')
        i = max(choices, key=lambda j: groups[j]['seed_columns']*dp-groups[j]['length'])
        groups[i]['seed_columns'] -= 1
    raise RuntimeError('Inlet seed packing did not converge.')


def read_forcing(path):
    text = path.read_text()
    values = {}
    floats = r'[-+0-9.eE]+'
    for i in range(1, 38):
        name = f'C{i:02d}'
        block = re.search(r'\b' + name + r'\s*\{(.*?)\n\}', text, re.S)
        if not block:
            raise ValueError(f'Missing CFD boundary {name}')
        rows = re.findall(r'\(\s*(' + floats + r')\s+\(\s*(' + floats + r')\s+(' + floats + r')\s+(' + floats + r')\s*\)\s*\)', block[1])
        arr = np.asarray(rows, float)
        if len(arr) < 3 or (np.diff(arr[:, 0]) <= 0).any():
            raise ValueError(f'Invalid CFD forcing table {name}')
        values[i] = arr
    return values


def write_mesh_csv(path, table):
    header = 'Format;DataName;DataUnits;DataType;Data12;Npt1;Npt2;Npt3;PtRef.x;PtRef.y;PtRef.z;Vec1.x;Vec1.y;Vec1.z;Vec2.x;Vec2.y;Vec2.z;Vec3.x;Vec3.y;Vec3.z;DirDat.x;DirDat.y;DirDat.z'
    metadata = 'JMeshTDatas-200817;Vel;m/s;float3;false;1;1;1;0;0;0;1;0;0;0;1;0;0;0;1;1;0;0'
    with path.open('w') as f:
        f.write(header + '\n' + metadata + '\ntime;vx;vy;vz\n')
        np.savetxt(f, table, delimiter=';', fmt='%.15g')


def sample_columns(points, triangles, edges, dp, groups=None):
    """Locate bed height on the original triangulation, not a convex-hull remesh."""
    margin = 8 * dp
    xs = np.arange(math.floor((points[:, 0].min() - margin) / dp),
                   math.ceil((points[:, 0].max() + margin) / dp) + 1) * dp
    ys = np.arange(math.floor((points[:, 1].min() - margin) / dp),
                   math.ceil((points[:, 1].max() + margin) / dp) + 1) * dp
    xx, yy = np.meshgrid(xs, ys)
    xy = np.column_stack((xx.ravel(), yy.ravel()))
    del xx, yy
    finder = Triangulation(points[:, 0], points[:, 1], triangles).get_trifinder()
    tri_idx = np.empty(len(xy), np.int32)
    for start in range(0, len(xy), 200000):
        q = xy[start:start + 200000]
        tri_idx[start:start + len(q)] = finder(q[:, 0], q[:, 1])
    inside = tri_idx >= 0
    bed = np.full(len(xy), np.nan)
    for start in range(0, len(xy), 200000):
        end = min(start + 200000, len(xy))
        ii = np.flatnonzero(inside[start:end]) + start
        vs = points[triangles[tri_idx[ii]]]
        ab = vs[:, 1, :2] - vs[:, 0, :2]
        ac = vs[:, 2, :2] - vs[:, 0, :2]
        aq = xy[ii] - vs[:, 0, :2]
        den = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
        u = (aq[:, 0] * ac[:, 1] - aq[:, 1] * ac[:, 0]) / den
        v = (ab[:, 0] * aq[:, 1] - ab[:, 1] * aq[:, 0]) / den
        bed[ii] = vs[:, 0, 2] + u * (vs[:, 1, 2] - vs[:, 0, 2]) + v * (vs[:, 2, 2] - vs[:, 0, 2])
    a = np.asarray([e['a'] for e in edges])
    b = np.asarray([e['b'] for e in edges])
    delta = b[:, :2] - a[:, :2]
    lengths2 = np.sum(delta**2, axis=1)
    tree = cKDTree((a[:, :2] + b[:, :2]) / 2)
    distances = np.full(len(xy), np.inf)
    nearest = np.zeros(len(xy), np.int32)
    outside = np.flatnonzero(~inside)
    for start in range(0, len(outside), 100000):
        ii = outside[start:start + 100000]
        _, candidates = tree.query(xy[ii], k=12)
        dq = xy[ii, None, :] - a[candidates, :2]
        t = np.clip(np.sum(dq * delta[candidates], axis=2) / lengths2[candidates], 0, 1)
        dr = dq - t[:, :, None] * delta[candidates]
        d2 = np.sum(dr**2, axis=2)
        best = np.argmin(d2, axis=1)
        edgeids = candidates[np.arange(len(ii)), best]
        distances[ii] = np.sqrt(d2[np.arange(len(ii)), best])
        nearest[ii] = edgeids
        tt = t[np.arange(len(ii)), best]
        bed[ii] = a[edgeids, 2] + tt * (b[edgeids, 2] - a[edgeids, 2])
    port = np.asarray([e['port'] for e in edges])[nearest]
    # The virtual inlet buffers are outside the physical basin. At a mouth
    # endpoint their rotated particle rows can approach Cartesian collar voxels.
    # Clear only those EXTERIOR collar columns; the wetted bed/footprint stays exact.
    sample_columns.clearance_columns = 0
    if groups:
        buffers = []
        for g in groups:
            aa, bb = np.asarray(g['a']), np.asarray(g['b'])
            tangent = (bb-aa)/g['length']
            n = g['seed_columns']
            ss = .5*(g['length']-(n-1)*dp) + np.arange(n)*dp
            for layer in range(4):
                buffers.append(aa[None,:2] + ss[:,None]*tangent[None,:2] - layer*dp*np.asarray(g['inward'])[:2])
        buffer_tree = cKDTree(np.concatenate(buffers))
        outside_ids = np.flatnonzero(~inside & (port == 0) & (distances < 8*dp))
        nearby, _ = buffer_tree.query(xy[outside_ids])
        clear = outside_ids[nearby < .71*dp]
        port[clear] = 1
        sample_columns.clearance_columns = len(clear)
    # Extend the solid collar under/above inlet buffers. It is outside the fluid basin.
    solid_outside = ~inside & (distances <= np.where(port > 0, 7.5 * dp, 4 * dp))
    relevant = inside | solid_outside
    return xy[relevant], bed[relevant], inside[relevant], port[relevant], solid_outside[relevant]


def write_particles(path, xy, bed, inside, ports, outside, dp, fluid):
    """Stream binary legacy VTK: no multi-million-point Python object list."""
    zmin = math.floor((bed.min() - 4 * dp) / dp)
    zmax = 0 if fluid else math.ceil(4 / dp)
    def planes():
        for k in range(zmin, zmax):
            z = (k + .5) * dp
            if fluid:
                mask = inside & (z > bed) & (z < 0)
            else:
                inbed = inside & (z <= bed) & (z > bed - 4 * dp)
                wall = outside & (z >= bed - 4 * dp) & ((ports == 0) | (z >= 0) | (z <= bed))
                # Match the native simulation ceiling: omit only dry rows above 4 m.
                mask = (inbed | wall) & (z <= 4.0)
            yield z, mask
    count = sum(int(mask.sum()) for _, mask in planes())
    temporary = path.with_suffix(path.suffix + '.part')
    with temporary.open('wb') as f:
        f.write(f'# vtk DataFile Version 3.0\nWB01 R4 particle samples\nBINARY\nDATASET POLYDATA\nPOINTS {count} double\n'.encode())
        for z, mask in planes():
            ids = np.flatnonzero(mask)
            for start in range(0, len(ids), 200000):
                ii = ids[start:start + 200000]
                p = np.column_stack((xy[ii], np.full(len(ii), z))).astype('>f8')
                f.write(p.tobytes())
        f.write(f'\nVERTICES {count} {2 * count}\n'.encode())
        for start in range(0, count, 200000):
            idx = np.arange(start, min(count, start + 200000), dtype='>i4')
            cells = np.column_stack((np.ones(len(idx), dtype=np.int32), idx)).astype('>i4')
            f.write(cells.tobytes())
        f.write(b'\n')
        f.flush()
        os.fsync(f.fileno())
        expected_size = f.tell()
    if temporary.stat().st_size != expected_size:
        raise IOError('Particle file was truncated while writing: ' + str(temporary))
    temporary.replace(path)
    return count


def build_xml(out, dp, end, groups, bounds, dtout):
    case = ET.Element('case')
    casedef = node(case, 'casedef')
    constants = node(casedef, 'constantsdef')
    node(constants, 'lattice', bound=1, fluid=1)
    xyz(constants, 'gravity', [0, 0, -9.81])
    for name, value in [('rhop0',1000),('rhopgradient',2),('gamma',7),('coefsound',20),('coefh',0.8660254037844386),('cflnumber',0.2)]:
        node(constants, name, value=value)
    node(constants, 'hswl', value=3.5, auto='false')
    node(constants, 'speedsystem', value=8, auto='false')
    node(constants, 'speedsound', value=120, auto='false')
    node(casedef, 'mkconfig', boundcount=200, fluidcount=50)
    geom = node(casedef, 'geometry')
    definition = node(geom, 'definition', dp=dp)
    xyz(definition, 'pointref', [0, 0, .5 * dp])
    xyz(definition, 'pointmin', bounds[0] - dp)
    xyz(definition, 'pointmax', bounds[1] + dp)
    main = node(node(geom, 'commands'), 'mainlist')
    node(main, 'setshapemode').text = 'dp | bound'
    node(main, 'setdrawmode', mode='full')
    for kind, filename in [('bound','boundary_particles.vtk'), ('fluid','fluid_particles.vtk')]:
        node(main, 'setmk' + kind, mk=0)
        node(node(main, 'drawfilevtk', file=filename), 'polyselec').text = 'points'
    execution = node(case, 'execution')
    special = node(execution, 'special')
    io = node(special, 'inout')
    node(io, 'memoryresize', size0=2, size=4)
    xyz(node(io, 'useboxlimit', value='true'), 'freecentre', [0, 40, -1.75])
    node(io, 'determlimit', value='1e+3')
    node(io, 'extrapolatemode', value=3)
    node(io, 'refillingrate', value=10)
    for index, group in enumerate(groups):
        zone = node(io, 'inoutzone', comment=f"{index}: C{group['port']:02d} actual aperture segment")
        node(zone, 'refilling', value=2)
        node(zone, 'inputtreatment', value=1)
        node(zone, 'layers', value=4)
        box = node(node(zone, 'zone3d'), 'box')
        a, b = np.asarray(group['a']), np.asarray(group['b'])
        length = group['length']
        # A cell-centered transverse lattice retains the source aperture plane.
        # Arbitrary length -> a last-center difference below dp/2, recorded in audit.
        nwidth = group['seed_columns']
        width = (nwidth - 1) * dp
        offset = .5 * (length - width)
        nz = group['seed_rows']
        xyz(box, 'point', [a[0] + offset, a[1], -1.75 - (nz - 1) * dp / 2])
        xyz(box, 'size', [width, 0, (nz - 1) * dp])
        xyz(box, 'direction', [0, 1, 0])
        # DualSPHysics MatrixRot(ang,axis1,axis2) uses CLOCKWISE positive
        # angles for a +Z axis (unlike MatrixRotZ). Negate standard atan2.
        angle = -math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        rotate = node(box, 'rotateaxis', angle=f'{angle:.15g}', anglesunits='degrees')
        xyz(rotate, 'point1', [a[0], a[1], 0])
        xyz(rotate, 'point2', [a[0], a[1], 1])
        impose = node(zone, 'imposevelocity', mode=3)
        meshdata = node(impose, 'meshdata', file=f"C{group['port']:02d}_velocity.csv")
        node(meshdata, 'magnitude', v='false')
        node(zone, 'imposerhop', mode=2)
        group.update(zone_index=index, seed_columns=nwidth, seed_rows=nz,
                     seed_area_m2=nwidth * nz * dp**2,
                     seed_area_fraction=nwidth * nz * dp**2 / group['area'])
    params = node(execution, 'parameters')
    values = dict(SavePosDouble=1, Boundary=1, StepAlgorithm=2, Kernel=2,
                  ViscoTreatment=2, Visco=1e-6, ViscoBoundFactor=1,
                  DensityDT=2, DensityDTvalue=.1, Shifting=0,
                  CoefDtMin=.01, DtIni=0, DtMin=0, DtAllParticles=1,
                  TimeMax=end, TimeOut=dtout, MinFluidStop=.98,
                  RhopOutMin=700, RhopOutMax=1300)
    for key, val in values.items():
        node(params, 'parameter', key=key, value=val)
    domain = node(params, 'simulationdomain')
    xyz(domain, 'posmin', bounds[0])
    xyz(domain, 'posmax', bounds[1])
    ET.indent(case)
    ET.ElementTree(case).write(out / 'WB01_Def.xml', encoding='utf-8', xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dp', type=float, default=.21875)
    parser.add_argument('--end', type=float, default=11.0)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--time-out', type=float, default=.05)
    parser.add_argument('--reference', type=Path, default=ROOT / 'reference')
    parser.add_argument('--geometry-only', action='store_true', help='Generate XML and physical audits, without particle files')
    args = parser.parse_args()
    if not .02 <= args.dp <= .23 or not 0 < args.end <= 100:
        parser.error('Use dp between .02 and .23 m, and an end time in (0,100] seconds.')
    dp, out, reference = args.dp, args.out.resolve(), args.reference.resolve()
    out.mkdir(parents=True, exist_ok=True)
    bed = np.load(reference / 'bed_plan.npz')
    points, triangles = bed['points'], bed['triangles']
    edges = json.loads((reference / 'boundary_edges.json').read_text())
    ports = json.loads((reference / 'ports.json').read_text())
    groups = port_groups(edges)
    configure_inlets(groups, dp)
    print(f'Exact archived bed: {len(triangles):,} triangles; 37 caissons -> {len(groups)} physical aperture segments.', flush=True)
    forcing = read_forcing(reference / 'U_openfoam')
    for i, table in forcing.items():
        write_mesh_csv(out / f'C{i:02d}_velocity.csv', table)
    bounds = [np.r_[points[:, :2].min(axis=0) - 9*dp, -3.5-5*dp],
              np.r_[points[:, :2].max(axis=0) + 9*dp, 4.0]]
    build_xml(out, dp, args.end, groups, bounds, args.time_out)
    tri = points[triangles]
    areas = np.abs(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[:, 2]) / 2
    volume = float(np.sum(areas * -tri[:, :, 2].mean(axis=1)))
    initial_counts = None
    if not args.geometry_only:
        print('Sampling original bed and wall footprint...', flush=True)
        columns = sample_columns(points, triangles, edges, dp, groups)
        fluid = write_particles(out / 'fluid_particles.vtk', *columns, dp, fluid=True)
        print(f'Fluid particles: {fluid:,}', flush=True)
        solid = write_particles(out / 'boundary_particles.vtk', *columns, dp, fluid=False)
        print(f'Solid particles: {solid:,}', flush=True)
        initial_counts = dict(fluid=fluid, solid=solid, total=fluid+solid)
    audits = []
    net = 0.
    for port in ports:
        i = int(port['id'])
        gs = [g for g in groups if g['port'] == i]
        direction = np.asarray(port['direction_unit'])
        projected = sum(g['area'] * np.dot(g['inward'], direction) for g in gs)
        relative = abs(projected / port['mesh_projected_area_m2'] - 1)
        if relative > 1e-8:
            raise ValueError(f"Port C{i:02d} exact projected area mismatch: {relative}")
        table = forcing[i]
        ts = np.r_[table[table[:, 0] < args.end, 0], args.end]
        us = np.column_stack([np.interp(ts, table[:, 0], table[:, k]) for k in (1, 2, 3)])
        area_vector = sum((g['area'] * np.asarray(g['inward']) for g in gs), np.zeros(3))
        q = us @ area_vector
        integrated = float(np.trapezoid(q, ts))
        net += integrated
        seed_projected = sum(g['seed_area_m2'] * np.dot(g['inward'], direction) for g in gs)
        audits.append(dict(port=i, segments=len(gs), exact_projected_area_m2=projected,
                           cfd_projected_area_m2=port['mesh_projected_area_m2'],
                           geometry_relative_error=relative,
                           discrete_seed_projected_area_m2=seed_projected,
                           discrete_seed_area_relative_error=seed_projected/projected-1,
                           integrated_prescribed_flux_m3=integrated,
                           velocity_table_rows=len(table), velocity_vectors_rotated=False))
    report = dict(schema='slablab-wb01-sph-build/1', dp_m=dp, end_s=args.end,
                  physical_model='DualSPHysics 5.4 single-phase WCSPH, 3D Lagrangian particles',
                  boundary_method='Four particle-thickness DBC solid shell; exact source surfaces sampled on a Cartesian lattice',
                  h_over_dp=1.5, kernel='Wendland', initial_water_level_m=0,
                  reference_water_volume_m3=volume, initial_counts=initial_counts,
                  sampled_water_volume_m3=None if initial_counts is None else initial_counts['fluid']*dp**3,
                  water_volume_relative_error=None if initial_counts is None else initial_counts['fluid']*dp**3/volume-1,
                  prescribed_net_inflow_to_end_m3=net,
                  expected_continuum_water_volume_at_end_m3=volume+net,
                  bounds=[v.tolist() for v in bounds], source_forcing='Verbatim piecewise-linear CFD U_openfoam table, converted to full XYZ meshdata',
                  port_count=37, inlet_zone_count=len(groups), ports=audits, groups=groups,
                  discrete_seed_area_error_min=min(p['discrete_seed_area_relative_error'] for p in audits),
                  discrete_seed_area_error_max=max(p['discrete_seed_area_relative_error'] for p in audits),
                  discrete_seed_area_error_weighted=sum(p['discrete_seed_projected_area_m2'] for p in audits)/sum(p['exact_projected_area_m2'] for p in audits)-1,
                  exterior_buffer_collar_columns_cleared=getattr(sample_columns, 'clearance_columns', None),
                  geometry_changed=False, damping_added=False, startup_relaxation_added=False,
                  cfd_sph_identical_equations=False, physical_validation=False,
                  limitations=['SPH particle sampling differs from the CFD mesh; discrete seed aperture errors are listed, not silently renormalized.',
                               'A plunging lip may emerge; it is not prescribed or guaranteed, and thicknesses smaller than several dp are unresolved.',
                               'Single-phase SPH does not resolve air compression, entrained bubble dynamics or multiphase impact pressure.',
                               'No claim of resolution convergence or completed production simulation.'],
                  source_sha256={n: hashlib.sha256((reference/n).read_bytes()).hexdigest() for n in ['bed_plan.npz','boundary_edges.json','ports.json','U_openfoam']})
    (out / 'build_report.json').write_text(json.dumps(report, indent=2))
    print(f'Wrote {out / "WB01_Def.xml"}; prescribed net inflow through {args.end:g}s = {net:.6f} m3.', flush=True)


if __name__ == '__main__':
    main()
