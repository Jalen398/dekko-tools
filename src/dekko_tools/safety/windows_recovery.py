"""Windows recovery mutations retain the validated handle until completion."""
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from datetime import datetime, timezone
import ntpath
import os
from uuid import uuid4

from .paths import PathPolicy, contains
from ..services.recovery_models import FileStamp, RecoveryEntry, RecoveryOutcome


class NativeRecoveryApi:
    def __init__(self):
        if os.name != 'nt':
            raise OSError('Windows recovery unavailable')
        import ctypes as c
        from ctypes import wintypes as w
        self.c, self.w = c, w
        k = c.WinDLL('kernel32', use_last_error=True)
        self.create = k.CreateFileW
        self.create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
        self.create.restype = w.HANDLE
        self.close = k.CloseHandle
        self.close.argtypes, self.close.restype = [w.HANDLE], w.BOOL
        self.final = k.GetFinalPathNameByHandleW
        self.final.argtypes, self.final.restype = [w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD], w.DWORD
        self.set_info = k.SetFileInformationByHandle
        self.set_info.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD]
        self.set_info.restype = w.BOOL
        nt = c.WinDLL('ntdll')
        self.nt_set = nt.NtSetInformationFile
        self.nt_set.argtypes = [w.HANDLE, w.LPVOID, w.LPVOID, w.ULONG, c.c_int]
        self.nt_set.restype = c.c_long
        self.nt_error = nt.RtlNtStatusToDosError
        self.nt_error.argtypes, self.nt_error.restype = [c.c_long], w.ULONG

        class Info(c.Structure):
            _fields_ = [('attributes', w.DWORD), ('creation', w.FILETIME), ('access', w.FILETIME),
                        ('write', w.FILETIME), ('volume', w.DWORD), ('size_high', w.DWORD),
                        ('size_low', w.DWORD), ('links', w.DWORD), ('index_high', w.DWORD), ('index_low', w.DWORD)]
        self.Info = Info
        self.get_info = k.GetFileInformationByHandle
        self.get_info.argtypes, self.get_info.restype = [w.HANDLE, c.POINTER(Info)], w.BOOL
        class Identity(c.Structure):
            _fields_ = [('volume', c.c_ulonglong), ('identifier', c.c_ubyte * 16)]
        self.Identity = Identity
        self.get_identity = k.GetFileInformationByHandleEx
        self.get_identity.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD]
        self.get_identity.restype = w.BOOL
        self.drive_type = k.GetDriveTypeW
        self.drive_type.argtypes, self.drive_type.restype = [w.LPCWSTR], w.UINT
        self.volume_info = k.GetVolumeInformationW
        self.volume_info.argtypes = [w.LPCWSTR, w.LPWSTR, w.DWORD, c.POINTER(w.DWORD),
                                     c.POINTER(w.DWORD), c.POINTER(w.DWORD), w.LPWSTR, w.DWORD]
        self.volume_info.restype = w.BOOL

    def _check(self, result):
        if not result:
            raise self.c.WinError(self.c.get_last_error())
        return result

    def supported(self, path):
        fs = self.c.create_unicode_buffer(64)
        self._check(self.volume_info(str(path.anchor), None, 0, None, None, None, fs, len(fs)))
        return self.drive_type(str(path.anchor)) == 3 and fs.value == 'NTFS'

    @contextmanager
    def opened(self, path, *, directory=False):
        # FILE_LIST_DIRECTORY participates in share accounting, unlike metadata-only access.
        access, share = (1, 3) if directory else (0x80000000 | 0x10000, 1)
        h = self.create(str(path), access, share, None, 3, 0x02000000 | 0x00200000 | 0x00100000, None)
        if h == self.c.c_void_p(-1).value:
            raise self.c.WinError(self.c.get_last_error())
        try:
            info = self.info(h)
            if bool(info.attributes & 0x10) != directory:
                raise ValueError('Unexpected file kind')
            yield h
        finally:
            self.close(h)

    def info(self, h):
        info = self.Info()
        self._check(self.get_info(h, self.c.byref(info)))
        if info.attributes & (0x400 | 0x1000 | 0x40000 | 0x400000):
            raise ValueError('Reparse/offline entry')
        return info

    def stamp(self, h):
        info = self.info(h)
        def ns(value):
            return (((value.dwHighDateTime << 32) | value.dwLowDateTime) - 116444736000000000) * 100
        identity = self.Identity()
        self._check(self.get_identity(h, 18, self.c.byref(identity), self.c.sizeof(identity)))
        return FileStamp(str(identity.volume), int.from_bytes(bytes(identity.identifier), 'little'),
                         (info.size_high << 32) | info.size_low, ns(info.write), ns(info.creation), info.links)

    def location(self, h):
        buffer = self.c.create_unicode_buffer(32768)
        n = self._check(self.final(h, buffer, len(buffer), 1))
        if n >= len(buffer):
            raise ValueError('Canonical path unavailable')
        return ntpath.normcase(buffer.value)

    def read_small(self, handle, maximum=4096):
        if self.stamp(handle).size > maximum:
            raise ValueError('Registration exceeds size limit')
        c, w = self.c, self.w
        read = c.WinDLL('kernel32', use_last_error=True).ReadFile
        read.argtypes = [w.HANDLE, w.LPVOID, w.DWORD, c.POINTER(w.DWORD), w.LPVOID]
        read.restype = w.BOOL
        buffer, count = c.create_string_buffer(maximum), w.DWORD()
        self._check(read(handle, buffer, maximum, c.byref(count), None))
        return buffer.raw[:count.value]

    def rename(self, h, destination, name):
        if not name or name != ntpath.basename(name) or any(c in name for c in '\\/:\x00'):
            raise ValueError('Invalid destination basename')
        c, w = self.c, self.w
        class Rename(c.Structure):
            _fields_ = [('flags', w.DWORD), ('root', w.HANDLE), ('length', w.DWORD), ('name', w.WCHAR * 1)]
        encoded = name.encode('utf-16-le')
        buffer = c.create_string_buffer(max(c.sizeof(Rename), Rename.name.offset + len(encoded) + 2))
        record = Rename.from_buffer(buffer)
        record.flags, record.root, record.length = 0, destination, len(encoded)
        c.memmove(c.addressof(buffer) + Rename.name.offset, encoded, len(encoded))
        # kernel32 rejects non-NULL RootDirectory on supported Windows builds.
        # The documented user-mode native call preserves the pinned root handle.
        class IoStatus(c.Structure):
            _fields_ = [('status_or_pointer', c.c_void_p), ('information', c.c_size_t)]
        iosb = IoStatus()
        status = self.nt_set(h, c.byref(iosb), buffer, len(buffer), 10)
        if status != 0:
            raise c.WinError(self.nt_error(status))


class WindowsRecoveryAdapter:
    def __init__(self, root, policy_factory):
        self.root, self.policy_factory = root, policy_factory
        self.api = NativeRecoveryApi()
        self.validate_root = None

    def _directories(self, path, stack):
        path = PathPolicy(windows=True).normalize(path)
        parts = [*reversed(path.parents), path]
        if len(parts) > 256:
            raise ValueError('Ancestor limit')
        records = []
        for part in parts:
            before = part.lstat()
            h = stack.enter_context(self.api.opened(part, directory=True))
            stamp = self.api.stamp(h)
            if (int(stamp.volume_id), stamp.file_id) != (before.st_dev, before.st_ino):
                raise ValueError('Ancestor changed')
            records.append((str(part), stamp.volume_id, stamp.file_id, h))
        return records

    def _root_guard(self, stack):
        records = self._directories(self.root.path, stack)
        _, volume, file_id, h = records[-1]
        if (volume, file_id) != (self.root.volume_id, self.root.file_id) or not self.api.supported(self.root.path):
            raise ValueError('Recovery root changed or unsupported')
        if self.validate_root:
            self.validate_root()
        return h

    def observe(self, entry):
        """True=exact identity/stamp, False=absent, None=changed/unknown."""
        if entry.root != self.root:
            raise ValueError('Recovery registration changed')
        with ExitStack() as stack:
            self._root_guard(stack)
            def inspect(path, original=False):
                try:
                    with ExitStack() as parents:
                        records = self._directories(path.parent, parents)
                        if original and tuple((p, v, i) for p, v, i, _ in records) != entry.ancestors:
                            return None
                        try:
                            with self.api.opened(path) as handle:
                                return True if self.api.stamp(handle) == entry.stamp else None
                        except FileNotFoundError:
                            return False
                except (OSError, ValueError):
                    return None
            return inspect(entry.original, True), inspect(self.root.path / entry.payload_name)

    @contextmanager
    def hold_original(self, candidate):
        node = candidate.node
        if node.kind != 'file' or not node.eligible or node.identity is None:
            raise ValueError('Not an eligible reviewed file')
        with ExitStack() as stack:
            root = self._root_guard(stack)
            records = self._directories(node.path.parent, stack)
            observed = {p: (int(v), i) for p, v, i, _ in records}
            if any(observed.get(str(n.path)) != n.identity for n in candidate.ancestors):
                raise ValueError('Scanned ancestor changed')
            h = stack.enter_context(self.api.opened(node.path))
            stamp = self.api.stamp(h)
            if ((int(stamp.volume_id), stamp.file_id) != node.identity or stamp.size != node.logical_bytes
                    or stamp.modified_ns != node.modified_ns or stamp.links != 1
                    or stamp.volume_id != self.root.volume_id):
                raise ValueError('Reviewed file changed or unsupported')
            policy = self.policy_factory()
            if not policy.eligibility(node.path, 'file')[0] or contains(node.path, self.root.path, windows=True):
                raise ValueError('Protected location')
            # Resolve canonical protection while source and ancestry remain guarded.
            if getattr(policy, '_blocked', ()) and any(
                    contains(self.api.location(h), p, windows=True) for p in policy._blocked):
                raise ValueError('Protected alias')
            key = uuid4().hex
            entry = RecoveryEntry(key, node.path, tuple((p, v, i) for p, v, i, _ in records),
                                  key + '.payload', stamp, self.root, datetime.now(timezone.utc).isoformat(),
                                  'preparing-move', 0)
            yield GuardedRecoveryFile(self, h, root, records[-1][3], entry)

    @contextmanager
    def hold_stored(self, entry):
        if entry.root != self.root or entry.state not in {'stored', 'preparing-restore', 'preparing-purge', 'conflict'}:
            raise ValueError('Unregistered recovery entry')
        with ExitStack() as stack:
            root = self._root_guard(stack)
            h = stack.enter_context(self.api.opened(self.root.path / entry.payload_name))
            if self.api.stamp(h) != entry.stamp or entry.stamp.links != 1:
                raise ValueError('Recovery payload changed')
            yield GuardedRecoveryFile(self, h, root, None, entry, stack)


class GuardedRecoveryFile:
    def __init__(self, adapter, handle, root_handle, original_parent, entry, stack=None):
        self.adapter, self.handle, self.root_handle = adapter, handle, root_handle
        self.original_parent, self.entry, self.stack = original_parent, entry, stack
        self._used = False

    def _rename(self, destination, name, state, status):
        if self._used:
            raise ValueError('Guard already consumed')
        self._used = True
        self.adapter.api.rename(self.handle, destination, name)
        self.entry = replace(self.entry, stamp=self.adapter.api.stamp(self.handle), state=state)
        return RecoveryOutcome(self.entry.entry_id, status, '', self.entry.stamp.size)

    def move_to_recovery(self):
        if self.original_parent is None:
            raise ValueError('Original guard required')
        return self._rename(self.root_handle, self.entry.payload_name, 'stored', 'moved')

    def restore(self):
        if self.stack is None:
            raise ValueError('Stored guard required')
        records = self.adapter._directories(self.entry.original.parent, self.stack)
        if tuple((p, v, i) for p, v, i, _ in records) != self.entry.ancestors:
            raise ValueError('Restore parent changed')
        policy = self.adapter.policy_factory()
        if not policy.eligibility(self.entry.original, 'file')[0]:
            raise ValueError('Restore location protected')
        return self._rename(records[-1][3], self.entry.original.name, 'restored', 'restored')

    def purge(self):
        if (self.stack is None or self._used or not self.entry.acknowledged
                or self.entry.state not in {'stored', 'preparing-purge'}):
            raise ValueError('Acknowledged stored guard required')
        self._used = True
        c, w = self.adapter.api.c, self.adapter.api.w
        disposition = w.BOOL(True)
        self.adapter.api._check(self.adapter.api.set_info(self.handle, 4, c.byref(disposition), c.sizeof(disposition)))
        # Completion is established only after context exit closes this handle.
        return RecoveryOutcome(self.entry.entry_id, 'purge-requested', '', self.entry.stamp.size)
