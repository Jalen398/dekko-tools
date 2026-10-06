"""Conservative path checks. These read-only checks are not deletion authority."""
import ntpath
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


def contains(path, root, *, windows=False):
    flavour = ntpath if windows else os.path
    p, r = (flavour.normcase(flavour.abspath(str(x))) for x in (path, root))
    try:
        return flavour.commonpath((p, r)) == r
    except ValueError:
        return False


def unsafe_attributes(info):
    if stat.S_ISLNK(info.st_mode):
        return 'link'
    attributes = getattr(info, 'st_file_attributes', 0)
    if attributes & 0x400:
        return 'reparse'
    if attributes & (0x1000 | 0x40000 | 0x400000):
        return 'offline'
    return None


@dataclass(frozen=True)
class PathPolicy:
    protected: tuple[Path, ...] = ()
    exclusions: tuple[Path, ...] = ()
    windows: bool = os.name == 'nt'
    local_drive: Callable[[str], bool] | None = None

    def normalize(self, path):
        raw = str(path)
        if not raw or '\x00' in raw:
            raise ValueError('Choose a valid local folder.')
        if self.windows:
            raw = raw.replace('/', '\\')
            drive, tail = ntpath.splitdrive(raw)
            parts = tail.split('\\')
            if (raw.startswith('\\') or len(drive) != 2 or drive[1] != ':'
                    or not drive[0].isalpha() or not tail.startswith('\\')
                    or any(p == '..' or p.endswith((' ', '.')) or '~' in p
                           or any(c in p for c in ':*?<>|"') for p in parts if p)):
                raise ValueError('Use a full local path without aliases or device namespaces.')
            raw = ntpath.normpath(raw)
        elif not os.path.isabs(raw):
            raise ValueError('Choose an absolute local folder.')
        return Path(os.path.normpath(raw))

    def check(self, path, root):
        if not contains(path, root, windows=self.windows):
            return 'outside-root'
        if any(contains(path, p, windows=self.windows) for p in self.protected):
            return 'protected'
        if any(contains(path, p, windows=self.windows) for p in self.exclusions):
            return 'excluded'
        if self.windows:
            parts = ntpath.normpath(str(path)).replace('/', '\\').split('\\')
            if any(p.casefold() in {'system volume information', '$recycle.bin', 'recovery', '$windows.~bt', '$windows.~ws'} for p in parts):
                return 'protected'
        return None

    def inspect(self, path, root):
        """Check every ancestor without resolving/following reparse paths."""
        reason = self.check(path, root)
        if reason:
            return None, reason
        try:
            self.normalize(path)
            info = None
            for part in [*reversed(path.parents), path]:
                info = part.lstat()
                reason = unsafe_attributes(info)
                if reason:
                    return None, reason
            return info, None
        except (OSError, ValueError):
            return None, 'unavailable'

    def validate_root(self, root):
        path = self.normalize(root)
        if self.local_drive and not self.local_drive(path.anchor):
            raise ValueError('Only local fixed or removable drives are supported.')
        info, reason = self.inspect(path, path)
        if reason or info is None or not stat.S_ISDIR(info.st_mode):
            raise ValueError('Folder is protected, excluded, linked, offline or unavailable.')
        return path
