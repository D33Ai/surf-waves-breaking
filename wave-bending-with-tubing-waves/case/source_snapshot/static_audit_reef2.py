"""Read-only audit of Reef2 geometry; writes only a scratch audit JSON."""
from pathlib import Path
import json
import numpy as np
from scipy import ndimage
import geometry as g
from audit_builder_geometry import audit_damping

root=Path(__file__).resolve().parent
data=np.load(root/'geometry_grid_Reef2.npz')
prior=np.load(root/'geometry_grid.npz')
volume=json.loads((root/'geometry_volume_Reef2.json').read_text())
prior_volume=json.loads((root/'geometry_audit.json').read_text())
dx=float(data['x'][1]-data['x'][0]);bed=data['revised_bed'];wet=data['water'];domain=data['domain']
gy,gx=np.gradient(bed,dx);slope=np.hypot(gx,gy)
interior=ndimage.binary_erosion(wet)
labels,ncomponents=ndimage.label(wet)
_,ndomain=ndimage.label(domain)
loc=np.unravel_index(np.argmax(np.where(interior,slope,-1)),bed.shape)
same_grid=np.array_equal(data['x'],prior['x']) and np.array_equal(data['y'],prior['y'])
ix=np.arange(2,len(g.PENINSULA)-2,2)
pt=g.PENINSULA[ix]
tan=g.PENINSULA[ix+1]-g.PENINSULA[ix-1];tan/=np.linalg.norm(tan,axis=1)[:,None]
normal=np.column_stack((-tan[:,1],tan[:,0]))
progress=g.shore_progress(ix,np.zeros(len(ix)))
offset,depth,_=g.point_section(progress,pt[:,0],g.REVISED_CFG)
crest=pt+offset[:,None]*normal
f=g.features(crest[:,0],crest[:,1])
actual=-g.revised_from_features(f)
manifest_path=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002/cases/pilot_dp250_reef2/case_manifest.json')
manifest=json.loads(manifest_path.read_text())
out={
 'scope':'Static geometry, continuity and native case manifest audit. No solver launched and no runtime files modified.',
 'variant':'Reef2 shallower ledge and steeper front; forcing, offset and beach retained from Reef1',
 'revised_config':g.REVISED_CFG,
 'changed_parameters_from_Reef1':{'reefDepth_m':[1.4,1.0],'tailDepth_m':[1.1,.8],'faceSlope_rise_over_run':[1/6,.25]},
 'grid_spacing_m':dx,
 'basin_water_volume_m3':volume['revised_water_volume_m3'],
 'basin_water_volume_change_from_Reef1_m3':volume['revised_water_volume_m3']-prior_volume['revised_water_volume_m3'],
 'volume_excludes':'Recessed source chambers and native wall discretization',
 'domain':{'all_bed_finite':bool(np.isfinite(bed).all()),'domain_components':int(ndomain),'water_components':int(ncomponents),
   'same_grid_as_Reef1':same_grid,'same_domain_as_Reef1':bool(same_grid and np.array_equal(domain,prior['domain'])),
   'same_initial_water_plan_as_Reef1':bool(same_grid and np.array_equal(wet,prior['water'])),
   'minimum_bed_z_m':float(bed[domain].min()),'maximum_emerged_bed_z_m':float(bed[domain].max()),
   'beach_slope_rise_over_run':g.BEACH_SLOPE,'beach_crest_z_m':g.BEACH_CREST},
 'slopes':{'interior_water_percentiles':{str(p):float(np.percentile(slope[interior],p)) for p in (50,90,99,100)},
   'maximum_xy_m':[float(data['x'][loc[1]]),float(data['y'][loc[0]])],
   'note':'Retained return swales dominate the global maximum; finite differences exclude the outside-domain edge.'},
 'nominal_crest':{'samples':len(ix),'outside_original_basin_count':int(np.sum(~f['inside'])),
   'minimum_source_arc_clearance_m':float(f['gen']['d'].min()),
   'nominal_ledge_depth_range_m':[float(depth.min()),float(depth.max())],
   'actual_bed_depth_range_at_sampled_crest_m':[float(actual.min()),float(actual.max())],
   'note':'Far return-channel blending makes some actual local depths greater than the nominal ledge parameter.'},
 'damping':audit_damping(),
 'native_launched_case':{'manifest':str(manifest_path),'stage':manifest['stage'],'dp_m':manifest['dp_m'],
   'total_particles':manifest['generated_particles'],'fluid_particles':manifest['particle_counts']['Fluid'],
   'boundary_particles':manifest['generated_boundary'],'region':manifest['region'],
   'normal_audit':manifest['normal_audit'],'boundary_formulation':manifest['boundary_formulation']},
 'figures':['Geometry_Comparison_Reef2.png','Nose_Section_Reef2.png'],
 'assessment':'No new static geometry blocker found. Earlier breaking and two overturning lips require native event review.'
}
(root/'audit_Reef2.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
