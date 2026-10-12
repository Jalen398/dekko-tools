"""Fixture-only prerequisite probe. No shell recycling and no product adapter.

Run directly on Windows to print evidence about handle sharing, NOT evidence
that IFileOperation targets a locked identity or that recycling is safe.
"""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from uuid import uuid4

REFERENCES = [
    'https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew',
    'https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperation-deleteitem',
    'https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperationprogresssink-predeleteitem',
]


def _identity(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise ValueError('reparse fixture rejected')
    return info.st_dev, info.st_ino, info.st_mode


class FixtureScope:
    """Own a fresh temporary root; never accept an external target directory."""

    def __init__(self):
        self._temp = tempfile.TemporaryDirectory(prefix='dekko-recycle-probe-')
        self._root = Path(self._temp.name)
        self._root_id = _identity(self._root)
        self._files = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._temp.cleanup()

    def create(self):
        if _identity(self._root) != self._root_id:
            raise ValueError('root changed')
        key = uuid4().hex
        path = self._root / (key + '.txt')
        with path.open('xb') as stream:
            stream.write(b'dekko-cleanup-fixture')
        self._files[key] = path, _identity(path)
        return key

    def checked_path(self, key):
        if _identity(self._root) != self._root_id:
            raise ValueError('root changed')
        if key not in self._files:
            raise ValueError('unregistered fixture')
        path, identity = self._files[key]
        if _identity(path) != identity or not stat.S_ISREG(identity[2]):
            raise ValueError('fixture changed')
        return path


def capability_report(cases):
    return {'supported': False,
            'reason': 'identity_to_shell_mutation_contract_unproven',
            'platform': sys.platform, 'cases': cases, 'contract_references': REFERENCES}


_CHILD = '''
import json, os, pathlib, sys
source = pathlib.Path(sys.argv[1])
destination = source.with_suffix('.moved')
try:
    os.rename(source, destination)
except OSError as exc:
    print(json.dumps({'rename_error': exc.winerror}))
else:
    source.write_bytes(b'replacement-fixture')
    print(json.dumps({'rename_error': 0,
                      'replacement_differs': source.stat().st_ino != destination.stat().st_ino,
                      'original_preserved': destination.read_bytes() == b'dekko-cleanup-fixture'}))
'''


def probe_share_modes():
    """Open handles and rename owned fixtures; never call a deletion API."""
    if os.name != 'nt':
        raise RuntimeError('Windows required')
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                       ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes, close.restype = [wintypes.HANDLE], wintypes.BOOL
    invalid = ctypes.c_void_p(-1).value
    results = {}
    for name, sharing in (('deny_delete', 3), ('allow_delete', 7)):
        with FixtureScope() as scope:
            key = scope.create()
            path = scope.checked_path(key)
            # GENERIC_READ participates in share accounting; attributes-only does not.
            # OPEN_EXISTING, OPEN_REPARSE_POINT; fixture contents are not read here.
            held = create(str(path), 0x80000000, sharing, None, 3, 0x00200000, None)
            if held == invalid:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                # Request DELETE access only; never set deletion disposition.
                other = create(str(scope.checked_path(key)), 0x10000, 7, None, 3, 0x00200000, None)
                delete_error = ctypes.get_last_error() if other == invalid else 0
                if other != invalid:
                    close(other)
                result = subprocess.run(
                    [sys.executable, '-c', _CHILD, str(scope.checked_path(key))],
                    capture_output=True, text=True, check=True, timeout=20,
                )
                results[name] = json.loads(result.stdout)
                results[name]['delete_open_error'] = delete_error
            finally:
                close(held)
    return results


if __name__ == '__main__':
    observations = [probe_share_modes()] if os.name == 'nt' else []
    print(json.dumps(capability_report(observations), indent=2))
