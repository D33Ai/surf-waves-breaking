"""Launch a bounded local viewer server, independent of terminal windows."""
from pathlib import Path
import json,os,socket,subprocess,sys

project=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
root=project/'viewer'
for port in range(8781,8800):
    with socket.socket() as test:
        try:test.bind(('127.0.0.1',port))
        except OSError:continue
        break
else:raise RuntimeError('No free local viewer port')
(root/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>wave_bending_with_tubing_waves Beach R1</title><h1>wave_bending_with_tubing_waves Beach R1</h1><p><a href="pilot/">Geometry pilot</a> · <a href="production/">High resolution production</a></p>')
with (project/'viewer_server.log').open('a') as log:
    child=subprocess.Popen([sys.executable,'-m','http.server',str(port),'--bind','127.0.0.1','--directory',str(root)],stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
record=dict(pid=child.pid,port=port,root=str(root),url=f'http://127.0.0.1:{port}/pilot/')
(project/'viewer_server.json').write_text(json.dumps(record,indent=2)+'\n')
out=Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok/outputs/wave_bending_with_tubing_waves_Beach_R1')
(out/'viewer_location.json').write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps(record),flush=True)
