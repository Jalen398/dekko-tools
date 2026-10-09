"""Windows policy discovery through shell APIs; never environment-only guesses."""
import ctypes
import os
from pathlib import Path

from .paths import PathPolicy


def windows_policy(exclusions: tuple[Path, ...], app_paths: tuple[Path, ...]) -> PathPolicy:
    if os.name != 'nt':
        raise OSError('File scanning requires Windows.')
    from ctypes import wintypes
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    known = shell.SHGetFolderPathW
    known.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR]
    known.restype = ctypes.c_long
    protected = []
    # Windows, Program Files, Program Files x86, Common AppData, Local/Roaming AppData.
    for csidl in (0x24, 0x26, 0x2A, 0x23, 0x1C, 0x1A):
        buffer = ctypes.create_unicode_buffer(32768)
        if known(None, csidl, None, 0, buffer) != 0 or not buffer.value:
            raise OSError('Required protected folder discovery failed.')
        protected.append(Path(buffer.value))
    drive_type = kernel.GetDriveTypeW
    drive_type.argtypes = [wintypes.LPCWSTR]
    drive_type.restype = wintypes.UINT
    return PathPolicy(tuple(dict.fromkeys([*protected, *app_paths])), exclusions,
                      windows=True, local_drive=lambda drive: drive_type(drive) in (2, 3))
