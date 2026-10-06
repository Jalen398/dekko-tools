"""Bounded, iterative metadata-only enumeration. No file contents are opened."""
import os
import stat
import time
from collections import Counter, deque
from dataclasses import replace
from pathlib import Path

from .file_models import FileEntry, ScanProgress


def identity(info):
    return (info.st_dev, info.st_ino) if info.st_ino else None


def fingerprint(info):
    return identity(info), info.st_size, info.st_mtime_ns


def walk_files(task_id, query, policy, cancel, report, *, max_pending=10_000, max_inspected=1_000_000):
    policy = replace(policy, exclusions=(*policy.exclusions, *query.exclusions))
    root = policy.validate_root(query.root)
    start = root / Path(query.subfolder.replace('\\', '/'))
    policy.validate_root(start)
    if policy.check(start, root):
        raise ValueError('Subfolder is outside the allowed root.')
    queue = deque([(start, identity(start.lstat()))])
    skipped = Counter()
    inspected = 0
    limit = ''
    began = time.monotonic()
    last_report = began - 1

    def progress(force=False):
        nonlocal last_report
        now = time.monotonic()
        if force or now - last_report >= 0.1:
            report(ScanProgress(task_id, inspected, 0, sum(skipped.values()), now - began,
                                tuple(sorted(skipped.items())), limit))
            last_report = now
    try:
        while queue and not cancel.is_set() and not limit:
            directory, expected = queue.popleft()
            info, reason = policy.inspect(directory, root)
            if reason or info is None:
                skipped[reason or 'unavailable'] += 1
                continue
            if identity(info) != expected:
                skipped['changed'] += 1
                continue
            try:
                with os.scandir(directory) as children:
                    for child in children:
                        if cancel.is_set():
                            break
                        if inspected >= max_inspected:
                            limit = 'inspected-entries'
                            break
                        inspected += 1
                        path = Path(child.path)
                        info, reason = policy.inspect(path, root)
                        if reason or info is None:
                            skipped[reason or 'unavailable'] += 1
                        elif stat.S_ISDIR(info.st_mode):
                            if len(queue) >= max_pending:
                                limit = 'pending-directories'
                                break
                            queue.append((path, identity(info)))
                        elif stat.S_ISREG(info.st_mode):
                            again, reason = policy.inspect(path, root)
                            if reason or again is None or fingerprint(info) != fingerprint(again):
                                skipped[reason or 'changed'] += 1
                            else:
                                yield FileEntry(path, str(path.relative_to(root)), info.st_size,
                                                info.st_mtime_ns, identity(info),
                                                getattr(info, 'st_file_attributes', 0))
                        else:
                            skipped['non-regular'] += 1
                        progress()
            except OSError:
                skipped['unavailable'] += 1
            progress()
    finally:
        progress(True)
