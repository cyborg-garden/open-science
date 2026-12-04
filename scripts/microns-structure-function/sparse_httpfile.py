"""Fast remote HDF5 file adapter: sparse snapshots + exact range reads."""
from pathlib import Path
import io
import requests


class SparseHTTPFile(io.RawIOBase):
    def __init__(self, url, size, head_path=None, tail_path=None, tail_start=None, verbose=False):
        self.url = url
        self._size = size
        self.head = Path(head_path).read_bytes() if head_path else b''
        self.tail = Path(tail_path).read_bytes() if tail_path else b''
        self.tail_start = tail_start if tail_start is not None else size - len(self.tail)
        self._pos = 0
        self.bytes_read = 0
        self.request_count = 0
        self.verbose = verbose

    def size(self): return self._size
    def readable(self): return True
    def seekable(self): return True
    def writable(self): return False
    def tell(self): return self._pos

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_SET: self._pos = offset
        elif whence == io.SEEK_CUR: self._pos += offset
        elif whence == io.SEEK_END: self._pos = self._size + offset
        else: raise ValueError(whence)
        return self._pos

    def _get_range(self, start, size):
        for attempt in range(5):
            try:
                r = requests.get(self.url, headers={'Range':f'bytes={start}-{start+size-1}'}, timeout=180)
                r.raise_for_status()
                if len(r.content) != size: raise IOError(f'Expected {size}, got {len(r.content)}')
                self.bytes_read += len(r.content)
                self.request_count += 1
                if self.verbose: print(f'range {start:,} {size:,} bytes',flush=True)
                return r.content
            except Exception:
                if attempt == 4: raise
        raise RuntimeError('unreachable')

    def read(self, size=-1):
        if size < 0: size = self._size - self._pos
        size = min(size, self._size - self._pos)
        if size <= 0: return b''
        start = self._pos
        end = start + size
        if end <= len(self.head):
            out = self.head[start:end]
        elif start >= self.tail_start:
            out = self.tail[start-self.tail_start:end-self.tail_start]
        else:
            out = self._get_range(start, size)
        self._pos += len(out)
        return out

    def readinto(self, b):
        out = self.read(len(b)); b[:len(out)] = out
        return len(out)
