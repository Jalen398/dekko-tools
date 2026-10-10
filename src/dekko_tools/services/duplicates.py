"""Bounded, cancellable exact-match grouping; no removal or persistent scan data."""
import hashlib
import time
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timezone

from ..safety.windows_reader import WindowsContentReader
from .content_reader import CHUNK_BYTES, ReadBudget, ReadCancelled, ReadLimitReached, ReadRejected
from .duplicate_models import DuplicateEvent, DuplicateGroup, DuplicateProgress, DuplicateResult
from .filesystem import identity, walk_files
from .large_files import matches


def _check_cancel(cancel):
    if cancel.is_set():
        raise ReadCancelled()


def _hash(entry, root, reader, budget, cancel, hash_factory):
    digest = hash_factory()
    with reader.open(entry, root) as stream:
        stream.verify()
        remaining = entry.logical_bytes
        while remaining:
            amount = min(CHUNK_BYTES, remaining)
            data = budget.read(stream, amount, cancel)
            if len(data) != amount:
                if not budget.remaining:
                    raise ReadLimitReached()
                raise ReadRejected('short_read')
            digest.update(data)
            remaining -= amount
        if budget.read(stream, 1, cancel):
            raise ReadRejected('growth')
        stream.verify()
    return digest.hexdigest()


class _ComparisonRejected(Exception):
    def __init__(self, representative, reason):
        self.representative, self.reason = representative, reason


def _equal(left, right, root, reader, budget, cancel):
    # Attribute access failure to its side; a lost representative invalidates
    # the pending class instead of silently promoting another file.
    side = True
    try:
        with reader.open(left, root) as a:
            a.verify()
            side = False
            with reader.open(right, root) as b:
                b.verify()
                remaining = left.logical_bytes
                equal = True
                while remaining:
                    amount = min(CHUNK_BYTES, remaining)
                    side = True
                    av = budget.read(a, amount, cancel)
                    if len(av) != amount:
                        if not budget.remaining:
                            raise ReadLimitReached()
                        raise ReadRejected('short_read')
                    side = False
                    bv = budget.read(b, amount, cancel)
                    if len(bv) != amount:
                        if not budget.remaining:
                            raise ReadLimitReached()
                        raise ReadRejected('short_read')
                    if av != bv:
                        equal = False
                        break
                    remaining -= amount
                if equal:
                    side = True
                    if budget.read(a, 1, cancel):
                        raise ReadRejected('growth')
                    side = False
                    if budget.read(b, 1, cancel):
                        raise ReadRejected('growth')
                side = True
                a.verify()
                side = False
                b.verify()
                return equal
    except (ReadCancelled, ReadLimitReached):
        raise
    except ReadRejected as error:
        raise _ComparisonRejected(side, error.reason) from None
    except OSError:
        raise _ComparisonRejected(side, 'unavailable') from None


def scan_duplicates(task_id, query, policy, cancel, emit, *, reader=None, budget=None,
                    hash_factory=hashlib.sha256, max_candidates=100_000,
                    max_pending=10_000, max_inspected=1_000_000):
    if max_candidates < 1:
        raise ValueError('Candidate limit must be positive.')
    started = datetime.now(timezone.utc)
    began = time.monotonic()
    policy = replace(policy, exclusions=(*policy.exclusions, *query.scan.exclusions))
    reader = reader if reader is not None else WindowsContentReader(policy)
    root = policy.validate_root(query.scan.root)
    reader.prepare(root, identity(root.lstat()))
    budget = budget if budget is not None else ReadBudget(query.read_budget_bytes)
    progress = DuplicateProgress(task_id)
    skips, traversal_skips = Counter(), Counter()
    sizes, seen, groups = defaultdict(list), set(), []
    last_report = began - 1
    candidates = hashed = 0
    limit = ''

    def report(value=None, *, phase=None):
        nonlocal progress, traversal_skips, last_report, limit
        if value is not None:
            traversal_skips = Counter(dict(value.skip_counts))
            limit = limit or value.limit_reason
            progress = replace(progress, inspected=value.inspected)
        counts = traversal_skips + skips
        progress = replace(progress, phase=phase or progress.phase, candidates=candidates,
                           hashed=hashed, bytes_read=budget.used, groups=len(groups),
                           skipped=sum(counts.values()), skip_counts=tuple(sorted(counts.items())),
                           elapsed_seconds=time.monotonic() - began, limit_reason=limit)
        now = time.monotonic()
        if now - last_report >= 0.1:
            last_report = now
            if not emit(DuplicateEvent(task_id, 'progress', progress)):
                cancel.set()

    report()
    walker = walk_files(task_id, query.scan, policy, cancel, report,
                        max_pending=max_pending, max_inspected=max_inspected)
    try:
        for entry in walker:
            if cancel.is_set():
                break
            if not matches(entry, query.scan):
                continue
            if entry.identity is None:
                skips['unknown-identity'] += 1
                continue
            if entry.identity in seen:
                skips['hard-link'] += 1
                continue
            seen.add(entry.identity)
            sizes[entry.logical_bytes].append(entry)
            candidates += 1
            if candidates >= max_candidates:
                limit = 'candidates'
                break
    finally:
        walker.close()

    try:
        for size in sorted(sizes):
            _check_cancel(cancel)
            entries = sorted(sizes[size], key=lambda e: (str(e.path).casefold(), str(e.path)))
            if len(entries) < 2:
                continue
            report(phase='HASHING')
            digests = defaultdict(list)
            for entry in entries:
                _check_cancel(cancel)
                try:
                    digest = _hash(entry, query.scan.root, reader, budget, cancel, hash_factory)
                    digests[digest].append(entry)
                    hashed += 1
                except (ReadCancelled, ReadLimitReached):
                    raise
                except ReadRejected as error:
                    skips[error.reason] += 1
                except OSError:
                    skips['unavailable'] += 1
                report()
            report(phase='VERIFYING')
            for digest, members in digests.items():
                pending = []
                if len(members) < 2:
                    continue
                classes = []
                for member in members:
                    _check_cancel(cancel)
                    accepted = False
                    for group in tuple(classes):
                        try:
                            if _equal(group[0], member, query.scan.root, reader, budget, cancel):
                                group.append(member)
                                accepted = True
                                break
                        except _ComparisonRejected as error:
                            skips[error.reason] += len(group) if error.representative else 1
                            if error.representative:
                                classes.remove(group)
                            # Don't reuse this candidate after a failed comparison.
                            accepted = True
                            break
                        report()
                    if not accepted:
                        classes.append([member])
                for group in classes:
                    if len(group) < 2:
                        continue
                    verified = []
                    for index, entry in enumerate(group):
                        _check_cancel(cancel)
                        try:
                            with reader.open(entry, query.scan.root) as stream:
                                stream.verify()
                            verified.append(entry)
                        except (ReadRejected, OSError) as error:
                            skips[error.reason if isinstance(error, ReadRejected) else 'unavailable'] += 1
                            if index == 0:
                                verified.clear()
                                break
                    if len(verified) >= 2:
                        pending.append(DuplicateGroup(f'{task_id}:{len(groups) + len(pending)}', tuple(verified), digest))
                _check_cancel(cancel)
                groups.extend(pending)
                for offset in range(0, len(pending), 50):
                    if not emit(DuplicateEvent(task_id, 'groups', tuple(pending[offset:offset + 50]))):
                        cancel.set()
                        break
                report()
    except ReadCancelled:
        cancel.set()
    except ReadLimitReached:
        limit = 'read-budget'
    report()
    outcome = ('CANCELLED' if cancel.is_set() else 'RESULT LIMIT REACHED' if limit
               else 'COMPLETED WITH SKIPS' if progress.skipped else 'SCAN COMPLETE')
    groups.sort(key=lambda g: (-g.redundant_bytes, str(g.members[0].path).casefold(), str(g.members[0].path)))
    return DuplicateResult(task_id, tuple(groups), outcome, started, datetime.now(timezone.utc), progress)
