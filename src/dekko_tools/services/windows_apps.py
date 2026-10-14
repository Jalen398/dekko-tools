"""Bounded Windows inventory. Never execute uninstall registry strings."""
import ctypes
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from uuid import uuid4

from .app_models import AppInventory, AppRecord

KEY = r'Software\Microsoft\Windows\CurrentVersion\Uninstall'
STORE_SCRIPT = """$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new();
@(Get-AppxPackage -PackageTypeFilter Main | Select-Object PackageFullName,Name,@{Name='Version';Expression={$_.Version.ToString()}},Publisher,NonRemovable,IsFramework,IsResourcePackage) | ConvertTo-Json -Compress"""


def system_directory():
    if os.name != 'nt':
        raise OSError('Windows required')
    buffer = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if not 0 < length < len(buffer):
        raise OSError('System directory unavailable')
    return Path(buffer.value)


def bounded_output(argv, cancel, *, timeout=30, max_bytes=8 * 1024 * 1024):
    """Drain a fixed read-only command with bounded memory and a deadline."""
    process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               shell=False, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    chunks = Queue(maxsize=8)
    stop = Event()

    def read():
        try:
            while not stop.is_set():
                data = process.stdout.read(4096)
                while not stop.is_set():
                    try:
                        chunks.put(data, timeout=.05)
                        break
                    except __import__('queue').Full:
                        pass
                if not data:
                    return
        finally:
            process.stdout.close()

    Thread(target=read, daemon=True).start()
    result = bytearray()
    deadline = time.monotonic() + timeout
    try:
        while True:
            if cancel.is_set() or time.monotonic() >= deadline:
                raise TimeoutError('Inventory cancelled or timed out')
            try:
                data = chunks.get(timeout=.05)
            except Empty:
                continue
            if not data:
                break
            if len(result) + len(data) > max_bytes:
                raise ValueError('Inventory output limit')
            result.extend(data)
        if process.wait(timeout=max(.01, deadline - time.monotonic())):
            raise OSError('Inventory command failed')
        return bytes(result)
    finally:
        stop.set()
        if process.poll() is None:
            process.kill()  # Only our read-only inventory subprocess.
        process.wait(timeout=2)


class WindowsAppsAdapter:
    def sources(self):
        if os.name != 'nt':
            raise OSError('Installed-app discovery requires Windows')
        return ('desktop:user:32', 'desktop:user:64',
                'desktop:machine:32', 'desktop:machine:64', 'store')

    def entries(self, source, cancel):
        if source == 'store':
            command = system_directory() / 'WindowsPowerShell/v1.0/powershell.exe'
            data = json.loads(bounded_output([str(command), '-NoLogo', '-NoProfile',
                                             '-NonInteractive', '-Command', STORE_SCRIPT], cancel))
            if data is None:
                return
            for item in data if isinstance(data, list) else [data]:
                if not isinstance(item, dict):
                    raise ValueError('Invalid package data')
                yield {'identity': item.get('PackageFullName'), 'scope': 'user',
                       'name': item.get('Name'), 'publisher': item.get('Publisher', ''),
                       'version': str(item.get('Version', '')),
                       'protected': any(item.get(k, True) is not False
                                        for k in ('NonRemovable', 'IsFramework', 'IsResourcePackage'))}
            return
        import winreg
        _, scope, view = source.split(':')
        hive = winreg.HKEY_CURRENT_USER if scope == 'user' else winreg.HKEY_LOCAL_MACHINE
        access = winreg.KEY_READ | (winreg.KEY_WOW64_32KEY if view == '32' else winreg.KEY_WOW64_64KEY)
        try:
            root = winreg.OpenKey(hive, KEY, 0, access)
        except FileNotFoundError:
            return
        with root:
            count = winreg.QueryInfoKey(root)[0]
            for index in range(count):
                if cancel.is_set():
                    return
                key = winreg.EnumKey(root, index)
                with winreg.OpenKey(root, key, 0, access) as app:
                    def value(name, default=None):
                        try:
                            return winreg.QueryValueEx(app, name)[0]
                        except FileNotFoundError:
                            return default
                    if not value('DisplayName'):
                        continue
                    yield {'identity': key, 'scope': scope, 'name': value('DisplayName'),
                           'publisher': value('Publisher', ''), 'version': value('DisplayVersion', ''),
                           'estimated_kib': value('EstimatedSize'), 'icon': value('DisplayIcon'),
                           'protected': bool(value('SystemComponent', 0) or value('NoRemove', 0)
                                             or value('ParentKeyName') or value('ReleaseType')),
                           'uninstall': value('UninstallString', '')}


def _record(source, item):
    identity, name = item.get('identity'), item.get('name')
    if not isinstance(identity, str) or not identity or not isinstance(name, str) or not name.strip():
        raise ValueError('Missing app identity')
    scope = item.get('scope', 'user')
    app_id = json.dumps([source, scope, identity], separators=(',', ':'))
    size = item.get('estimated_kib')
    size = size * 1024 if type(size) is int and 0 <= size <= (2**63 - 1) // 1024 else None
    protected = bool(item.get('protected', False))
    # Direct uninstall is enabled only by a later validated platform adapter.
    action = 'unavailable' if protected else 'windows_settings'
    fingerprint = hashlib.sha256(json.dumps(item, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    return AppRecord(app_id, name, str(item.get('publisher') or ''), scope, source, size,
                     item.get('icon') if isinstance(item.get('icon'), str) else None,
                     (), protected, fingerprint, action, str(item.get('version') or ''), identity)


def discover_apps(cancel: Event, *, adapter=None, max_records=20_000) -> AppInventory:
    if max_records < 1:
        raise ValueError('Positive inventory bound required')
    adapter = adapter or WindowsAppsAdapter()
    records, issues = {}, []
    try:
        sources = adapter.sources()
    except (OSError, ValueError):
        return AppInventory(uuid4().hex, (), False, ('unsupported_or_unavailable',))
    inspected = 0
    for source in sources:
        if cancel.is_set():
            issues.append('cancelled')
            break
        try:
            for item in adapter.entries(source, cancel):
                if cancel.is_set() or inspected >= max_records:
                    issues.append('cancelled' if cancel.is_set() else 'record_limit')
                    break
                inspected += 1
                try:
                    record = _record(source, item)
                except (TypeError, ValueError):
                    issues.append('invalid_record')
                    continue
                records[record.app_id] = record
        except (OSError, ValueError, TimeoutError):
            issues.append(f'{source}:unavailable')
        if cancel.is_set() or inspected >= max_records:
            if 'record_limit' not in issues:
                issues.append('cancelled' if cancel.is_set() else 'record_limit')
            break
    ordered = tuple(sorted(records.values(), key=lambda a: (a.estimated_bytes is None,
                           -(a.estimated_bytes or 0), a.name.casefold(), a.app_id)))
    return AppInventory(uuid4().hex, ordered, not issues, tuple(dict.fromkeys(issues)))


def resolve_app(app_id: str, *, adapter=None) -> AppRecord | None:
    inventory = discover_apps(Event(), adapter=adapter)
    for app in inventory.apps:
        if app.app_id == app_id:
            return app
    if not inventory.complete:
        raise RuntimeError('Cannot verify app absence from partial inventory')
    return None
