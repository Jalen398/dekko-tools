"""Read-only inventory policy, separate from selection eligibility and deletion."""
import os
from pathlib import Path

from .paths import PathPolicy, contains
from ..services.content_reader import ReadRejected


class StoragePolicy:
    def __init__(self, protected=(), exclusions=(), profiles=(), *, windows=False,
                 protection_ready=True, canonical=None):
        self.base = PathPolicy(exclusions=tuple(exclusions), windows=windows)
        self.protected = tuple(protected)
        self.profiles = tuple(profiles)
        self.protection_ready = protection_ready
        self.windows = windows
        self._canonical = canonical
        self._blocked = ()
        if canonical and protection_ready:
            try:
                self._blocked = tuple(canonical(p) for p in (*protected, *exclusions))
            except (OSError, ValueError, ReadRejected):
                self.protection_ready = False

    def inspect(self, path, root):
        return self.base.inspect(path, root)

    def validate_root(self, root):
        return self.base.validate_root(root)

    def canonical_root(self, root):
        return self._canonical(root) if self._canonical else str(root.resolve())

    def eligibility(self, path, kind):
        if not self.protection_ready:
            return False, 'protection unavailable'
        if kind == 'directory' and (path.parent == path or path in self.profiles):
            return False, 'drive/profile root'
        if any(contains(path, p, windows=self.windows) for p in self.protected):
            return False, 'protected'
        if self.base.check(path, Path(path.anchor)):
            return False, 'excluded/protected'
        if self._canonical:
            try:
                location = self._canonical(path)
                if any(contains(location, p, windows=True) for p in self._blocked):
                    return False, 'protected alias'
                if kind == 'directory' and any(location == self._canonical(p) for p in self.profiles):
                    return False, 'profile root'
            except (OSError, ValueError, ReadRejected):
                return False, 'identity unavailable'
        return True, ''


def coalesce_roots(roots, policy):
    result = []
    for root in roots:
        root = policy.base.normalize(root)
        try:
            key = policy.canonical_root(root)
        except (OSError, ValueError, ReadRejected):
            key = str(root)  # Retain unavailable roots for an explicit partial result.
        if any(contains(key, old, windows=policy.windows) for _, old in result):
            continue
        result = [(p, old) for p, old in result if not contains(old, key, windows=policy.windows)]
        result.append((root, key))
    return tuple(p for p, _ in result)


def make_storage_policy(exclusions=(), app_paths=()):
    if os.name != 'nt':
        raise OSError('Storage inventory requires Windows.')
    from .windows_paths import windows_policy
    from .windows_reader import WindowsContentReader
    from .paths import unsafe_attributes
    import ctypes
    from ctypes import wintypes
    try:
        original = windows_policy(tuple(exclusions), tuple(app_paths))
        shell = ctypes.WinDLL('shell32')
        known = shell.SHGetFolderPathW
        known.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.HANDLE, ctypes.c_uint, wintypes.LPWSTR]
        known.restype = ctypes.c_long
        buffer = ctypes.create_unicode_buffer(32768)
        if known(None, 0x28, None, 0, buffer) != 0 or not buffer.value:
            raise OSError('Profile discovery unavailable')
        reader = WindowsContentReader(PathPolicy(windows=True))
        def canonical(path):
            # Metadata handles only. No content reads and no retained mutation authority.
            if path.exists() and unsafe_attributes(path.lstat()):
                raise ValueError('Unsupported path')
            return reader.canonical_location(path, allow_missing=True)
        return StoragePolicy(original.protected, exclusions, (Path(buffer.value),),
                             windows=True, canonical=canonical)
    except (OSError, ValueError, ReadRejected):
        return StoragePolicy(exclusions=exclusions, windows=True, protection_ready=False)
