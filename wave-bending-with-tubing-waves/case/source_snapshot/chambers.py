"""37 separate recessed hydraulic pistons for the wave_bending_with_tubing_waves candidate.

All coordinates and displacements are metres. A chamber's local u axis is the
retained inward caisson normal; v is its perpendicular. This is a hydraulic
piston replacement of the effective water-side forcing, not pneumatic machinery.
The source sinusoidal pulse and displaced reference volume are retained.
The current candidate removes the eastern phase-delay bump; see metadata.
"""
from pathlib import Path
import json
import numpy as np

ROOT = Path(__file__).resolve().parent
PORTS = json.loads((ROOT / 'baseline' / 'ports.json').read_text())
CFG = json.loads((ROOT / 'baseline' / 'cfg.json').read_text())
CENTERS = np.array([[p['x'], p['y']] for p in PORTS], dtype=float)
NORMALS = np.array([[p['nx'], p['ny']] for p in PORTS], dtype=float)
NORMALS /= np.linalg.norm(NORMALS, axis=1)[:, None]
REFERENCE_NORMALS = NORMALS.copy()
NORMAL_ROTATIONS_DEG = np.zeros(len(PORTS))
NORMAL_ROTATIONS_DEG[28:] = [2.,4.,6.,8.,10.,12.,12.,10.,8.]
angle = np.deg2rad(NORMAL_ROTATIONS_DEG)
NORMALS = np.column_stack((REFERENCE_NORMALS[:,0]*np.cos(angle)-REFERENCE_NORMALS[:,1]*np.sin(angle),
                          REFERENCE_NORMALS[:,0]*np.sin(angle)+REFERENCE_NORMALS[:,1]*np.cos(angle)))
TANGENTS = np.column_stack((-NORMALS[:, 1], NORMALS[:, 0]))
PITCH = np.array([p['pitch'] for p in PORTS], dtype=float)
WIDTHS = PITCH - .50
# The retained normals turn sharply here. Nominal rectangles overlap behind
# the mouth. Narrow these channels rather than tapering a translating seal.
WIDTHS[33:36] = 2.30
REAR_U = -7.0
MOUTH_U = .70
DEPTH = float(CFG['deep'])
PUSH = float(CFG['push'])
REFILL = float(CFG['refill'])
AMPLITUDES = np.array([p['amp'] for p in PORTS], dtype=float)
REFERENCE_DELAYS = np.array([p['delay'] for p in PORTS], dtype=float)
DELAYS = REFERENCE_DELAYS.copy()
FORCING_REVISION = 'east_linear_phase_and_gentle_aim'
# Controlled phase-only candidate: retain the loaded 0.18 s/bay east base
# sequence and remove its inherited local delay bump. No stroke/volume change.
DELAYS[19:] = .18 * np.arange(1, 19)
AREA_MULTIPLIERS = PITCH / WIDTHS
PISTON_SIDE_OVERLAP = .10
if CFG.get('prePull', 0) or CFG.get('preFraction', 0):
    raise ValueError('This candidate requires the retained zero-prepull source.')


def polygon(i, umin=REAR_U, umax=MOUTH_U, side_extension=0.):
    """Counterclockwise rectangle corners; i is a zero-based chamber index."""
    half = .5*WIDTHS[i] + side_extension
    uv = np.array([[umin, -half], [umax, -half], [umax, half], [umin, half]])
    return CENTERS[i] + uv[:, :1]*NORMALS[i] + uv[:, 1:]*TANGENTS[i]


def bounds(dp=.25, wall_margin=0.):
    """XY [xmin,xmax,ymin,ymax], including the complete initial piston support."""
    p = np.vstack([polygon(i, REAR_U-4*dp, MOUTH_U, PISTON_SIDE_OVERLAP)
                   for i in range(len(PORTS))])
    return [float(p[:, 0].min()-wall_margin), float(p[:, 0].max()+wall_margin),
            float(p[:, 1].min()-wall_margin), float(p[:, 1].max()+wall_margin)]


def classify(x, y, dp):
    """Classify broadcast XY arrays on the caller's common Cartesian lattice.

    chamber_id: -1 or 0..36 for the geometric clear channel water plan.
    moving_id: -1 or 0..36 for its initial four-dp-thick moving piston cloud.
    pnormal: unit XYZ inward normal at moving points (zero elsewhere).
    normal_to_piston_face: vector from a piston point to its physical front.
    u / axial: local axial coordinate for water OR moving points, NaN elsewhere.
    water_centres is an optional dp/2-clearance mask for initialization; `domain`
    and `water_plan` retain the exact geometric opening for union with the pool.

    Side extensions overlap fixed solid separators by 0.10m to seal the ends.
    The caller removes fixed particles coincident with the initial moving cloud.
    Z clipping, floor, top clearance, and moving mk assignment remain caller-owned.
    """
    if not (0 < dp <= .25):
        raise ValueError('Audited support spacing range is 0 < dp <= 0.25m.')
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    cid = np.full(x.shape, -1, np.int16)
    mid = np.full(x.shape, -1, np.int16)
    uu = np.full(x.shape, np.nan)
    vv = np.full(x.shape, np.nan)
    pn = np.zeros(x.shape + (3,))
    nf = np.zeros_like(pn)
    clear = np.zeros(x.shape, bool)
    for i in range(len(PORTS)):
        dx, dy = x-CENTERS[i, 0], y-CENTERS[i, 1]
        u = dx*NORMALS[i, 0] + dy*NORMALS[i, 1]
        v = dx*TANGENTS[i, 0] + dy*TANGENTS[i, 1]
        water = (u > REAR_U) & (u <= MOUTH_U) & (np.abs(v) < WIDTHS[i]/2)
        move = (u >= REAR_U-4*dp) & (u <= REAR_U) & (np.abs(v) <= WIDTHS[i]/2+PISTON_SIDE_OVERLAP)
        if np.any(water & (cid >= 0)) or np.any(move & (mid >= 0)):
            raise RuntimeError('Intersecting chamber or initial moving-piston clouds.')
        cid[water] = i
        mid[move] = i
        member = water | move
        uu[member], vv[member] = u[member], v[member]
        clear |= water & (u >= REAR_U+dp/2) & (np.abs(v) <= WIDTHS[i]/2-dp/2)
        pn[move, :2] = NORMALS[i]
        nf[move, :2] = (REAR_U-u[move])[..., None]*NORMALS[i]
    if np.any((cid >= 0) & (mid >= 0)):
        raise RuntimeError('A moving piston intersects another clear channel.')
    return {'chamber_id': cid, 'moving_id': mid, 'axial': uu, 'u': uu, 'v': vv,
            'chamber': cid >= 0, 'domain': cid >= 0, 'water_plan': cid >= 0,
            'water_centres': clear, 'pnormal': pn, 'normal_to_piston_face': nf,
            'bounds': bounds(dp), 'bed_z_m': -DEPTH}


def _integral_sin2(t, duration):
    q = np.clip(np.asarray(t, float), 0., duration)
    return .5*q - duration/(4*np.pi)*np.sin(2*np.pi*q/duration)


def displacement(t, i=None):
    """Inward displacement from the initial plane; scalar i or final axis37."""
    ii = slice(None) if i is None else i
    tt = np.asarray(t, float)
    tau = (tt[..., None] if i is None else tt)-DELAYS[ii]
    pulse = _integral_sin2(tau, PUSH) - PUSH/REFILL*_integral_sin2(tau-PUSH, REFILL)
    return AMPLITUDES[ii]*AREA_MULTIPLIERS[ii]*pulse


def velocity(t, i=None):
    ii = slice(None) if i is None else i
    tt = np.asarray(t, float)
    tau = (tt[..., None] if i is None else tt)-DELAYS[ii]
    push = np.where((tau > 0.) & (tau < PUSH), np.sin(np.pi*tau/PUSH)**2, 0.)
    pull = np.where((tau > PUSH) & (tau < PUSH+REFILL),
                    PUSH/REFILL*np.sin(np.pi*(tau-PUSH)/REFILL)**2, 0.)
    return AMPLITUDES[ii]*AREA_MULTIPLIERS[ii]*(push-pull)


def motion_table(i, end_s=13., interval_s=.0025):
    """Return t,dx,dy,dz absolute displacements relative to the initial cloud.

    Exact pulse breakpoints are added to a regular time grid. Native mvfile
    XML must select these position columns, not interpret them as velocities.
    """
    t = np.arange(0., end_s, interval_s)
    special = [0., end_s, DELAYS[i], DELAYS[i]+PUSH, DELAYS[i]+PUSH+REFILL]
    t = np.unique(np.r_[t, [v for v in special if 0 <= v <= end_s]])
    s = displacement(t, i)
    return np.column_stack((t, s*NORMALS[i, 0], s*NORMALS[i, 1], np.zeros_like(t)))


def write_motion_files(out, end=13., dt=.002):
    """Write native mvfile position tables; return compact provenance metadata."""
    out = Path(out)
    rows = []
    max_relative_volume_error = 0.
    for i in range(len(PORTS)):
        table = motion_table(i, end_s=end, interval_s=dt)
        path = out / f'Motion_{i:02d}.dat'
        if path.exists():
            raise FileExistsError('Preserving existing motion table: '+str(path))
        np.savetxt(path, table, fmt='%.12g', delimiter=' ')
        # Displacement at the exact end-of-push knot preserves the continuous
        # reference push integral, even when the ordinary sampling grid misses it.
        pushend = float(DELAYS[i]+PUSH)
        if pushend <= end:
            at = np.flatnonzero(np.isclose(table[:, 0], pushend, rtol=0, atol=1.e-11))
            actual_volume = float((table[at[0], 1:3] @ NORMALS[i])*WIDTHS[i]*DEPTH)
            reference = float(PITCH[i]*DEPTH*AMPLITUDES[i]*PUSH/2)
            max_relative_volume_error = max(max_relative_volume_error, abs(actual_volume/reference-1.))
        rows.append({'index': i, 'file': path.name, 'rows': len(table),
                     'final_inward_displacement_m': float(displacement(end, i))})
    return {'format': 'ASCII whitespace columns time_s, dx_m, dy_m, dz_m; relative absolute positions',
            'motion_interpretation': 'Native mvfile positions; no velocities in these files.',
            'regular_interval_s': dt, 'end_s': end, 'exact_pulse_knots_added': True,
            'initial_displacement_m': [0., 0., 0.],
            'maximum_push_volume_relative_error_before_text_roundtrip': max_relative_volume_error,
            'files': rows}


def metadata():
    rows = []
    for i, source in enumerate(PORTS):
        area = WIDTHS[i]*DEPTH
        ref = PITCH[i]*DEPTH
        stroke = AMPLITUDES[i]*AREA_MULTIPLIERS[i]*PUSH/2
        rows.append({'id': int(source['id']), 'index': i, 'center_xy_m': CENTERS[i].tolist(),
                     'center': CENTERS[i].tolist(), 'normal': NORMALS[i].tolist(),
                     'rear_distance_m': -REAR_U,
                     'inward_normal_xy': NORMALS[i].tolist(), 'width_m': float(WIDTHS[i]),
                     'retained_reference_normal_xy': REFERENCE_NORMALS[i].tolist(),
                     'eastward_rotation_deg': float(NORMAL_ROTATIONS_DEG[i]),
                     'reference_pitch_m': float(PITCH[i]), 'area_m2': float(area),
                     'reference_area_m2': float(ref), 'velocity_multiplier': float(ref/area),
                     'source_delay_s': float(DELAYS[i]), 'source_amp_m_s': float(AMPLITUDES[i]),
                     'retained_reference_delay_s': float(REFERENCE_DELAYS[i]),
                     'delay_change_s': float(DELAYS[i]-REFERENCE_DELAYS[i]),
                     'peak_displacement_m': float(stroke),
                     'minimum_front_to_mouth_m': float(MOUTH_U-REAR_U-stroke),
                     'reference_push_volume_m3': float(ref*AMPLITUDES[i]*PUSH/2),
                     'piston_push_volume_m3': float(area*stroke),
                     'narrowed_for_nonintersection': bool(33 <= i <= 35)})
    return {'model': '37 independent recessed translating hydraulic pistons',
            'forcing_revision': FORCING_REVISION,
            'timing_change': 'West and centre unchanged; east bays20–37 use0.18*(bay-19)s, removing inherited phaseBend delay bump.',
            'direction_change': 'Bays29–37 rotate eastward by2,4,6,8,10,12,12,10,8degrees; centres, apertures, amplitudes and strokes retained.',
            'count': len(rows), 'depth_m': DEPTH, 'rear_plane_u_m': REAR_U,
            'mouth_u_m': MOUTH_U, 'piston_thickness_dp': 4,
            'piston_lateral_solid_overlap_m': PISTON_SIDE_OVERLAP,
            'push_duration_s': PUSH, 'refill_duration_s': REFILL,
            'pulse': 'source amp*sin² push; negative amp*push/refill*sin² refill',
            'area_normalization': 'source pitch*depth / actual clear width*depth',
            'old_mesh_static_speed_multiplier_used': False, 'chambers': rows,
            'limitations': ['Effective hydraulic forcing, not resolved pneumatic machinery.',
                           'Ports34–36 narrowed to2.30m to keep recessed channels separate.',
                           'Reference volume is a continuum target; discrete forcing and emitted wave require pilot measurement.',
                           'Travel through the new7m chambers changes the emitted-wave response.',
                           'Eastern firing delays are a phase-screen design candidate; emitted-wave improvement must be measured.']}


def _sat_overlap(a, b, axes):
    return min(min(np.max(a@q), np.max(b@q))-max(np.min(a@q), np.min(b@q)) for q in axes)


def _polygon_distance(a, b):
    best = np.inf
    for p, edges in [(a, b), (b, a)]:
        for q, r in zip(edges, np.roll(edges, -1, axis=0)):
            dr = r-q
            t = np.clip((p-q)@dr/(dr@dr), 0., 1.)
            best = min(best, float(np.min(np.linalg.norm(p-q-t[:, None]*dr, axis=1))))
    return best


def audit(dp_values=(.25, .10), dense_spacing=.05):
    """Exact rectangle intersection, dense planar classification, and volume audit."""
    import geometry
    fluid = [polygon(i) for i in range(len(PORTS))]
    collisions = []
    smallest_gap = np.inf
    for i in range(len(PORTS)):
        for j in range(i+1, len(PORTS)):
            axes = [NORMALS[i], TANGENTS[i], NORMALS[j], TANGENTS[j]]
            if _sat_overlap(fluid[i], fluid[j], axes) > 1.e-10:
                collisions.append([i+1, j+1])
            else:
                smallest_gap = min(smallest_gap, _polygon_distance(fluid[i], fluid[j]))
    moving_checks = []
    for dp in dp_values:
        moving = [polygon(i, REAR_U-4*dp, REAR_U, PISTON_SIDE_OVERLAP) for i in range(len(PORTS))]
        bad = []
        fluid_hits = []
        # Swept supports over all possible stroke envelopes: stronger than a
        # single initial-state test; asynchronous piston timing is irrelevant.
        strokes = AMPLITUDES*AREA_MULTIPLIERS*PUSH/2
        swept = [polygon(i, REAR_U-4*dp, REAR_U+strokes[i], PISTON_SIDE_OVERLAP)
                 for i in range(len(PORTS))]
        for i in range(len(PORTS)):
            for j in range(i+1, len(PORTS)):
                axes = [NORMALS[i], TANGENTS[i], NORMALS[j], TANGENTS[j]]
                if _sat_overlap(swept[i], swept[j], axes) > 1.e-10:
                    bad.append([i+1, j+1])
            for j in range(len(PORTS)):
                if i != j and _sat_overlap(swept[i], fluid[j],
                        [NORMALS[i], TANGENTS[i], NORMALS[j], TANGENTS[j]]) > 1.e-10:
                    fluid_hits.append([i+1, j+1])
        moving_checks.append({'dp_m': dp, 'support_thickness_m': 4*dp,
                              'swept_piston_collision_pairs': bad,
                              'swept_piston_other_clear_channel_intersections': fluid_hits,
                              'constant_clear_channel_width_m_min': float(WIDTHS.min()),
                              'lateral_piston_overlap_with_solid_separator_m': PISTON_SIDE_OVERLAP})
    points_checked = 0
    minimum_mouth_water_fraction = 1.
    for i in range(len(PORTS)):
        u = np.arange(REAR_U+dense_spacing/2, MOUTH_U, dense_spacing)
        v = np.arange(-WIDTHS[i]/2+dense_spacing/2, WIDTHS[i]/2, dense_spacing)
        U, V = np.meshgrid(u, v, indexing='ij')
        xy = CENTERS[i]+U.ravel()[:, None]*NORMALS[i]+V.ravel()[:, None]*TANGENTS[i]
        result = classify(xy[:, 0], xy[:, 1], min(dp_values))
        if not np.all(result['chamber_id'] == i):
            raise AssertionError('Dense clear channel classification failed.')
        points_checked += len(xy)
        mouth = CENTERS[i]+MOUTH_U*NORMALS[i]+np.linspace(-WIDTHS[i]/2, WIDTHS[i]/2, 101)[:, None]*TANGENTS[i]
        minimum_mouth_water_fraction = min(minimum_mouth_water_fraction,
            float(geometry.inside(mouth[:, 0], mouth[:, 1]).mean()))
    info = metadata()
    rows = info['chambers']
    maxstroke = max(r['peak_displacement_m'] for r in rows)
    minclear = min(r['minimum_front_to_mouth_m'] for r in rows)
    volume_error = max(abs(r['piston_push_volume_m3']-r['reference_push_volume_m3']) for r in rows)
    result = {'passed': not collisions and not any(x['swept_piston_collision_pairs'] or x['swept_piston_other_clear_channel_intersections'] for x in moving_checks)
              and maxstroke < 6. and minclear > 1. and minimum_mouth_water_fraction == 1. and volume_error < 1.e-10,
              'clear_channel_collision_pairs': collisions,
              'minimum_exact_clear_channel_separation_m': float(smallest_gap),
              'moving_checks': moving_checks, 'dense_spacing_m': dense_spacing,
              'dense_points_checked': points_checked, 'mouth_inside_original_basin_fraction_min': minimum_mouth_water_fraction,
              'maximum_piston_stroke_m': maxstroke, 'minimum_piston_front_to_mouth_m': minclear,
              'maximum_push_volume_difference_m3': volume_error,
              'full_cycle_final_displacement_abs_max_m': float(np.abs(displacement(float(DELAYS.max()+PUSH+REFILL+1))).max()),
              'scope': 'Geometry/kinematics only; no CFD or emitted-wave validation.'}
    return result


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
