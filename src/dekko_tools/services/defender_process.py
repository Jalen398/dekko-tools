"""Detached command construction, separate from the read-only timeout helper."""
import os
import subprocess
from .windows_apps import system_directory

WINDOWS = os.name == 'nt'


def scan_command(scan_type: str) -> list[str]:
    if scan_type not in {'QuickScan', 'FullScan'}:
        raise ValueError('Unsupported scan type')
    executable = system_directory() / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    script = ("$ErrorActionPreference='Stop'; try { Start-MpScan -ScanType " + scan_type
              + "; exit 0 } catch { exit 1 }")
    return [str(executable), '-NoProfile', '-NonInteractive', '-Command', script]


def launch_detached(argv: list[str]) -> subprocess.Popen:
    if not WINDOWS:
        raise OSError('Windows required')
    return subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, close_fds=True,
                            creationflags=0x8 | 0x200)  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
