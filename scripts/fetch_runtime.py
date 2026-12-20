"""Fetch selected files from the official standalone ZIP using HTTP byte ranges."""
import io
import argparse
import json
import urllib.request
import zipfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--backend', choices=['cpu', 'cuda', 'vulkan'], default='cuda')
backend = parser.parse_args().backend
release = json.load(urllib.request.urlopen('https://api.github.com/repos/ollama/ollama/releases/tags/v0.40.19'))
asset = next(a for a in release['assets'] if a['name'] == 'ollama-windows-amd64.zip')
URL = urllib.request.urlopen(urllib.request.Request(asset['browser_download_url'], method='HEAD')).url
SIZE = asset['size']

class Remote(io.RawIOBase):
    def __init__(self):
        self.pos = 0
        self.buffer_start = 0
        self.buffer = b''

    def seek(self, offset, whence=0):
        self.pos = offset if whence == 0 else self.pos + offset if whence == 1 else SIZE + offset
        return self.pos

    def tell(self):
        return self.pos

    def read(self, size=-1):
        end = SIZE-1 if size < 0 else min(SIZE-1, self.pos+size-1)
        if end < self.pos:
            return b''
        needed = end-self.pos+1
        offset = self.pos-self.buffer_start
        if 0 <= offset and offset+needed <= len(self.buffer):
            data = self.buffer[offset:offset+needed]
            self.pos += len(data)
            return data
        fetch_end = min(SIZE-1, max(end, self.pos+16*1024*1024-1))
        request = urllib.request.Request(URL, headers={'Range': f'bytes={self.pos}-{fetch_end}'})
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read()
        if len(data) != fetch_end-self.pos+1:
            raise RuntimeError('Server did not honor byte range')
        self.buffer_start, self.buffer = self.pos, data
        self.pos += needed
        return data[:needed]

with zipfile.ZipFile(Remote()) as z:
    entries = [(i.filename, i.compress_size, i.file_size) for i in z.infolist()]
print(json.dumps({'version': release['tag_name'], 'archive_bytes': SIZE, 'entry_count': len(entries)}), flush=True)

def extract(entry):
    name = entry[0]
    if name.endswith('/'):
        return
    is_core = name.startswith('lib/ollama/') and '/' not in name[len('lib/ollama/'):]
    is_backend = (backend == 'cuda' and name.startswith('lib/ollama/cuda_v12/')) or (backend == 'vulkan' and name.startswith('lib/ollama/vulkan/'))
    if name != 'ollama.exe' and not is_core and not is_backend:
        return
    existing = ROOT / '.runtime/ollama' / name
    if existing.exists() and existing.stat().st_size == entry[2]:
        return
    with zipfile.ZipFile(Remote()) as z:
        z.extract(name, ROOT / '.runtime/ollama')
    print('Extracted ' + name, flush=True)

if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(extract, entries))
