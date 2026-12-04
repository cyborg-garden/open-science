"""Read-only file adapter with an initial sparse local snapshot of remote HDF5."""
from pathlib import Path
import io
import requests
from httpfile import HTTPFile


class SnapshotFile(io.RawIOBase):
    def __init__(self, remote, snapshot):
        self.remote = remote
        self.data = Path(snapshot).read_bytes()
        self.pos = 0
        self.snapshot_bytes = len(self.data)
        self.remote_bytes = 0
        self.remote_requests = 0

    def readable(self): return True
    def seekable(self): return True
    def writable(self): return False
    def tell(self): return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_SET: self.pos = offset
        elif whence == io.SEEK_CUR: self.pos += offset
        elif whence == io.SEEK_END: self.pos = self.remote.size() + offset
        else: raise ValueError(whence)
        return self.pos

    def read(self, size=-1):
        if size < 0: size = self.remote.size() - self.pos
        if self.pos + size <= len(self.data):
            out = self.data[self.pos:self.pos+size]
        else:
            start = self.pos
            end = start + size
            r = requests.get(self.remote.url, headers={'Range':f'bytes={start}-{end-1}'}, timeout=180)
            r.raise_for_status()
            if len(r.content) != size: raise IOError(f'Expected {size}, got {len(r.content)}')
            out = r.content
            self.remote_requests += 1
            self.remote_bytes += len(out)
        self.pos += len(out)
        return out

    def readinto(self, b):
        out = self.read(len(b)); b[:len(out)] = out
        return len(out)
