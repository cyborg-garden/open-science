"""Read selected groups from a remote HDF5/NWB file using HTTP byte ranges."""
import io
import time
import requests


class HTTPFile(io.RawIOBase):
    def __init__(self, url, size=None, chunk_size=8 * 1024 * 1024, verbose=False):
        self.url = url
        self.chunk_size = chunk_size
        self.verbose = verbose
        self._pos = 0
        self._cache = {}
        self._order = []
        self.bytes_read = 0
        self.request_count = 0
        self._size = size
        if size is None:
            r = requests.head(url, allow_redirects=True, timeout=60)
            r.raise_for_status()
            self._size = int(r.headers['Content-Length'])
        self._fetch(0, 1024 * 1024)

    def size(self):
        return self._size

    def readable(self): return True
    def seekable(self): return True
    def writable(self): return False
    def tell(self): return self._pos

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_SET: p = offset
        elif whence == io.SEEK_CUR: p = self._pos + offset
        elif whence == io.SEEK_END: p = self._size + offset
        else: raise ValueError(whence)
        self._pos = max(0, p)
        return self._pos

    def _fetch(self, start, length):
        end = min(self._size, start + length)
        key = (start, end)
        if key in self._cache:
            self._order.remove(key)
            self._order.append(key)
            return self._cache[key]
        t = time.time()
        r = requests.get(self.url, headers={'Range': f'bytes={start}-{end - 1}'}, timeout=180)
        r.raise_for_status()
        if r.status_code != 206:
            raise IOError(f'Server did not honor range request: {r.status_code}')
        self.request_count += 1
        self.bytes_read += len(r.content)
        self._cache[key] = r.content
        self._order.append(key)
        while len(self._cache) > 64:
            k = self._order.pop(0)
            del self._cache[k]
        if self.verbose:
            print(f'range {start:,}-{end:,}: {len(r.content)/1e6:.2f} MB in {time.time()-t:.2f}s', flush=True)
        return r.content

    def read(self, size=-1):
        if size is None or size < 0: size = self._size - self._pos
        size = min(size, self._size - self._pos)
        if size <= 0: return b''
        start = self._pos
        end = start + size
        if start % self.chunk_size == 0:
            cstart = start
            cend = end
        elif end - start <= self.chunk_size:
            cstart = start
            cend = end
        else:
            cstart = (start // self.chunk_size) * self.chunk_size
            cend = min(self._size, ((end + self.chunk_size - 1) // self.chunk_size) * self.chunk_size)
        data = self._fetch(cstart, cend - cstart)
        out = data[start - cstart:end - cstart]
        self._pos += len(out)
        return out

    def readinto(self, b):
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)
