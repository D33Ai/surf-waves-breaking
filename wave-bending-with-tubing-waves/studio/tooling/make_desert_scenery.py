from pathlib import Path
import numpy as np
import json, hashlib

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/WB01_Cinematic_Studio/scenery'
OUT.mkdir(parents=True,exist_ok=True)
INNER=(-101.04,101.04,-43.44,73.44)

def height(x,y):
    distance=np.maximum.reduce([INNER[0]-x,x-INNER[1],INNER[2]-y,y-INNER[3],np.zeros_like(x)])
    t=np.clip(distance/65,0,1); fade=t*t*(3-2*t)
    u=.87*x+.49*y; v=-.49*x+.87*y
    ridge=(.5+.5*np.sin(u*.035+1.1*np.sin(v*.009)))**2.8
    rolling=(.5+.5*np.sin(u*.015-v*.007+.6*np.sin(v*.013)))**2
    return .02+fade*(2+24*ridge+11*rolling)

vertices=[]; indices=[]; count=0
for xa,xb,ya,yb in [(-1000,INNER[0],-1000,1000),(INNER[1],1000,-1000,1000),(INNER[0],INNER[1],-1000,INNER[2]),(INNER[0],INNER[1],INNER[3],1000)]:
    xs=np.linspace(xa,xb,int(np.ceil((xb-xa)/5))+1)
    ys=np.linspace(ya,yb,int(np.ceil((yb-ya)/5))+1)
    x,y=np.meshgrid(xs,ys); z=height(x,y)
    dx=(height(x+.1,y)-height(x-.1,y))/.2
    dy=(height(x,y+.1)-height(x,y-.1))/.2
    normals=np.stack([-dx,-dy,np.ones_like(x)],axis=-1); normals/=np.linalg.norm(normals,axis=-1)[...,None]
    records=np.concatenate([np.stack([x,y,z],axis=-1),normals],axis=-1).reshape(-1,6)
    q=np.arange(x.size,dtype=np.uint32).reshape(x.shape)+count
    a,b,c,d=q[:-1,:-1],q[:-1,1:],q[1:,1:],q[1:,:-1]
    tris=np.stack([a,b,c,a,c,d],axis=-1).reshape(-1)
    vertices.append(records); indices.append(tris); count+=len(records)
v=np.concatenate(vertices).astype('<f4'); i=np.concatenate(indices).astype('<u4')
assert np.isfinite(v).all() and i.max()<len(v)
outside=(v[:,0]<=INNER[0])|(v[:,0]>=INNER[1])|(v[:,1]<=INNER[2])|(v[:,1]>=INNER[3])
assert outside.all()
v.tofile(OUT/'desert.vertices.bin'); i.tofile(OUT/'desert.indices.bin')
manifest={'kind':'cosmetic_scenery','name':'Arabian sand dunes','vertex_count':len(v),'index_count':len(i),'vertex_bytes':v.nbytes,'index_bytes':i.nbytes,'native_axes':'x east, y north, z up','excluded_water_footprint':list(INNER),'source_water_geometry_modified':False,'objects':'sand dunes only; no buildings, plants or people','files':{}}
for name in ['desert.vertices.bin','desert.indices.bin']:
    manifest['files'][name]={'sha256':hashlib.sha256((OUT/name).read_bytes()).hexdigest()}
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print(json.dumps(manifest),flush=True)
