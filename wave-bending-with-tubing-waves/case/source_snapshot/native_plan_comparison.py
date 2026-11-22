"""Matched native top-particle maps; retains every particle in bin maxima."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
import tempfile,subprocess,json,argparse
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import geometry as g

p=argparse.ArgumentParser();p.add_argument('--stages',nargs='+',required=True);p.add_argument('--parts',nargs='+',type=int,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
base=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
xe=np.arange(0,96,.5);ye=np.arange(-25,67,.5);shape=(len(ye)-1,len(xe)-1)
args.out.parent.mkdir(parents=True,exist_ok=True)
fig,axes=plt.subplots(len(args.stages),len(args.parts),figsize=(5*len(args.parts),6*len(args.stages)),constrained_layout=True,squeeze=False)
for row,stage in enumerate(args.stages):
    case=json.loads((base/'cases'/stage/'case_manifest.json').read_text())
    for col,part in enumerate(args.parts):
        ax=axes[row,col];top=np.full(shape[0]*shape[1],np.nan)
        with tempfile.TemporaryDirectory(dir=args.out.parent) as td:
            raw=Path(td)/'native.raw'
            subprocess.run([str(base/'bin/native_fields'),'dump',str(base/'runs'/stage/'data'/f'Part_{part:04d}.bi4'),str(raw)],check=True)
            with raw.open('rb') as f:n,nb=map(int,np.frombuffer(f.read(8),'<u4'))
            x=np.memmap(raw,'<f8','r',offset=8,shape=(n,3));ids=np.memmap(raw,'<u4','r',offset=8+24*n,shape=(n,))
            for start in range(0,n,200000):
                sl=slice(start,min(n,start+200000));xx=x[sl][ids[sl]>=nb]
                ix=np.floor((xx[:,0]-xe[0])/.5).astype(int);iy=np.floor((xx[:,1]-ye[0])/.5).astype(int)
                use=(ix>=0)&(ix<shape[1])&(iy>=0)&(iy<shape[0])
                np.fmax.at(top,iy[use]*shape[1]+ix[use],xx[use,2])
            x._mmap.close();ids._mmap.close()
        im=ax.pcolormesh(xe,ye,top.reshape(shape),cmap='turbo',vmin=0,vmax=2)
        ax.plot(g.OUTLINE[:,0],g.OUTLINE[:,1],c='k',lw=.8)
        for gg in case['gauges']:
            if gg.get('side')==1 and gg.get('location')=='crest':
                ax.plot(gg['x_m'],gg['y_m'],'wo',ms=4,mec='k');ax.text(gg['x_m']+1,gg['y_m'],str(gg['alongshore_m']),color='white',fontsize=8,weight='bold')
        ax.set(aspect='equal',xlim=(0,95),ylim=(-25,66),xlabel='x (m)',ylabel='y (m)',title=f'{stage.removeprefix("pilot_dp250_")} | saved frame {part} (~{part/10:g} s)')
fig.colorbar(im,ax=axes.ravel().tolist(),label='Maximum saved water-particle z per 0.5 m plan bin (m)',shrink=.8)
fig.suptitle('Matched east arm native particle maps; dots are nominal crest gauges (shoreline metres)')
fig.savefig(args.out,dpi=135);plt.close(fig)
