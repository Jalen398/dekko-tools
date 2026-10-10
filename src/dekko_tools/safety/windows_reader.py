"""Windows-only guarded content reads. Never fall back to ordinary file opens."""
import ntpath
import os
import stat
from contextlib import ExitStack, contextmanager
from types import SimpleNamespace

from ..services.content_reader import CHUNK_BYTES, ReadProtectionUnavailable, ReadRejected
from ..services.filesystem import fingerprint, identity
from .paths import contains, unsafe_attributes


def _location(value):
    value = ntpath.normcase(ntpath.normpath(value))
    if not value.startswith('\\\\?\\volume{') or '}\\' not in value:
        raise ReadRejected('canonical_unavailable')
    return value


class WindowsContentReader:
    def __init__(self, policy, *, api=None):
        self.policy = policy
        self.api = api if api is not None else _NativeApi()
        self._root = None
        self._root_identity = None
        self._blocked = ()

    def prepare(self, root, root_identity):
        """Establish the scan's root snapshot and required canonical protection.

        Called once before enumeration. Any failure aborts the scan, rather
        than turning an unusable safety configuration into per-file skips.
        """
        self._root = None
        try:
            root = self.policy.validate_root(root)
            with self._locked_path(root) as records:
                if root_identity is None or records[-1][2] != root_identity:
                    raise ReadRejected('changed')
            blocked = tuple(self.canonical_location(p, allow_missing=True)
                            for p in (*self.policy.protected, *self.policy.exclusions))
        except (OSError, ValueError, ReadRejected):
            raise ReadProtectionUnavailable() from None
        self._root, self._root_identity, self._blocked = root, root_identity, blocked

    @contextmanager
    def _locked_path(self, path, *, content=False):
        """Hold non-delete-sharing ancestor handles throughout each content unit.

        This prevents ancestor rename/replacement while a content handle is in use.
        Metadata-only canonicalization releases all handles on return.
        """
        parts = [*reversed(path.parents), path]
        if len(parts) > 256:
            raise ReadRejected('ancestry_limit')
        with ExitStack() as stack:
            records = []
            for index, part in enumerate(parts):
                before = part.lstat()
                reason = unsafe_attributes(before)
                if reason:
                    raise ReadRejected(reason)
                handle = self.api.open(part, content=content and index == len(parts) - 1)
                stack.callback(self.api.close, handle)
                info = self.api.stat(handle)
                reason = unsafe_attributes(info)
                if reason:
                    raise ReadRejected(reason)
                if identity(info) is None or identity(info) != identity(before):
                    raise ReadRejected('changed')
                if part == self._root and identity(info) != self._root_identity:
                    raise ReadRejected('changed_root')
                if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
                    raise ReadRejected('invalid_ancestor')
                records.append((part, handle, identity(info), _location(self.api.final_path(handle))))
            yield records

    def canonical_location(self, path, *, allow_missing=False):
        path = self.policy.normalize(path)
        missing = []
        while True:
            try:
                with self._locked_path(path) as records:
                    location = records[-1][3]
                return ntpath.join(location, *reversed(missing)) if missing else location
            except FileNotFoundError:
                if not allow_missing or path.parent == path:
                    raise ReadRejected('canonical_unavailable') from None
                missing.append(path.name)
                path = path.parent

    @contextmanager
    def open(self, entry, root):
        try:
            root = self.policy.validate_root(root)
            if self._root is None or root != self._root:
                raise ReadProtectionUnavailable()
            info, reason = self.policy.inspect(entry.path, root)
            if reason or info is None:
                raise ReadRejected(reason or 'unavailable')
            if entry.identity is None or fingerprint(info) != (entry.identity, entry.logical_bytes, entry.modified_ns):
                raise ReadRejected('changed')
            with self._locked_path(entry.path, content=True) as records:
                root_records = [item for item in records if item[0] == root]
                if len(root_records) != 1:
                    raise ReadRejected('outside_root')
                stream = _Stream(self, entry, root, records, root_records[0][3], self._blocked)
                stream.verify()
                yield stream
        except (OSError, ValueError):
            raise ReadRejected('unavailable') from None


class _Stream:
    def __init__(self, reader, entry, root, records, canonical_root, blocked):
        self.reader, self.entry, self.root = reader, entry, root
        self.records, self.canonical_root, self.blocked = records, canonical_root, blocked
        self.handle = records[-1][1]

    def verify(self):
        try:
            for path, handle, known, location in self.records:
                info = self.reader.api.stat(handle)
                reason = unsafe_attributes(info)
                if reason:
                    raise ReadRejected(reason)
                if identity(info) != known or _location(self.reader.api.final_path(handle)) != location:
                    raise ReadRejected('changed')
                current = path.lstat()
                if unsafe_attributes(current) or identity(current) != known:
                    raise ReadRejected('changed')
            info = self.reader.api.stat(self.handle)
            if not stat.S_ISREG(info.st_mode) or fingerprint(info) != (
                    self.entry.identity, self.entry.logical_bytes, self.entry.modified_ns):
                raise ReadRejected('changed')
            location = _location(self.reader.api.final_path(self.handle))
            if not contains(location, self.canonical_root, windows=True):
                raise ReadRejected('outside_root')
            reserved = {'recovery', '$recycle.bin', 'system volume information', '$windows.~bt', '$windows.~ws'}
            if any(part in reserved for part in location.split('\\')):
                raise ReadRejected('protected')
            if any(contains(location, p, windows=True) for p in self.blocked):
                raise ReadRejected('protected')
            if self.reader.policy.check(self.entry.path, self.root):
                raise ReadRejected('protected')
        except (OSError, ValueError):
            raise ReadRejected('unavailable') from None

    def read(self, amount):
        if type(amount) is not int or not 1 <= amount <= CHUNK_BYTES:
            raise ValueError('Invalid content read amount.')
        self.verify()
        try:
            return self.reader.api.read(self.handle, amount)
        except OSError:
            raise ReadRejected('unavailable') from None


class _NativeApi:
    def __init__(self):
        if os.name != 'nt':
            raise ReadRejected('capability_unavailable')
        import ctypes
        import msvcrt
        from ctypes import wintypes
        self.ctypes, self.msvcrt = ctypes, msvcrt
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.create = kernel.CreateFileW
        self.create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        self.create.restype = wintypes.HANDLE
        self.close_handle = kernel.CloseHandle
        self.close_handle.argtypes = [wintypes.HANDLE]
        self.close_handle.restype = wintypes.BOOL
        self.final = kernel.GetFinalPathNameByHandleW
        self.final.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        self.final.restype = wintypes.DWORD

        class FileInfo(ctypes.Structure):
            _fields_ = [('attributes', wintypes.DWORD), ('creation', wintypes.FILETIME),
                        ('access', wintypes.FILETIME), ('write', wintypes.FILETIME),
                        ('volume', wintypes.DWORD), ('size_high', wintypes.DWORD),
                        ('size_low', wintypes.DWORD), ('links', wintypes.DWORD),
                        ('index_high', wintypes.DWORD), ('index_low', wintypes.DWORD)]
        self.info_type = FileInfo
        self.get_info = kernel.GetFileInformationByHandle
        self.get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(FileInfo)]
        self.get_info.restype = wintypes.BOOL

    def open(self, path, *, content=False):
        # READ sharing only: reject active writers and hold rename/delete locks.
        # Metadata opens request no data access; no backup privilege is enabled.
        handle = self.create(str(path), 0x80000000 if content else 0, 1, None, 3,
                             0x00200000 | 0x00100000 | 0x02000000, None)
        if handle == self.ctypes.c_void_p(-1).value:
            raise self.ctypes.WinError(self.ctypes.get_last_error())
        try:
            return self.msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
        except BaseException:
            self.close_handle(handle)
            raise

    def close(self, descriptor):
        os.close(descriptor)

    def stat(self, descriptor):
        info = os.fstat(descriptor)
        native = self.info_type()
        if not self.get_info(self.msvcrt.get_osfhandle(descriptor), self.ctypes.byref(native)):
            raise self.ctypes.WinError(self.ctypes.get_last_error())
        return SimpleNamespace(st_dev=info.st_dev, st_ino=info.st_ino,
                               st_size=info.st_size, st_mtime_ns=info.st_mtime_ns,
                               st_mode=info.st_mode, st_file_attributes=native.attributes)

    def final_path(self, descriptor):
        size = 512
        while size <= 32768:
            buffer = self.ctypes.create_unicode_buffer(size)
            used = self.final(self.msvcrt.get_osfhandle(descriptor), buffer, size, 1)
            if not used:
                raise self.ctypes.WinError(self.ctypes.get_last_error())
            if used < size:
                return buffer.value
            size = used + 1
        raise ReadRejected('canonical_unavailable')

    def read(self, descriptor, amount):
        return os.read(descriptor, amount)
