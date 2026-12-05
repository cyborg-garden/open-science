"""Read a remote HDF5 file with cached exact byte ranges for selected datasets."""
from pathlib import Path
import io
import time
import os
from concurrent.futures import ThreadPoolExecutor
import requests
from httpfile import HTTPFile


class ChunkCachingFile(HTTPFile):
    def __init__(self, url, file, cache=None, verbose=True):
        super().__init__(url, chunk_size=1024 * 1024, verbose=False)
        self.file = file
        self.cache = Path(cache) if cache else Path(os.environ.get('MICRONS_CACHE', str(Path(os.environ.get('TMPDIR', '/tmp')) / 'microns-cache'))) / 'microns_metadata_cache'
        self.cache.mkdir(exist_ok=True)
        self.verbose = verbose
        self.fetched_chunks = 0
        self.fetched_chunk_bytes = 0
        self.chunk_ranges = []

    def fetch_chunks(self, path):
        d = self.file[path]
        shape = d.shape
        chunks = d.chunks
        assert d.compression == 'gzip'
        if len(shape) == 1:
            coords = [(i,) for i in range(0, shape[0], chunks[0])]
        elif len(shape) == 2:
            coords = [(i, j) for i in range(0, shape[0], chunks[0]) for j in range(0, shape[1], chunks[1])]
        else:
            raise ValueError('Only 1D and 2D datasets are supported')
        jobs = []
        for coord in coords:
            info = d.id.get_chunk_info_by_coord(coord)
            p = self.cache / f'{info.byte_offset}_{info.size}.bin'
            jobs.append((info.byte_offset, info.size, p))
        if self.verbose:
            print(path, len(jobs), 'chunks', sum(x[1] for x in jobs) / 1e6, 'compressed MB', flush=True)

        def download(job):
            start, size, p = job
            if not p.exists():
                for attempt in range(5):
                    try:
                        r = requests.get(self.url, headers={'Range': f'bytes={start}-{start+size-1}'}, timeout=120)
                        r.raise_for_status()
                        if len(r.content) != size:
                            raise IOError(f'Expected {size}, got {len(r.content)}')
                        p.write_bytes(r.content)
                        break
                    except Exception:
                        if attempt == 4:
                            raise
                        time.sleep(1 + attempt)
            return job

        with ThreadPoolExecutor(max_workers=12) as pool:
            for start, size, p in pool.map(download, jobs):
                self.chunk_ranges.append({'path': path, 'byte_offset': start, 'size': size, 'cache_file': p.name})
                self._cache[(start, start + size)] = p.read_bytes()
                self._order.append((start, start + size))
                self.fetched_chunks += 1
                self.fetched_chunk_bytes += size
        if self.verbose:
            print('cached', path, flush=True)
        return d[:]
