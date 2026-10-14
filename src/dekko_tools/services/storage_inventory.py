"""Bounded, metadata-only directory snapshots. No recursive deletion authority."""
import os
import stat
import time
from collections import Counter
from dataclasses import replace
from uuid import uuid4

from ..safety.storage_policy import coalesce_roots
from .file_models import ScanEvent
from .storage_models import StorageNode, StorageProgress, StorageSnapshot


def scan_storage(task_id, query, policy, cancel, emit, *, max_nodes=100_000,
                 max_inspected=1_000_000, max_pending=None):
    # Pending directories already occupy retained nodes. Use the same budget
    # by default so a wide tree does not stop before those nodes are visited.
    if max_pending is None:
        max_pending = max_nodes
    if min(max_nodes, max_inspected, max_pending) < 1:
        raise ValueError('Positive scan bounds required')
    started = time.monotonic()
    nodes, children, roots, pending = {}, {}, [], []
    skipped = Counter()
    inspected, limit, last_emit = 0, '', started
    generation = uuid4().hex

    def progress():
        return StorageProgress(task_id, inspected, len(nodes), sum(skipped.values()),
                               time.monotonic() - started, tuple(sorted(skipped.items())), limit)

    def add(path, parent, info, reason):
        kind = 'directory' if info is None or stat.S_ISDIR(info.st_mode) else 'file'
        eligible, protection = policy.eligibility(path, kind) if info else (False, reason)
        identifier = f'{generation}:{len(nodes)}'
        node = StorageNode(identifier, parent, path, kind,
                           (info.st_dev, info.st_ino) if info else None,
                           (0 if kind == 'directory' else info.st_size) if info else None,
                           info.st_mtime_ns if info else None, eligible, protection,
                           not reason, int(kind == 'file'))
        nodes[identifier] = node
        children[identifier] = []
        if parent:
            children[parent].append(identifier)
        return identifier

    def incomplete(identifier):
        while identifier:
            nodes[identifier] = replace(nodes[identifier], complete=False)
            identifier = nodes[identifier].parent_id

    def identity_ok(identifier, root):
        while identifier:
            node = nodes[identifier]
            info, reason = policy.inspect(node.path, root)
            if reason or info is None or (info.st_dev, info.st_ino) != node.identity:
                return False
            identifier = node.parent_id
        return True

    for path in coalesce_roots(query.roots, policy):
        if len(nodes) >= max_nodes:
            limit = 'node limit'
            break
        try:
            policy.validate_root(path)
            info, reason = policy.inspect(path, path)
            if info is not None and not stat.S_ISDIR(info.st_mode):
                info, reason = None, 'not a directory'
        except (OSError, ValueError):
            info, reason = None, 'unavailable root'
        root_id = add(path, None, info, reason)
        roots.append(root_id)
        if reason:
            skipped[reason] += 1
        elif len(pending) < max_pending:
            pending.append((root_id, path))
        else:
            limit = 'pending directory limit'
            incomplete(root_id)

    while pending and not limit:
        if cancel.is_set():
            break
        identifier, root = pending.pop()
        node = nodes[identifier]
        if not identity_ok(identifier, root):
            skipped['changed directory'] += 1
            incomplete(identifier)
            continue
        try:
            with os.scandir(node.path) as stream:
                for entry in stream:
                    if cancel.is_set():
                        incomplete(identifier)
                        break
                    if inspected >= max_inspected or len(nodes) >= max_nodes:
                        limit = 'entry limit' if inspected >= max_inspected else 'node limit'
                        incomplete(identifier)
                        break
                    inspected += 1
                    path = node.path / entry.name
                    info, reason = policy.inspect(path, root)
                    if reason or info is None or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                        skipped[reason or 'unsupported entry'] += 1
                        incomplete(identifier)
                        continue
                    # Parent identities are checked immediately before retaining metadata.
                    if not identity_ok(identifier, root):
                        skipped['changed directory'] += 1
                        incomplete(identifier)
                        break
                    child = add(path, identifier, info, None)
                    if nodes[child].kind == 'directory':
                        if len(pending) >= max_pending:
                            limit = 'pending directory limit'
                            incomplete(child)
                            break
                        pending.append((child, root))
                    now = time.monotonic()
                    if now - last_emit >= .1:
                        emit(ScanEvent(task_id, 'progress', progress()))
                        last_emit = now
        except OSError:
            skipped['unavailable directory'] += 1
            incomplete(identifier)
        if not identity_ok(identifier, root):
            skipped['changed directory'] += 1
            incomplete(identifier)
    if pending or cancel.is_set() or limit:
        for identifier in roots:
            incomplete(identifier)
        for identifier, _ in pending:
            incomplete(identifier)
    def order(identifier):
        node = nodes[identifier]
        return (node.logical_bytes is None, -(node.logical_bytes or 0),
                node.path.name.casefold(), node.path.name, identifier)

    for identifier in reversed(nodes):
        node = nodes[identifier]
        if node.kind == 'directory' and node.identity is not None:
            values = [nodes[i] for i in children[identifier]]
            nodes[identifier] = replace(node, logical_bytes=sum(v.logical_bytes or 0 for v in values),
                                        file_count=sum(v.file_count for v in values),
                                        complete=node.complete and all(v.complete for v in values))
        children[identifier].sort(key=order)
    roots.sort(key=order)
    outcome = 'CANCELLED' if cancel.is_set() else 'PARTIAL' if limit or skipped else 'COMPLETE'
    return StorageSnapshot(generation, tuple(roots), tuple(nodes.values()),
                           tuple((i, tuple(c)) for i, c in children.items()), progress(), outcome)
