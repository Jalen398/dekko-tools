"""Discover local drive targets without enumerating their contents."""
import os
from pathlib import Path

from .storage_models import DriveTarget


def discover_drives():
    if os.name != 'nt':
        raise OSError('Drive discovery requires Windows.')
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetLogicalDrives.restype = wintypes.DWORD
    kernel.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel.GetDriveTypeW.restype = wintypes.UINT
    kernel.GetVolumeNameForVolumeMountPointW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    kernel.GetVolumeNameForVolumeMountPointW.restype = wintypes.BOOL
    mask = kernel.GetLogicalDrives()
    if not mask:
        raise OSError('Drive discovery unavailable')
    result = []
    for index in range(26):
        if not mask & (1 << index):
            continue
        root = f'{chr(65 + index)}:\\'
        kind = kernel.GetDriveTypeW(root)
        if kind not in (2, 3):
            continue
        volume = ctypes.create_unicode_buffer(1024)
        ready = bool(kernel.GetVolumeNameForVolumeMountPointW(root, volume, len(volume)))
        result.append(DriveTarget(root, Path(root), root, 'fixed' if kind == 3 else 'removable', ready,
                                  '' if ready else 'Unavailable or no media', volume.value or None))
    return tuple(result)
