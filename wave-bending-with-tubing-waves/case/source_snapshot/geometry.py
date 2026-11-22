"""Full-scale wave_bending_with_tubing_waves geometry candidate. Metres; x east/y north/z up, SWL z=0.

Baseline is a numerical port of retained carrierCode.js bathyAt, not a re-fit.
Revision parameters are exploratory, not an established barrel-wave design.
No solver is launched here. Requires only NumPy for geometry.
"""
from pathlib import Path
import json
import numpy as np

ROOT = Path(__file__).resolve().parent
BASELINE = ROOT / 'baseline'
GEO = json.loads((BASELINE / 'geometry.json').read_text())
CFG = json.loads((BASELINE / 'cfg.json').read_text())
REVISED_CFG = {**CFG, 'offset': 18.0, 'pointTaper': 0.10,
               'reefDepth': 1.0, 'tailDepth': .8, 'faceSlope': .25}
OUTLINE = np.asarray(GEO['outline'], dtype=float)
SOURCE_OUTLINE = np.vstack((OUTLINE[::4], OUTLINE[0]))
PENINSULA = OUTLINE[540:1125:4]
PEN_ARC = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(PENINSULA, axis=0), axis=1))]
NOSE_ARC = PEN_ARC[70]
CAISSONS = json.loads((BASELINE / 'ports.json').read_text())
GENERATOR_ARC = np.array([[c['x'], c['y']] for c in CAISSONS])
SOURCE_BOUNDS = tuple(GEO['bounds'])
BOUNDS = (SOURCE_BOUNDS[0]-12., SOURCE_BOUNDS[1]+12., SOURCE_BOUNDS[2]-12., SOURCE_BOUNDS[3]+12.)
BEACH_SLOPE = 1.0 / 8.0
BEACH_CREST = 1.35
BEACH_LANDWARD_EXTENT = BEACH_CREST / BEACH_SLOPE + 1.2
MIN_UNDAMPED_DISTANCE_BEHIND_CREST = 14.0


def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0., 1.)
    return t*t*(3.-2.*t)


def inside(x, y, polygon=OUTLINE):
    """Exact point-in-original-outline test (boundary convention is half open)."""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    yes = np.zeros(x.shape, bool)
    for a, b in zip(polygon, np.roll(polygon, 1, axis=0)):
        if b[1] == a[1]:
            continue
        cross = ((a[1] > y) != (b[1] > y)) & (x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])
        yes ^= cross
    return yes


def near(x, y, points):
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    best = np.full(x.shape, np.inf)
    px = np.zeros_like(x); py = np.zeros_like(x); index = np.zeros(x.shape, np.int32); frac = np.zeros_like(x)
    tx = np.zeros_like(x); ty = np.zeros_like(x)
    for i, (a, b) in enumerate(zip(points[:-1], points[1:])):
        dx, dy = b-a; l2 = dx*dx+dy*dy
        if l2 < 1.e-15:
            continue
        t = np.clip(((x-a[0])*dx+(y-a[1])*dy)/l2, 0., 1.)
        qx = a[0]+t*dx; qy = a[1]+t*dy
        d2 = (x-qx)**2+(y-qy)**2
        use = d2 < best
        best = np.where(use, d2, best); px = np.where(use, qx, px); py = np.where(use, qy, py)
        index = np.where(use, i, index); frac = np.where(use, t, frac)
        tx = np.where(use, dx/np.sqrt(l2), tx); ty = np.where(use, dy/np.sqrt(l2), ty)
    return {'d': np.sqrt(best), 'x': px, 'y': py, 'i': index, 't': frac, 'tx': tx, 'ty': ty}


def shore_progress(index, fraction):
    s = PEN_ARC[index]+fraction*(PEN_ARC[index+1]-PEN_ARC[index])
    return np.clip(np.where(s < NOSE_ARC, (NOSE_ARC-s)/NOSE_ARC,
        (s-NOSE_ARC)/(PEN_ARC[-1]-NOSE_ARC)), 0., 1.)


def features(x, y):
    """Vectorized source geometry features, reusable across baseline/revised beds."""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    edge = near(x, y, SOURCE_OUTLINE)
    pen = near(x, y, PENINSULA)
    gen = near(x, y, GENERATOR_ARC)
    weighted = np.zeros_like(x); weight = np.zeros_like(x)
    for i, (a, b) in enumerate(zip(PENINSULA[:-1], PENINSULA[1:])):
        dx, dy = b-a; l2 = dx*dx+dy*dy
        if l2 < 1.e-15:
            continue
        t = np.clip(((x-a[0])*dx+(y-a[1])*dy)/l2, 0., 1.)
        dist = np.hypot(x-a[0]-t*dx, y-a[1]-t*dy)
        delta = np.maximum(0., dist-pen['d'])
        w = np.sqrt(l2)*np.exp(-(delta/.65)**2)*(1.-smooth(1., 1.5, delta))
        weighted += w*shore_progress(i, t); weight += w
    progress = weighted / np.maximum(weight, 1.e-300)
    source_inside = inside(x, y, SOURCE_OUTLINE[:-1])
    exact_inside = inside(x, y)
    shore_signed = np.where(exact_inside, pen['d'], -pen['d'])
    nearest_is_peninsula = pen['d'] <= edge['d'] + 1.e-6
    # Left normal points waterward along the peninsula portion of the outline.
    pnx = -pen['ty']; pny = pen['tx']
    return {'x': x, 'y': y, 'edge': edge, 'pen': pen, 'gen': gen, 'progress': progress,
        'inside': exact_inside, 'source_inside': source_inside,
        'signed_pen_distance': shore_signed, 'nearest_is_peninsula': nearest_is_peninsula,
        'pen_waterward_nx': pnx, 'pen_waterward_ny': pny}


def point_section(progress, x, cfg=CFG):
    q = smooth(.08, .88, progress)
    west = 1.-smooth(-4., 4., x)
    offset = cfg['offset']*(1.-cfg.get('pointTaper', .18)*q)
    offset += cfg.get('westBendOffset', 0.)*west*np.exp(-((progress-.42)/.23)**2)
    offset += cfg.get('peakExtension', 8.)*(1.-smooth(.08, .65, progress))
    depth = cfg['reefDepth']+(cfg.get('tailDepth', 1.05)-cfg['reefDepth'])*q
    depth += cfg.get('midDepthLift', 0.)*np.exp(-((progress-.28)/.17)**2)
    hollow = np.exp(-((progress-.12)/.17)**2)+.75*np.exp(-((progress-.63)/.13)**2)
    slope = cfg['faceSlope']*(1.-cfg.get('characterMix', .6)*.55*(1.-np.clip(hollow, 0., 1.)))
    return offset, depth, slope


def depth_from_features(f, cfg=CFG):
    """Exact retained Reef Peak depth evaluator, including original 0.10 m wet edge."""
    d, dp, p, x = f['edge']['d'], f['pen']['d'], f['progress'], f['x']
    O, D, slope = point_section(p, x, cfg)
    drop = np.maximum(2., np.minimum(cfg.get('leeDrop', 4.), O*.24))
    ledge = np.maximum(1., np.minimum(cfg.get('reefLedge', 10.), O-drop-9.))
    inward = O-dp
    face = np.minimum(cfg['deep'], D+np.maximum(0., dp-O)*slope)
    sharp = face+(D-face)*smooth(-.8, .8, inward)
    back = smooth(ledge, ledge+drop, inward)*cfg.get('pocketBlend', 1.)
    pocket = np.maximum(D, cfg.get('pocketDepth', 2.5))
    reef = sharp+(pocket-sharp)*back
    reef = .10+(reef-.10)*smooth(.15, 6., dp)
    outlet = smooth(.82, .98, p)*cfg.get('sideOutlet', 1.)*smooth(1.5, 5., dp)*(1.-smooth(O+5., O+13., dp))
    reef = np.maximum(reef, cfg.get('returnDepth', 3.)*outlet)
    h = np.minimum(cfg['deep'], .10+d*.45)
    influence = 1.-smooth(O+np.maximum(10., (cfg['deep']-D)/slope), O+np.maximum(16., (cfg['deep']-D)/slope)+5., dp)
    h += (np.minimum(cfg['deep'], reef)-h)*influence
    channel = smooth(1.3, 4.5, d)*(1.-smooth(8., 13., d))
    h = np.where(dp > d+8., np.maximum(h, cfg['returnDepth']*channel), h)
    h += (cfg['deep']-h)*(1.-smooth(3., 9., f['gen']['d']))
    return np.clip(h, .10, cfg['deep'])


def revised_from_features(f):
    """New z of bed: extended reef plus a continuous 1:8 emerged peninsula beach.

    A smooth minimum caps the original recovery trough with the beach ramp.
    The ramp reaches z=+1.35m inland; there is no vertical peninsula sidewall.
    Outside the returned domain mask bed values must not create fluid/solid.
    """
    h = depth_from_features(f, REVISED_CFG)
    beach_depth = f['signed_pen_distance']*BEACH_SLOPE
    # Smooth minimum across a 0.20m vertical blend; exact ramp away from join.
    k = .20
    blend = np.maximum(k-np.abs(h-beach_depth), 0.)/k
    h = np.minimum(h, beach_depth) - .25*k*blend*blend
    h = np.maximum(h, -BEACH_CREST)
    # Smooth emergence at the final 0.8m before plateau (no height discontinuity).
    d = f['signed_pen_distance']
    a = -BEACH_CREST/BEACH_SLOPE
    t = smooth(a, a+.8, d)
    h = np.where(d < a+.8, -BEACH_CREST+(h+BEACH_CREST)*t, h)
    return -h


def classify_from_features(f):
    z = revised_from_features(f)
    beach_extension = (~f['inside']) & f['nearest_is_peninsula'] & (f['pen']['d'] <= BEACH_LANDWARD_EXTENT)
    domain = f['inside'] | beach_extension
    return {'domain': domain, 'initial_water': f['inside'] & (z < 0.),
        'emerged_beach': domain & (z >= 0.),
        'peninsula_beach': domain & f['nearest_is_peninsula'],
        'outer_wall_candidate': f['inside'] & (~f['nearest_is_peninsula']) & (f['edge']['d'] < .25),
        'peninsula_vertical_wall': np.zeros(f['x'].shape, bool)}


def damping_from_features(f):
    """Proposed numerical momentum sponge mask; no water/mass is removed.

    Zero throughout a >=14m strip shoreward of the nominal reef crest.
    Alongshore normal/tangent factors must be supported explicitly by solver;
    this function itself is not a DualSPHysics configuration or porous model.
    """
    O, _, _ = point_section(f['progress'], f['x'], REVISED_CFG)
    width = np.maximum(.5, np.minimum(10., O-MIN_UNDAMPED_DISTANCE_BEHIND_CREST))
    water_distance = np.maximum(0., f['signed_pen_distance'])
    weight = (1.-smooth(0., width, water_distance))**2
    weight *= (1.-smooth(0., 2., f['pen']['d']-f['edge']['d']))
    weight *= classify_from_features(f)['domain']
    return {'weight': weight, 'width_m': width,
        'normal_linear_s_inverse': 3.0*weight,
        'tangent_linear_s_inverse': .08*weight,
        'normal_x': f['pen_waterward_nx'], 'normal_y': f['pen_waterward_ny'],
        'interpretation': 'Uncalibrated numerical momentum absorber; no mass sink; not resolved porous beach.'}


def bed(x, y, variant='revised'):
    f = features(x, y)
    return -depth_from_features(f) if variant == 'baseline' else revised_from_features(f)


def masks(x, y):
    return classify_from_features(features(x, y))


def bed_normals(x, y, epsilon=.05):
    """Upward normal. Prefer np.gradient on regular bed grids for bulk generation."""
    dx = (bed(np.asarray(x)+epsilon, y)-bed(np.asarray(x)-epsilon, y))/(2.*epsilon)
    dy = (bed(x, np.asarray(y)+epsilon)-bed(x, np.asarray(y)-epsilon))/(2.*epsilon)
    norm = np.sqrt(1.+dx*dx+dy*dy)
    return np.stack((-dx/norm, -dy/norm, 1./norm), axis=-1)


def caisson_segments():
    """Effective arc bays, original inward normals and unmodified source pulse data.

    Internal segment endpoints are adjacent centre midpoints; end bays extend
    half the source pitch. Forcing must be normalized by actual projected area.
    No OpenFOAM mesh-specific static_speed_multiplier is carried over.
    """
    centers = GENERATOR_ARC
    rows = []
    for i, c in enumerate(CAISSONS):
        n = np.array([c['nx'], c['ny']], float); n /= np.linalg.norm(n)
        tangent = np.array([-n[1], n[0]])
        p0 = .5*(centers[i-1]+centers[i]) if i else centers[i]-.5*c['pitch']*tangent
        p1 = .5*(centers[i]+centers[i+1]) if i+1 < len(centers) else centers[i]+.5*c['pitch']*tangent
        rows.append({'id': c['id'], 'center': centers[i].tolist(), 'start': p0.tolist(),
            'end': p1.tolist(), 'inward_normal': n.tolist(), 'pitch_m': c['pitch'],
            'delay_s': c['delay'], 'amplitude_m_s': c['amp'], 'push_s': CFG['push'],
            'refill_s': CFG['refill'], 'reference_depth_m': CFG['deep'],
            'reference_area_m2': c['pitch']*CFG['deep']})
    return rows


def source_normal_velocity(time_s):
    """Source effective velocity command, m/s; final axis is all 37 source bays.

    A piston driver should preserve the reference discharge by dividing by its
    actual projected wetted area, rather than reusing native-mesh multipliers.
    """
    t = np.asarray(time_s, float)[..., None]
    tau = t-np.array([c['delay'] for c in CAISSONS])
    amp = np.array([c['amp'] for c in CAISSONS])
    push, refill = CFG['push'], CFG['refill']
    out = np.zeros_like(tau)
    out = np.where((tau>0)&(tau<push), amp*np.sin(np.pi*np.clip(tau,0,push)/push)**2, out)
    out = np.where((tau>=push)&(tau<push+refill),
        -amp*push/refill*np.sin(np.pi*np.clip(tau-push,0,refill)/refill)**2, out)
    return out


def source_piston_displacement(time_s):
    """Integral of source command; equivalent stroke for reference-area piston.

    Exact primitive, not an assertion that a piston reproduces caisson physics.
    Displacement returns to zero at each bay's end of refill.
    """
    t = np.asarray(time_s, float)[..., None]
    tau = t-np.array([c['delay'] for c in CAISSONS])
    amp = np.array([c['amp'] for c in CAISSONS])
    push, refill = CFG['push'], CFG['refill']
    a = np.clip(tau,0.,push); b = np.clip(tau-push,0.,refill)
    integ_push = .5*a-push/(4.*np.pi)*np.sin(2.*np.pi*a/push)
    integ_refill = .5*b-refill/(4.*np.pi)*np.sin(2.*np.pi*b/refill)
    return amp*(integ_push-push/refill*integ_refill)


def metadata():
    return {'units': 'm', 'axes': 'x east, y north, z up', 'still_water_z_m': 0.,
        'source_bounds_xy_m': SOURCE_BOUNDS, 'sampling_bounds_xy_m': BOUNDS,
        'baseline_cfg': CFG, 'revised_cfg': REVISED_CFG,
        'beach_slope': BEACH_SLOPE, 'beach_crest_z_m': BEACH_CREST,
        'beach_landward_extent_m': BEACH_LANDWARD_EXTENT,
        'min_undamped_distance_behind_nominal_crest_m': MIN_UNDAMPED_DISTANCE_BEHIND_CREST,
        'source_note': 'Original CFD sidewalls rigid/no-slip; its carrier-model shore damping was omitted.',
        'limitation': 'Geometry candidate and numerical absorber, not validated event or calibrated porous beach.'}
