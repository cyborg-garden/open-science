"""Cache exact HDF5 chunk ranges needed for the MICrONS ROI extraction."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import json
import os
import time
import h5py
import requests
from httpfile import HTTPFile

CACHE_ROOT = Path(os.environ.get('MICRONS_CACHE', str(Path(os.environ.get('TMPDIR', '/tmp')) / 'microns-cache'))).resolve()
if not CACHE_ROOT.is_dir():
    raise SystemExit('Set MICRONS_CACHE to the directory containing the documented source caches.')
URL = (CACHE_ROOT / 'nwb85.url').read_text().strip()
CACHE = CACHE_ROOT / 'microns_chunks'
CACHE.mkdir(exist_ok=True)
rf = HTTPFile(URL, chunk_size=1024 * 1024)
f = h5py.File(rf, 'r')
d = f['processing/ophys/Fluorescence/RoiResponseSeries8/data']
print('shape', d.shape, 'chunks', d.chunks, 'dtype', d.dtype, flush=True)
t0 = time.time()
# Chunk-column 18 contains ROI columns 486..512 (mask 491 and 513). Chunk-column
# 19 contains ROI columns 513..539 (mask 523). Read all 64 temporal blocks of
# these two adjacent groups: 128 requests, each ~62 kB compressed.
ranges = []
for start in range(0, d.shape[0], d.chunks[0]):
    for col in (486, 513):
        info = d.id.get_chunk_info_by_coord((start, col))
        path = CACHE / f'{info.byte_offset}_{info.size}.bin'
        ranges.append((info.byte_offset, info.size, path))
print('chunks', len(ranges), 'total compressed MB', sum(x[1] for x in ranges) / 1e6, 'metadata seconds', time.time() - t0, flush=True)

def get(job):
    start, size, path = job
    if not path.exists():
        for attempt in range(4):
            try:
                r = requests.get(URL, headers={'Range': f'bytes={start}-{start + size - 1}'}, timeout=90)
                r.raise_for_status()
                if len(r.content) != size:
                    raise IOError(f'Expected {size}, got {len(r.content)}')
                path.write_bytes(r.content)
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(1 + attempt)
    return str(path)

with ThreadPoolExecutor(max_workers=12) as pool:
    futures = [pool.submit(get, x) for x in ranges]
    for i, future in enumerate(as_completed(futures), 1):
        future.result()
        if i % 16 == 0:
            print(f'{i}/{len(futures)} chunks cached; {time.time()-t0:.1f}s', flush=True)
print('cached', len(ranges), 'files', CACHE, flush=True)
print('metadata+initial-read MB', rf.bytes_read / 1e6, flush=True)
# Make the ROI slice easy to reconstruct without needing the remote chunk index again.
out = []
for start, size, path in ranges:
    out.append({'byte_offset': start, 'size': size, 'file': path.name})
CACHE_ROOT / 'microns_selected' / 'chunk_ranges.json'.write_text(json.dumps(out, indent=2))
