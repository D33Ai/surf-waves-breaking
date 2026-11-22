#!/usr/bin/env python3
"""Read-only loopback server for the WB01 studio and its existing native assets."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, unquote
import argparse, json, mimetypes, re

DEFAULT_DATA = str(Path(__file__).resolve().parent.parent / 'data')
STATIC = {'index.html','studio.css','studio.js','viewer_core.js','film.js','README.txt'}
DATA = {'case.json','review/manifest.json','bed_vertices.f32','bed_indices.u32','Surface_Repair_Report.md','native_audit.json'}
ASSET = re.compile(r'review/(?:surface/frame_\d{4}\.(?:vertices|indices)\.bin|particles/frame_\d{4}\.bin)\Z')

class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def do_HEAD(self): self.serve(False)
    def do_GET(self): self.serve(True)
    def serve(self, body):
        route = unquote(urlsplit(self.path).path)
        if route == '/health':
            data = json.dumps({'service':'WB01 Cinematic Studio','source':str(self.server.data_root),'read_only':True}).encode()
            self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(data))); self.end_headers()
            if body: self.wfile.write(data)
            return
        if route.startswith('/data/'):
            rel=route[6:]; root=self.server.data_root
            if rel not in DATA and not ASSET.fullmatch(rel): self.send_error(404); return
        elif route.startswith('/finish/'):
            rel=route[1:];root=self.server.static_root
            if rel not in {'finish/manifest.json','finish/camera_tracks.json'} and not re.fullmatch(r'finish/normal_\d{4}\.bin',rel): self.send_error(404); return
        elif route.startswith('/scenery/'):
            rel=route[1:];root=self.server.static_root
            if rel not in {'scenery/manifest.json','scenery/desert.vertices.bin','scenery/desert.indices.bin'}: self.send_error(404); return
        elif route.startswith('/effects/'):
            rel=route[1:];root=self.server.static_root
            if rel!='effects/manifest.json' and not re.fullmatch(r'effects/whitewash_\d{4}\.bin',rel): self.send_error(404); return
        elif route.startswith('/media/'):
            rel=route[1:];root=self.server.static_root
            if rel!='media/manifest.json' and not re.fullmatch(r'media/WB01_Surf_(?:Left|Right)(?:_(?:Metallic|Hawaii)_(?:Face|Elevated))?(?:_(?:Desert|Coast))?(?:_Ultra)?_4K(?:_r[2345])?\.(?:webm|mp4|png)',rel): self.send_error(404); return
        else:
            rel=route.lstrip('/') or 'index.html'; root=self.server.static_root
            if rel not in STATIC: self.send_error(404); return
        path=(root/rel).resolve()
        if not path.is_relative_to(root) or not path.is_file(): self.send_error(404); return
        size=path.stat().st_size; start=0; end=size-1; partial=False
        value=self.headers.get('Range')
        if value:
            match=re.fullmatch(r'bytes=(\d*)-(\d*)',value)
            if not match or not any(match.groups()): self.send_error(416); return
            left,right=match.groups()
            if left: start=int(left); end=min(int(right),end) if right else end
            else: start=max(0,size-int(right))
            if start>=size or start>end: self.send_error(416); return
            partial=True
        try:
            with path.open('rb') as source:
                self.send_response(206 if partial else 200)
                self.send_header('Content-Type',mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
                self.send_header('Content-Length',str(end-start+1))
                self.send_header('Accept-Ranges','bytes')
                self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Cache-Control','no-store' if path.suffix in {'.html','.json','.js','.css'} else 'private, max-age=86400')
                if partial: self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                self.end_headers()
                if not body: return
                source.seek(start); remaining=end-start+1
                while remaining:
                    chunk=source.read(min(2**20,remaining))
                    if not chunk: break
                    self.wfile.write(chunk); remaining-=len(chunk)
        except (BrokenPipeError,ConnectionResetError): pass

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8786); parser.add_argument('--data-root',default=DEFAULT_DATA); args=parser.parse_args()
    root=Path(args.data_root).resolve()
    if not (root/'review/manifest.json').is_file(): raise SystemExit('WB01 native viewer catalog not found at '+str(root))
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    server.data_root=root; server.static_root=Path(__file__).resolve().parent
    print(f'WB01 Cinematic Studio http://127.0.0.1:{args.port}/',flush=True)
    server.serve_forever()
