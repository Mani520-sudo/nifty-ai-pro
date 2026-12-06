"""Generated-fixture descriptor projection primitive; no mount or production CLI.

Requires trusted stable roots and cooperating writers. Identity rechecks detect
ordinary replacement, not a hostile same-UID writer or privileged mount race.
The caller must keep source root descriptors and the shared lock alive.
"""
from contextlib import contextmanager
import os
import stat

MAX_FILES = 768
MAX_FILE = 16 * 1024 * 1024
MAX_BYTES = 256 * 1024 * 1024


def _parts(parts):
    if (type(parts) is not tuple or not parts or len(parts) > 32 or any(
            type(p) is not str or not p or p in ('.','..') or '/' in p
            or '\x00' in p or len(os.fsencode(p)) > 255 for p in parts)):
        raise ValueError('invalid projection path')
    return parts


def _identity(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_nlink,s.st_size,
            s.st_mtime_ns,s.st_ctime_ns)


def _directory_ok(s):
    return stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode&0o022


@contextmanager
def _parent(root, parts):
    fd=os.dup(root)
    try:
        if not _directory_ok(os.fstat(fd)):
            raise ValueError('unsafe projection root')
        for p in parts:
            child=os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
            os.close(fd); fd=child
            if not _directory_ok(os.fstat(fd)):
                raise ValueError('unsafe projection ancestor')
        yield fd
    finally:
        os.close(fd)


class Selection:
    """Fixed, borrowed file-descriptor view; no source roots or pin method.

    Valid only while its owning collection is open. This is an API boundary
    for cooperating Python callers, not a hostile-code isolation mechanism.
    Never close a borrowed descriptor or use it after the context exits.
    """
    __slots__ = ('__entries', '__active')

    def __init__(self, entries):
        object.__setattr__(self, '_Selection__entries', tuple(entries))
        object.__setattr__(self, '_Selection__active', True)

    def __setattr__(self, name, value):
        raise AttributeError('selection is immutable')

    def __delattr__(self, name):
        raise AttributeError('selection is immutable')

    def _invalidate(self):
        object.__setattr__(self, '_Selection__active', False)

    def _checked(self):
        if not self.__active:
            raise ValueError('selection expired')
        return self.__entries

    def destinations(self):
        return tuple(dest for dest, _, _ in self._checked())

    def descriptor(self, dest):
        dest = _parts(dest)
        for key, fd, identity in self._checked():
            if key == dest:
                if _identity(os.fstat(fd)) != identity:
                    raise ValueError('selected descriptor changed')
                return fd
        raise KeyError('destination not selected')


class PinnedFiles:
    """Private generated-fixture helper. No data-origin or authorization claim."""
    def __init__(self):
        self._entries={}
        self._bytes=0
        self._closed=False
        self._selection=None

    def __enter__(self):
        if self._closed: raise ValueError('projection closed')
        return self

    def __exit__(self,*exc):
        self.close()

    def close(self):
        if self._selection is not None:
            self._selection._invalidate()
        for _,_,fd,_ in self._entries.values(): os.close(fd)
        self._entries.clear(); self._closed=True

    def pin(self, root, parts, dest, cap):
        parts=_parts(parts); dest=_parts(dest)
        if self._closed or self._selection is not None or type(cap) is not int or not 0<=cap<=MAX_FILE:
            raise ValueError('invalid projection budget or state')
        if dest in self._entries:
            old_root,old_parts,_,identity=self._entries[dest]
            if (root,parts)!=(old_root,old_parts) or identity[5]>cap:
                raise ValueError('conflicting projection destination')
            self._check(dest)
            return identity[5]
        if len(self._entries)>=MAX_FILES or any(
                dest[:len(d)]==d or d[:len(dest)]==dest for d in self._entries):
            raise ValueError('projection count or path conflict')
        with _parent(root,parts[:-1]) as parent:
            fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=parent)
            try:
                s=os.fstat(fd)
                if (not stat.S_ISREG(s.st_mode) or s.st_uid!=os.geteuid()
                        or s.st_nlink!=1 or s.st_mode&0o022 or not 0<=s.st_size<=cap
                        or self._bytes+s.st_size>MAX_BYTES):
                    raise ValueError('unsafe projection file or byte limit')
                identity=_identity(s)
                if identity!=_identity(os.stat(parts[-1],dir_fd=parent,follow_symlinks=False)):
                    raise ValueError('projection source replaced')
                if any(v[3][:2]==identity[:2] for v in self._entries.values()):
                    raise ValueError('projection inode alias')
                self._entries[dest]=(root,parts,fd,identity)
                self._bytes+=s.st_size
            except BaseException:
                os.close(fd); raise
        return s.st_size

    def _check(self,dest):
        if self._closed: raise ValueError('projection closed')
        root,parts,fd,identity=self._entries[dest]
        with _parent(root,parts[:-1]) as parent:
            if (_identity(os.fstat(fd))!=identity or
                    _identity(os.stat(parts[-1],dir_fd=parent,follow_symlinks=False))!=identity):
                raise ValueError('projection source changed')
        return fd,identity

    def read(self,dest):
        """Bounded metadata read; caller must not use this for raw market bytes."""
        fd,identity=self._check(dest)
        size=identity[5]; raw=bytearray()
        while len(raw)<=size:
            chunk=os.pread(fd,min(65536,size+1-len(raw)),len(raw))
            if not chunk: break
            raw.extend(chunk)
        self._check(dest)
        if len(raw)!=size: raise ValueError('projection byte count changed')
        return bytes(raw)

    def descriptor(self,dest):
        """Borrowed descriptor, read-only; do not close or transfer ownership."""
        return self._check(dest)[0]

    def recheck(self):
        if self._closed: raise ValueError('projection closed')
        for dest in self._entries: self._check(dest)

    def destinations(self):
        if self._closed: raise ValueError('projection closed')
        return tuple(sorted(self._entries))

    def freeze(self):
        """Seal once; expose only the selected regular-file descriptors."""
        if self._closed or self._selection is not None:
            raise ValueError('projection cannot be frozen')
        self.recheck()
        self._selection=Selection((dest,self._entries[dest][2],self._entries[dest][3])
                                  for dest in self.destinations())
        return self._selection

    def totals(self):
        if self._closed: raise ValueError('projection closed')
        return len(self._entries),self._bytes
