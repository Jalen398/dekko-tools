"""One-use exact recovery intents; native access stays on the owning worker."""
from dataclasses import replace
import sqlite3
from threading import Lock
from uuid import uuid4

from .recovery_models import RecoveryCandidate, RecoveryIntent, RecoveryOutcome, RecoveryProgress


class RecoveryService:
    def __init__(self, adapter, journal):
        self.adapter, self.journal = adapter, journal
        self._intent = None
        self._candidates = {}
        self._lock = Lock()

    def invalidate(self):
        with self._lock:
            self._intent = None
            self._candidates = {}

    def _available(self):
        if any(e.state not in {'stored', 'restored', 'deleted'} for e in self.journal.entries()):
            raise ValueError('Unresolved recovery records')

    def prepare_move(self, snapshot, review, revision):
        self.invalidate()
        self._available()
        nodes = {n.id: n for n in snapshot.nodes}
        if (snapshot.generation != review.generation or len(nodes) != len(snapshot.nodes)
                or len(set(review.file_ids)) != len(review.file_ids)):
            raise ValueError('Stale or invalid review')
        entries, skipped, candidates = [], [], {}
        for key in review.file_ids:
            node = nodes.get(key)
            if node is None or node.kind != 'file' or not node.eligible:
                raise ValueError('Review contains an ineligible item')
            ancestors, seen, parent = [], {key}, node.parent_id
            while parent is not None:
                if parent in seen or parent not in nodes or nodes[parent].kind != 'directory':
                    raise ValueError('Invalid reviewed ancestry')
                seen.add(parent)
                ancestors.append(nodes[parent])
                parent = nodes[parent].parent_id
            candidate = RecoveryCandidate(node, tuple(ancestors))
            try:
                with self.adapter.hold_original(candidate) as guard:
                    entry = guard.entry
                    entries.append(entry)
                    candidates[entry.entry_id] = candidate
            except (OSError, ValueError):
                skipped.append(RecoveryOutcome(key, 'skipped', 'Changed, protected, locked or unsupported file', 0, node.path))
        intent = RecoveryIntent(uuid4().hex, 'move', revision, snapshot.generation, tuple(entries), tuple(skipped))
        with self._lock:
            self._intent, self._candidates = intent, candidates
        return intent

    def prepare_entries(self, action, entry_ids, revision):
        self.invalidate()
        self._available()
        if action not in {'restore', 'purge'} or not entry_ids or len(set(entry_ids)) != len(entry_ids):
            raise ValueError('Invalid recovery selection')
        entries = {e.entry_id: e for e in self.journal.entries()}
        selected = []
        for key in entry_ids:
            entry = entries.get(key)
            if entry is None or entry.state != 'stored' or (action == 'purge' and not entry.acknowledged):
                raise ValueError('Entry is unavailable')
            with self.adapter.hold_stored(entry):
                selected.append(entry)
        intent = RecoveryIntent(uuid4().hex, action, revision, None, tuple(selected), ())
        with self._lock:
            self._intent = intent
        return intent

    def execute(self, intent, cancel, emit):
        with self._lock:
            if self._intent is None or intent != self._intent:
                raise ValueError('Confirmation expired or already used')
            candidates = self._candidates
            self._intent, self._candidates = None, {}
        self._available()
        outcomes = list(intent.skipped)
        stop, completed_bytes = False, 0
        for entry in intent.entries:
            if stop or cancel.is_set():
                outcomes.append(RecoveryOutcome(entry.entry_id, 'not-started', 'Cancelled or stopped', 0, entry.original))
                continue
            pending = None
            try:
                context = (self.adapter.hold_original(candidates[entry.entry_id]) if intent.action == 'move'
                           else self.adapter.hold_stored(entry))
                with context as guard:
                    if intent.action == 'move':
                        current = guard.entry
                        if (current.original, current.ancestors, current.stamp, current.root) != (
                                entry.original, entry.ancestors, entry.stamp, entry.root):
                            raise ValueError('File changed since confirmation')
                    pending = self.journal.begin(entry, intent.action)
                    guard.entry = pending
                    outcome = getattr(guard, {'move': 'move_to_recovery', 'restore': 'restore', 'purge': 'purge'}[intent.action])()
                    final_stamp = guard.entry.stamp
                if intent.action == 'purge':
                    if self.adapter.observe(entry)[1] is not False:
                        raise ValueError('Deletion completion is uncertain')
                    outcome = RecoveryOutcome(entry.entry_id, 'deleted', '', entry.stamp.size)
                self.journal.finish(entry.entry_id, pending.revision,
                                    {'move': 'stored', 'restore': 'restored', 'purge': 'deleted'}[intent.action], final_stamp)
                outcomes.append(replace(outcome, original=entry.original))
                completed_bytes += outcome.logical_bytes
            except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
                # Once durable intent exists, never infer a failed call made no change.
                uncertain = pending is not None
                if uncertain:
                    try:
                        self.journal.finish(entry.entry_id, pending.revision, 'uncertain')
                    except Exception:
                        pass  # The durable preparing-* record remains the recovery authority.
                outcomes.append(RecoveryOutcome(entry.entry_id, 'uncertain' if uncertain else 'failed',
                                                 'Needs recovery review' if uncertain else 'File unavailable or changed', 0, entry.original))
                stop = uncertain or isinstance(error, (OSError, sqlite3.Error))
            emit(RecoveryProgress(len(outcomes), len(intent.entries) + len(intent.skipped), completed_bytes))
        return tuple(outcomes)

    def reconcile(self):
        """Observe only; never replay an interrupted native operation."""
        self.invalidate()
        for entry in self.journal.entries():
            if entry.state in {'restored', 'deleted'}:
                continue
            try:
                original, payload = self.adapter.observe(entry)
            except (OSError, ValueError):
                original = payload = None
            state = 'uncertain'
            if original is False and payload is True:
                state = 'stored'
            elif original is True and payload is False and entry.pending_action in {'move', 'restore'}:
                state = 'restored'
            if state != entry.state:
                self.journal.finish(entry.entry_id, entry.revision, state)
        return self.journal.entries()
