"""Open an extracted wave_bending_with_tubing_waves review using Python's local-only web server."""
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import functools,webbrowser

root=Path(__file__).resolve().parent
handler=functools.partial(SimpleHTTPRequestHandler,directory=str(root))
server=ThreadingHTTPServer(('127.0.0.1',0),handler)
url=f'http://127.0.0.1:{server.server_port}/'
print('wave_bending_with_tubing_waves viewer: '+url+'\nKeep this window open while viewing. Close it to stop the local viewer.',flush=True)
webbrowser.open(url)
try:server.serve_forever()
except KeyboardInterrupt:pass
finally:server.server_close()
