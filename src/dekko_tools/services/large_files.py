"""Large-file query, identity accounting, batches and explicit scan outcomes."""
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone

from .file_models import ScanEvent, ScanProgress, ScanResult
from .filesystem import walk_files


def matches(entry, query):
    if entry.logical_bytes < query.minimum_bytes:
        return False
    if query.maximum_bytes is not None and entry.logical_bytes > query.maximum_bytes:
        return False
    if query.extensions and entry.path.suffix.casefold() not in {e.casefold() for e in query.extensions}:
        return False
    if query.modified_after and entry.modified_ns < int(query.modified_after.timestamp() * 1_000_000_000):
        return False
    if query.modified_before and entry.modified_ns > int(query.modified_before.timestamp() * 1_000_000_000):
        return False
    return True


def scan_large_files(task_id, query, policy, cancel, emit, *, max_entries=100_000,
                     batch_size=200, max_pending=10_000, max_inspected=1_000_000):
    started = datetime.now(timezone.utc)
    entries, batch, seen = [], [], set()
    progress = ScanProgress(task_id)
    extra_skips = Counter()
    limited = False

    def send(event):
        if not emit(event):
            cancel.set()

    def report(value):
        nonlocal progress
        counts = Counter(dict(value.skip_counts)) + extra_skips
        progress = replace(value, matched=len(entries), skipped=sum(counts.values()),
                           skip_counts=tuple(sorted(counts.items())))
        send(ScanEvent(task_id, 'progress', progress))

    walker = walk_files(task_id, query, policy, cancel, report,
                        max_pending=max_pending, max_inspected=max_inspected)
    try:
        for entry in walker:
            if cancel.is_set():
                break
            if not matches(entry, query):
                continue
            if entry.identity is not None and entry.identity in seen:
                extra_skips['hard-link'] += 1
                continue
            if entry.identity is not None:
                seen.add(entry.identity)
            entries.append(entry)
            batch.append(entry)
            if len(batch) >= batch_size:
                send(ScanEvent(task_id, 'batch', tuple(batch)))
                batch.clear()
            if len(entries) >= max_entries:
                limited = True
                break
    finally:
        walker.close()
    if batch and not cancel.is_set():
        send(ScanEvent(task_id, 'batch', tuple(batch)))
    if limited:
        progress = replace(progress, limit_reason='matching-entries')
    outcome = ('CANCELLED' if cancel.is_set() else 'RESULT LIMIT REACHED' if progress.limit_reason
               else 'COMPLETED WITH SKIPS' if progress.skipped else 'SCAN COMPLETE')
    entries.sort(key=lambda entry: (-entry.logical_bytes, str(entry.path).casefold(), str(entry.path)))
    return ScanResult(task_id, tuple(entries), sum(e.logical_bytes for e in entries), outcome,
                      started, datetime.now(timezone.utc), progress, progress.skip_counts)
