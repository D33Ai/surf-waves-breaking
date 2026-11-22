"""Stream a separate, full-scale GPU SPH wave_bending_with_tubing_waves initial case."""
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
from pathlib import Path
import argparse, hashlib, json, math, subprocess, xml.etree.ElementTree as ET
import numpy as np
from scipy import ndimage
import geometry as geo
import chambers

DEPTH=3.5
WALL_TOP=4.5
DOMAIN_TOP=8.0

def tag(parent,tag_name,**attrs):
    return ET.SubElement(parent,tag_name,{k:str(v) for k,v in attrs.items()})

def point(parent,name,xyz,**attrs):
    return tag(parent,name,x=xyz[0],y=xyz[1],z=xyz[2],**attrs)

def prepare_grid(dp):
    bounds=geo.BOUNDS
    xs=np.arange(math.floor(bounds[0]/dp),math.ceil(bounds[1]/dp)+1)*dp
    ys=np.arange(math.floor(bounds[2]/dp),math.ceil(bounds[3]/dp)+1)*dp
    X,Y=np.meshgrid(xs,ys,indexing='xy')
    x,y=X.ravel(),Y.ravel()
    bed=np.empty(len(x)); domain=np.empty(len(x),bool)
    for start in range(0,len(x),100000):
        sl=slice(start,min(len(x),start+100000))
        f=geo.features(x[sl],y[sl])
        bed[sl]=geo.revised_from_features(f)
        domain[sl]=geo.classify_from_features(f)['domain']
        print(json.dumps({'geometry_columns':sl.stop,'total':len(x)}),flush=True)
    ch=chambers.classify(x,y,dp)
    # The chamber module keeps moving solids behind the initial piston plane.
    channel=ch['chamber_id']>=0
    moving=ch['moving_id']
    domain |= channel
    domain &= moving<0
    # A Cartesian lattice cuts oblique seal planes at arbitrary offsets. Keep
    # water centres at least half a spacing from the physical moving front and
    # separator faces, while retaining the solid construction domain unchanged.
    fluid_plan=domain & ((~channel) | ch['water_centres'])
    bed[channel | (moving>=0)]=-DEPTH
    shape=X.shape
    outside_distance,nearest=ndimage.distance_transform_edt(~domain.reshape(shape),sampling=dp,return_indices=True)
    wall=(~domain)&(outside_distance.ravel()<=4.1*dp)&(moving<0)
    nearest_flat=(nearest[0]*shape[1]+nearest[1]).ravel()
    # Extend sampled bed through the solid halo before differentiating; otherwise
    # unrelated dry-land values create fictitious gradients in outer layers.
    bed[~domain]=bed[nearest_flat[~domain]]
    # Rectangular-piston backing and wall floors use the fixed chamber bottom.
    floor_plan=domain | wall | (moving>=0)
    nearest_x=x[nearest_flat]; nearest_y=y[nearest_flat]
    wx=nearest_x-x; wy=nearest_y-y
    d=np.hypot(wx,wy)
    scale=np.maximum(d-dp*.5,dp*.1)/np.maximum(d,1.e-20)
    wx*=scale; wy*=scale
    gy,gx=np.gradient(bed.reshape(shape),dp,edge_order=2)
    gx=gx.ravel();gy=gy.ravel()
    gx[~domain]=gx[nearest_flat[~domain]]
    gy[~domain]=gy[nearest_flat[~domain]]
    thickness=4*dp*np.sqrt(1.+gx*gx+gy*gy)
    bottom=float(np.min((bed-thickness)[floor_plan]))
    out=dict(x=x,y=y,xs=xs,ys=ys,shape=shape,bed=bed,domain=domain,fluid_plan=fluid_plan,wall=wall,
             moving_id=moving,floor_plan=floor_plan,gx=gx,gy=gy,
             floor_thickness=thickness,bottom=bottom,
             wx=wx,wy=wy,chamber=ch)
    return out

def particle_masks(grid,dp,group):
    bed=grid['bed']
    for k in range(math.floor((grid['bottom']-dp)/dp),math.ceil(WALL_TOP/dp)):
        z=(k+.5)*dp
        if group=='Fluid': mask=grid['fluid_plan']&(z>bed+1.e-9)&(z<0.)
        elif group=='Floor':mask=grid['floor_plan']&(z<=bed+1.e-9)&(z>bed-grid['floor_thickness'])
        elif group=='Walls':mask=grid['wall']&(z>bed+1.e-9)&(z<=WALL_TOP)
        else:mask=(grid['moving_id']==int(group[6:]))&(z>-DEPTH+1.e-9)&(z<=WALL_TOP)
        yield z,mask

def write_particles(path,grid,dp,group):
    count=sum(int(mask.sum()) for _,mask in particle_masks(grid,dp,group))
    if not count:raise ValueError('Empty particle group '+group)
    temp=path.with_suffix('.vtk.partial')
    with temp.open('wb') as f:
        f.write(f'# vtk DataFile Version 3.0\nwave_bending_with_tubing_waves Beach R1 native lattice\nBINARY\nDATASET POLYDATA\nPOINTS {count} double\n'.encode())
        for z,mask in particle_masks(grid,dp,group):
            ids=np.flatnonzero(mask)
            for start in range(0,len(ids),200000):
                ii=ids[start:start+200000]
                points=np.column_stack((grid['x'][ii],grid['y'][ii],np.full(len(ii),z)))
                f.write(points.astype('>f8').tobytes())
        f.write(f'\nVERTICES {count} {count*2}\n'.encode())
        for start in range(0,count,200000):
            ids=np.arange(start,min(start+200000,count),dtype=np.int32)
            f.write(np.column_stack((np.ones(len(ids),np.int32),ids)).astype('>i4').tobytes())
        f.write(b'\n')
    temp.replace(path)
    print(json.dumps({'group':group,'particles':count}),flush=True)
    return count

def install_normals(case,helper,grid,dp):
    raw=case.with_suffix('.normals-audit.raw')
    subprocess.run([str(helper),'dump',str(case),str(raw)],check=True)
    with raw.open('rb') as f:n,nb=(int(v) for v in np.frombuffer(f.read(8),'<u4'))
    pos=np.memmap(raw,'<f8','r',offset=8,shape=(n,3))
    ids=np.memmap(raw,'<u4','r',offset=8+24*n,shape=(n,))
    normals=np.zeros((nb,3),'<f4')
    blocks=ET.parse(case.with_suffix('.xml')).find('execution/particles')
    mklookup=np.full(nb,-1,np.int16)
    for block in blocks:
        if block.tag in ('fixed','moving'):
            lo,count=int(block.get('begin')),int(block.get('count'))
            mklookup[lo:lo+count]=int(block.get('mkbound'))
    tiny=0; boundary_seen=0
    for start in range(0,n,250000):
        sl=slice(start,min(start+250000,n)); which=ids[sl]<nb
        p=np.asarray(pos[sl][which]); bi=np.asarray(ids[sl][which]); mk=mklookup[bi]
        if not len(p):continue
        boundary_seen+=len(p)
        ix=np.rint((p[:,0]-grid['xs'][0])/dp).astype(int)
        iy=np.rint((p[:,1]-grid['ys'][0])/dp).astype(int)
        if np.any(ix<0)|np.any(iy<0)|np.any(ix>=grid['shape'][1])|np.any(iy>=grid['shape'][0]):raise ValueError('Generated boundary outside source lattice')
        index=iy*grid['shape'][1]+ix
        if np.max(np.abs(p[:,:2]-np.column_stack((grid['x'][index],grid['y'][index]))))>dp*1.e-4:raise ValueError('GenCase changed intended lattice origin')
        nn=np.zeros((len(p),3))
        floor=mk==0
        gx,gy=grid['gx'][index[floor]],grid['gy'][index[floor]]
        scale=(grid['bed'][index[floor]]-p[floor,2])/(1.+gx*gx+gy*gy)
        exact=np.abs(scale)<dp*1.e-7; tiny+=int(exact.sum())
        scale=np.maximum(scale,dp*1.e-5)
        nn[floor]=np.column_stack((-gx*scale,-gy*scale,scale))
        floor_ids=np.flatnonzero(floor)
        outside=~grid['domain'][index[floor]]
        corner=floor_ids[outside]
        nn[corner,0]+=grid['wx'][index[corner]]
        nn[corner,1]+=grid['wy'][index[corner]]
        walls=mk==1
        nn[walls,:2]=np.column_stack((grid['wx'][index[walls]],grid['wy'][index[walls]]))
        for c in chambers.metadata()['chambers']:
            use=mk==10+c['index']
            if not use.any():continue
            center=np.asarray(c['center']); normal=np.asarray(c['normal'])
            u=(p[use,:2]-center)@normal
            distance=np.maximum(-c['rear_distance_m']-u,dp*1.e-5)
            nn[use,:2]=distance[:,None]*normal
        if np.any(np.linalg.norm(nn,axis=1)<dp*1.e-7) or not np.isfinite(nn).all():raise ValueError('Unresolved boundary normal')
        normals[bi]=nn
    if boundary_seen!=nb or np.any(mklookup<0):raise ValueError('Boundary normal coverage incomplete')
    normpath=case.with_suffix('.normals.f32');normals.tofile(normpath)
    out=case.with_name(case.stem+'_normal.bi4')
    before=hashlib.file_digest(raw.open('rb'),'sha256').hexdigest()
    pos._mmap.close();ids._mmap.close()
    subprocess.run([str(helper),'normals',str(case),str(normpath),str(out)],check=True)
    verify=case.with_suffix('.normals-verify.raw')
    subprocess.run([str(helper),'dump',str(out),str(verify)],check=True)
    after=hashlib.file_digest(verify.open('rb'),'sha256').hexdigest()
    if before!=after:raise ValueError('Normal installation changed physical initial fields')
    out.replace(case)
    report=dict(count=nb,physical_fields_unchanged=True,near_zero_floor_offsets_regularized=tiny,
                method='Local tangent projection on exact sampled bed; inward wall-distance vectors; exact translated piston planes.',
                near_zero_offset_rule='Only interface-coincident floor normals receive a 0.00001*dp offset; no particle fields moved.')
    case.with_suffix('.normals.json').write_text(json.dumps(report,indent=2)+'\n')
    for p in (raw,verify,normpath):p.unlink()
    return report

def gauges():
    rows=[];seen=set()
    for side in (-1,1):
        maxs=geo.NOSE_ARC if side<0 else geo.PEN_ARC[-1]-geo.NOSE_ARC
        for along in (0,10,20,30,45,60,75,90):
            if along>maxs-2:continue
            s=geo.NOSE_ARC+side*along
            i=min(len(geo.PEN_ARC)-2,max(0,np.searchsorted(geo.PEN_ARC,s)-1))
            f=(s-geo.PEN_ARC[i])/(geo.PEN_ARC[i+1]-geo.PEN_ARC[i])
            xy=geo.PENINSULA[i]+f*(geo.PENINSULA[i+1]-geo.PENINSULA[i])
            tangent=geo.PENINSULA[i+1]-geo.PENINSULA[i];tangent/=np.linalg.norm(tangent)
            normal=np.array([-tangent[1],tangent[0]])
            progress=geo.shore_progress(i,f)
            off=float(geo.point_section(progress,xy[0],geo.REVISED_CFG)[0])
            for shift,label in ((5,'offshore'),(0,'crest'),(-5,'inshore')):
                p=xy+normal*(off+shift);key=tuple(np.round(p,4))
                if key in seen:continue
                seen.add(key)
                if not bool(geo.inside(*p)):continue
                rows.append(dict(name=f'{"west" if side<0 else "east"}_{along:02d}_{label}',x_m=float(p[0]),y_m=float(p[1]),alongshore_m=along,side=side,location=label))
    for i in (0,6,12,18,24,30,36):
        c=chambers.metadata()['chambers'][i]
        p=np.array(c['center'])+np.array(c['normal'])*3.
        rows.append(dict(name=f'driver_{i+1:02d}',x_m=float(p[0]),y_m=float(p[1]),location='source'))
    xy=geo.PENINSULA[70]
    tangent=geo.PENINSULA[71]-geo.PENINSULA[69];tangent/=np.linalg.norm(tangent)
    normal=np.array([-tangent[1],tangent[0]])
    for d in (2,4,8,12):
        p=xy+normal*d;rows.append(dict(name=f'nose_beach_{d:02d}',x_m=float(p[0]),y_m=float(p[1]),location='beach'))
    return rows

def add_damping(special):
    damping=tag(special,'damping');reports=[]
    pts=geo.PENINSULA
    tangent=np.gradient(pts,axis=0);tangent/=np.linalg.norm(tangent,axis=1)[:,None]
    normals=np.column_stack((-tangent[:,1],tangent[:,0]))
    progress=geo.shore_progress(np.minimum(np.arange(len(pts)),len(pts)-2),np.where(np.arange(len(pts))==len(pts)-1,1.,0.))
    off=np.asarray(geo.point_section(progress,pts[:,0],geo.REVISED_CFG)[0])
    widths=np.minimum(10.,np.maximum(.5,off-14.))
    selected=list(range(0,len(pts)-1,6))+[len(pts)-1]
    for i,j in zip(selected[:-1],selected[1:]):
        a,b=pts[i],pts[j];n=normals[i]+normals[j];n/=np.linalg.norm(n)
        mid=.5*(a+b);width=float(max(.25,min(widths[i:j+1])-1.))
        water1=a+normals[i]*width;water2=b+normals[j]*width
        land1=a-normals[i]*12.;land2=b-normals[j]*12.
        zone=tag(damping,'dampingzone')
        point(zone,'limitmin',[*(mid+n*width),0]);point(zone,'limitmax',[*mid,0])
        tag(zone,'overlimit',value=12);tag(zone,'redumax',value=3)
        tag(zone,'factorxyz',x=1,y=1,z=.5)
        domain=tag(zone,'domain',zmin=-5,zmax=DOMAIN_TOP)
        for corner_index,p in enumerate((water1,water2,land2,land1),1):tag(domain,f'point{corner_index}',x=p[0],y=p[1])
        reports.append(dict(segment_start=i,segment_end=j,limitmin=[*(mid+n*width),0],limitmax=[*mid,0],domain_xy=[p.tolist() for p in (water1,water2,land2,land1)],width_m=width,redumax_s_inverse=3.,factor_xyz=[1,1,.5],shoreward_buffer_m=1.))
    return reports

def reference_bed(out,grid,dp):
    stride=max(1,int(round(.5/dp)))
    X,Y=np.meshgrid(grid['xs'][::stride],grid['ys'][::stride],indexing='xy')
    bed=grid['bed'].reshape(grid['shape'])[::stride,::stride]
    mask=grid['floor_plan'].reshape(grid['shape'])[::stride,::stride]
    indices=np.arange(X.size).reshape(X.shape);a=indices[:-1,:-1];b=indices[:-1,1:];c=indices[1:,:-1];d=indices[1:,1:]
    use=mask[:-1,:-1]&mask[:-1,1:]&mask[1:,:-1]&mask[1:,1:]
    triangles=np.vstack((np.column_stack((a[use],b[use],c[use])),np.column_stack((b[use],d[use],c[use])))).astype('<u4')
    vertices=np.column_stack((X.ravel(),Y.ravel(),bed.ravel())).astype('<f4')
    vertices.tofile(out/'bed_vertices.f32');triangles.tofile(out/'bed_indices.u32')
    return dict(label='Revised reef and sloping peninsula beach',vertex_file='bed_vertices.f32',vertex_count=len(vertices),index_file='bed_indices.u32',index_count=triangles.size,color=[.63,.53,.36],reference_only=True,sampling_m=stride*dp)

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--dp',type=float,required=True)
    p.add_argument('--bin',type=Path,required=True);p.add_argument('--end',type=float,default=13.);p.add_argument('--tout',type=float,default=.05);p.add_argument('--sound',type=float,default=160.);p.add_argument('--stage',required=True)
    args=p.parse_args();out=args.out.resolve();dp=args.dp
    if out.exists():raise FileExistsError('Preserving existing case '+str(out))
    out.mkdir(parents=True)
    grid=prepare_grid(dp)
    groups=['Floor','Walls']+[f'Piston{i:02d}' for i in range(37)]+['Fluid']
    counts={g:write_particles(out/(g+'.vtk'),grid,dp,g) for g in groups}
    total=sum(counts.values());boundary=total-counts['Fluid']
    if total>37_500_000:raise ValueError('Particle budget exceeded; retain geometry and choose a coarser spacing')
    motion=chambers.write_motion_files(out,end=args.end,dt=.002)
    root=ET.Element('case');cd=tag(root,'casedef');ct=tag(cd,'constantsdef')
    tag(ct,'lattice',bound=1,fluid=1);point(ct,'gravity',[0,0,-9.81])
    for key,value in dict(rhop0=1000,rhopgradient=2,gamma=7,coefsound=20,coefh=1.3/math.sqrt(3),cflnumber=.2).items():tag(ct,key,value=value)
    tag(ct,'hswl',value=DEPTH,auto='false');tag(ct,'speedsystem',value=12,auto='false');tag(ct,'speedsound',value=args.sound,auto='false')
    tag(cd,'mkconfig',boundcount=240,fluidcount=9)
    geom=tag(cd,'geometry');gd=tag(geom,'definition',dp=dp)
    bounds=[float(grid['xs'][0]-dp),float(grid['xs'][-1]+dp),float(grid['ys'][0]-dp),float(grid['ys'][-1]+dp)]
    bottom=math.floor((grid['bottom']-2*dp)/dp)*dp
    point(gd,'pointmin',[bounds[0],bounds[2],bottom]);point(gd,'pointmax',[bounds[1],bounds[3],DOMAIN_TOP]);point(gd,'pointref',[0,0,dp/2])
    ml=tag(tag(geom,'commands'),'mainlist');tag(ml,'setshapemode').text='dp | bound';tag(ml,'setdrawmode',mode='full')
    for g in groups[:-1]:
        mk=0 if g=='Floor' else 1 if g=='Walls' else 10+int(g[6:])
        tag(ml,'setmkbound',mk=mk);tag(tag(ml,'drawfilevtk',file=g+'.vtk'),'polyselec').text='points'
    tag(ml,'setmkfluid',mk=0);tag(tag(ml,'drawfilevtk',file='Fluid.vtk'),'polyselec').text='points'
    movement=tag(cd,'motion')
    for c in chambers.metadata()['chambers']:
        obj=tag(movement,'objreal',ref=10+c['index']);tag(obj,'begin',mov=1,start=0)
        mov=tag(obj,'mvfile',id=1,duration=args.end+1.)
        tag(mov,'file',name=f'Motion_{c["index"]:02d}.dat',fields=4,fieldtime=0,fieldx=1,fieldy=2,fieldz=3)
    ex=tag(root,'execution');special=tag(ex,'special');damping=add_damping(special)
    gs=tag(special,'gauges');defaults=tag(gs,'default')
    tag(defaults,'output',value='true');tag(defaults,'computedt',value=.02);tag(defaults,'outputdt',value=.02)
    gauge_list=gauges()
    for g in gauge_list:
        low=float(geo.bed(g['x_m'],g['y_m']))+dp
        g.update(bottom_z_m=low,top_z_m=5.)
        gg=tag(gs,'swl',name=g['name']);tag(gg,'pointdp',coefdp=.25)
        point(gg,'point0',[g['x_m'],g['y_m'],low]);point(gg,'point2',[g['x_m'],g['y_m'],5.])
    pars=tag(ex,'parameters')
    params=dict(SavePosDouble=1,Boundary=1,SlipMode=1,NoPenetration=0,StepAlgorithm=2,Kernel=2,
        ViscoTreatment=1,Visco=.01,ViscoBoundFactor=1,DensityDT=2,DensityDTvalue=.1,Shifting=0,
        RigidAlgorithm=1,FtPause=0,CoefDtMin=.01,DtIni=.00005,DtMin=0,DtFixed=0,DtAllParticles=0,
        TimeMax=args.end,TimeOut=args.tout,RhopOutMin=700,RhopOutMax=1300,MinFluidStop=.995)
    for key,value in params.items():tag(pars,'parameter',key=key,value=value)
    domain=tag(pars,'simulationdomain');point(domain,'posmin',[bounds[0],bounds[2],bottom]);point(domain,'posmax',[bounds[1],bounds[3],DOMAIN_TOP])
    ET.indent(root);ET.ElementTree(root).write(out/'wave_bending_with_tubing_waves_Def.xml',encoding='utf-8',xml_declaration=True)
    with (out/'gencase.log').open('w') as log:
        rc=subprocess.run([str(args.bin/'GenCase_linux64'),'wave_bending_with_tubing_waves_Def','wave_bending_with_tubing_waves','-threads:4'],cwd=out,stdout=log,stderr=subprocess.STDOUT)
    if rc.returncode:raise RuntimeError((out/'gencase.log').read_text()[-7000:])
    native=ET.parse(out/'wave_bending_with_tubing_waves.xml').find('execution/particles')
    if int(native.get('np'))!=total or int(native.get('nb'))!=boundary:raise ValueError('Generated particle counts differ from lattice')
    normals=install_normals(out/'wave_bending_with_tubing_waves.bi4',args.bin/'native_fields',grid,dp)
    ref=reference_bed(out,grid,dp)
    manifest=dict(name='wave_bending_with_tubing_waves Beach R1',stage=args.stage,variant='Extended reef with sloping damped peninsula; 37 recessed piston drivers',
        dimensions=3,dp_m=dp,end_time_s=args.end,output_dt_s=args.tout,expected_native_frames=int(round(args.end/args.tout))+1,
        generated_particles=total,generated_boundary=boundary,particle_counts=counts,sound_speed_m_s=args.sound,
        offshore_depth_m=DEPTH,still_water_z_m=0.,gauges=gauge_list,gauge_count=len(gauge_list),gauge_dt_s=.02,
        region=dict(xmin=bounds[0],xmax=bounds[1],ymin=bounds[2],ymax=bounds[3],zmin=bottom,zmax=DOMAIN_TOP),
        focus_native=[0,44,.7],focus_distance_m=42.,reference_geometry=dict(meshes=[ref]),geometry=geo.metadata(),chambers=chambers.metadata(),
        motion=motion,damping_zones=damping,normal_audit=normals,numerical_parameters=params,
        pressure_initialization='GenCase hydrostatic rhopgradient=2',lattice_origin_m=[0,0,dp/2],
        chamber_water_clearance_m=dp/2,
        boundary_formulation='Native dynamic boundary condition (DBC); imported normals retained as provenance but unused by DBC.',
        estimated_native_bytes=(int(round(args.end/args.tout))+1)*total*44,
        limitations=['Exploratory water-only WCSPH; no resolved air phase or demonstrated convergence.',
        'Uniform 10cm production cannot resolve spray or lip sheets below several particle spacings.',
        'Recessed hydraulic pistons preserve reference commanded push volumes; eastern firing delays are revised. Pneumatic machinery is not resolved.',
        'The peninsula absorber is an uncalibrated numerical momentum sink behind the breaking corridor, not a measured porous material.',
        'Earlier breaking, two peeling lips and reduced reflection must be checked in actual pilot and production fields.'])
    (out/'case_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:manifest[k] for k in ('generated_particles','generated_boundary','dp_m','estimated_native_bytes')}),flush=True)

if __name__=='__main__':main()
