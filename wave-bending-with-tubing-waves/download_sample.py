#!/usr/bin/env python3
"""Download and verify the three original surface states, using only Python's standard library."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import shutil
import tempfile
import urllib.request
import zipfile


def main():
    root = Path(__file__).resolve().parent
    receipt = json.loads((root / 'sample-download.json').read_text('utf8'))
    url = 'https://github.com/D33Ai/surf-waves-breaking/releases/download/v1.0.0/' + receipt['name']
    destination = root / 'data'
    if (destination / 'review/manifest.json').is_file():
        print('Sample data already exists at', destination)
        return
    with tempfile.TemporaryDirectory(prefix='surf-wave-sample-', dir=root) as scratch:
        scratch = Path(scratch)
        archive = scratch / receipt['name']
        print('Downloading', receipt['bytes'], 'bytes from', url, flush=True)
        digest = hashlib.sha256()
        size = 0
        request = urllib.request.Request(url, headers={'User-Agent': 'surf-waves-breaking/1.0'})
        with urllib.request.urlopen(request, timeout=60) as response, archive.open('wb') as out:
            while block := response.read(1024 * 1024):
                out.write(block)
                digest.update(block)
                size += len(block)
        if size != receipt['bytes'] or digest.hexdigest() != receipt['sha256']:
            raise SystemExit('Download failed size or SHA-256 verification; no data was installed.')
        extracted = scratch / 'data'
        extracted.mkdir()
        with zipfile.ZipFile(archive) as bundle:
            for item in bundle.infolist():
                rel = PurePosixPath(item.filename)
                target = extracted.joinpath(*rel.parts).resolve()
                if (rel.is_absolute() or '..' in rel.parts or '\\' in item.filename
                        or not target.is_relative_to(extracted.resolve())
                        or (item.external_attr >> 16) & 0o170000 == 0o120000):
                    raise SystemExit('Unsafe archive member; no data was installed.')
                if item.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with bundle.open(item) as source, target.open('wb') as out:
                        shutil.copyfileobj(source, out)
        catalog = json.loads((extracted / 'review/manifest.json').read_text('utf8'))
        for frame in catalog['frames']:
            surface = frame['surface']
            for key, hash_key in [('vertex_file', 'vertex_sha256'), ('index_file', 'index_sha256')]:
                data = extracted / 'review' / surface[key]
                if hashlib.sha256(data.read_bytes()).hexdigest() != surface[hash_key]:
                    raise SystemExit('A surface buffer failed its recorded source hash.')
        if destination.exists():
            raise SystemExit('The data directory already exists; preserve or move it before retrying.')
        os.replace(extracted, destination)
    print('Verified sample installed at', destination)
    print('Run: python', root / 'studio/server.py')


if __name__ == '__main__':
    main()
