"""Qt confirmation and reservation owner for persistent managed recovery."""
from PySide6.QtCore import QObject, Property, Signal, Slot

from .app_list import RowModel, size_text

ROLES = ('entryId', 'name', 'path', 'sizeText', 'movedAt', 'status', 'checked', 'acknowledged')


class RecoveryBridge(QObject):
    changed = Signal()

    def __init__(self, storage, coordinator, worker, parent=None):
        super().__init__(parent)
        self.storage, self.coordinator, self.worker = storage, coordinator, worker
        self._model = RowModel(ROLES, self)
        self._result_model = RowModel(('path', 'status', 'reason', 'sizeText'), self)
        self._confirmation_model = RowModel(ROLES, self)
        self._entries, self._checked = (), set()
        self._search = ''
        self._state, self._notice = 'READY', 'Refresh Recovery to enable file actions.'
        self._ready = self._closed = False
        self._intent = self._job = self._reservation = None
        self._revision = 0
        self._progress = ''
        self._purge_acknowledged = False
        worker.finished.connect(self._finished)
        worker.failed.connect(self._failed)
        worker.progress.connect(self._progressed)
        coordinator.changed.connect(self.changed)
        if hasattr(storage, 'changed'):
            storage.changed.connect(self.changed)

    @Property(QObject, constant=True)
    def model(self):
        return self._model

    @Property(QObject, constant=True)
    def resultModel(self):
        return self._result_model

    @Property(QObject, constant=True)
    def confirmationModel(self):
        return self._confirmation_model

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def notice(self):
        return self._notice

    @Property(str, notify=changed)
    def progressText(self):
        return self._progress

    @Property(int, notify=changed)
    def selectedCount(self):
        return len(self._checked)

    @Property(str, notify=changed)
    def selectedBytesText(self):
        return size_text(sum(e.stamp.size for e in self._entries if e.entry_id in self._checked))

    @Property(bool, notify=changed)
    def canMove(self):
        if not self._ready or self._closed or self._job or self._intent or self.coordinator.busy or self.coordinator.mutations_blocked:
            return False
        try:
            return bool(self.storage.exportRecoveryReview()[1].file_ids)
        except ValueError:
            return False

    @Property(bool, notify=changed)
    def canRestore(self):
        return (self._ready and not self._closed and not self._job and not self._intent and bool(self._checked)
                and not self.coordinator.busy and not self.coordinator.mutations_blocked)

    @Property(str, notify=changed)
    def confirmationBytesText(self):
        return size_text(sum(e.stamp.size for e in self._intent.entries)) if self._intent else size_text(0)

    @Property(int, notify=changed)
    def confirmationCount(self):
        return len(self._intent.entries) if self._intent else 0

    @Property(str, notify=changed)
    def action(self):
        return self._intent.action if self._intent else ''

    @Property(bool, notify=changed)
    def canPurge(self):
        return self.canRestore and all(e.acknowledged for e in self._entries if e.entry_id in self._checked)

    @Property(bool, notify=changed)
    def purgeAcknowledged(self):
        return self._purge_acknowledged

    @Slot(bool)
    def setPurgeAcknowledged(self, acknowledged):
        self._purge_acknowledged = bool(acknowledged) and self.action == 'purge'
        self.changed.emit()

    @Slot()
    def preparePurge(self):
        if self.canPurge:
            self._purge_acknowledged = False
            ids, revision = tuple(sorted(self._checked)), self._revision
            self._submit('prepare', lambda service, cancel, emit: service.prepare_entries('purge', ids, revision))

    def _results(self, outcomes):
        self._result_model.replace(tuple(dict(path=str(o.original) if o.original else o.entry_id,
                                             status=o.status, reason=o.reason,
                                             sizeText=size_text(o.logical_bytes)) for o in outcomes))

    def _row(self, entry):
        return dict(entryId=entry.entry_id, name=entry.original.name, path=str(entry.original),
                    sizeText=size_text(entry.stamp.size), movedAt=entry.moved_at,
                    status=entry.state, checked=entry.entry_id in self._checked, acknowledged=entry.acknowledged)

    def _rows(self):
        entries = sorted(self._entries, key=lambda e: (-e.stamp.size, str(e.original).casefold(), e.entry_id))
        self._model.replace(tuple(self._row(e) for e in entries if self._search in str(e.original).casefold()))
        self.changed.emit()

    def _apply_entries(self, entries):
        self._entries = entries
        self._revision += 1
        self._checked.intersection_update(e.entry_id for e in entries if e.state == 'stored')
        self.coordinator.set_recovery_block('recovery', any(e.state not in {'stored', 'restored', 'deleted'} for e in entries))
        self._rows()

    def _release(self):
        if self._reservation:
            self.coordinator.release_external('recovery', self._reservation)
        self._reservation = None

    def _submit(self, kind, operation, *, read_only=False):
        if self._job or self._closed:
            return False
        try:
            if self._reservation is None:
                self._reservation = self.coordinator.reserve_external('recovery', read_only=read_only)
            self._job = (self.worker.submit(operation), kind)
        except RuntimeError:
            self._release()
            self._notice = 'Finish the active operation or review unresolved recovery records first.'
            self.changed.emit()
            return False
        self._state = 'WORKING'
        self.changed.emit()
        return True

    @Slot()
    def refresh(self):
        if self._intent:
            return
        self._submit('refresh', lambda service, cancel, emit: service.reconcile(), read_only=True)

    @Slot()
    def prepareMove(self):
        if not self.canMove:
            return
        try:
            export = self.storage.exportRecoveryReview()
        except ValueError:
            return
        self._submit('prepare', lambda service, cancel, emit: service.prepare_move(*export))

    @Slot()
    def prepareRestore(self):
        if self.canRestore:
            ids, revision = tuple(sorted(self._checked)), self._revision
            self._submit('prepare', lambda service, cancel, emit: service.prepare_entries('restore', ids, revision))

    @Slot()
    def confirm(self):
        intent = self._intent
        if self._closed or self._job or intent is None:
            return
        if intent.action == 'purge' and not self._purge_acknowledged:
            self._notice = 'Acknowledge permanent deletion before confirming.'
            self.changed.emit()
            return
        try:
            if intent.action == 'move':
                snapshot, _, revision = self.storage.exportRecoveryReview()
                if snapshot.generation != intent.generation or revision != intent.revision:
                    raise ValueError('Changed selection')
            elif intent.revision != self._revision:
                raise ValueError('Changed recovery selection')
        except ValueError:
            self.cancel()
            self._notice = 'Selection changed. Prepare a new confirmation.'
            self.changed.emit()
            return
        self._intent = None
        self._purge_acknowledged = False
        self._confirmation_model.replace(())
        def execute(service, cancel, emit):
            outcomes = service.execute(intent, cancel, emit)
            return outcomes, service.journal.entries()
        self._submit('execute', execute)

    @Slot()
    def cancel(self):
        self._purge_acknowledged = False
        if self._job:
            self.worker.cancel()
            self._state = 'CANCELLING'
            self.changed.emit()
        elif self._intent:
            self._intent = None
            self._confirmation_model.replace(())
            self._submit('cancel', lambda service, cancel, emit: service.invalidate(), read_only=True)

    @Slot(str, bool)
    def setChecked(self, key, checked):
        if self._job or self._intent or self._closed:
            return
        if key not in {e.entry_id for e in self._entries if e.state == 'stored'}:
            return
        self._checked.add(key) if checked else self._checked.discard(key)
        self._revision += 1
        self._purge_acknowledged = False
        self._rows()

    @Slot(str)
    def setSearch(self, text):
        self._search = text.casefold()
        self._rows()

    @Slot()
    def acknowledge(self):
        if self._intent:
            return
        entries = self._entries
        def acknowledge(service, cancel, emit):
            service.invalidate()
            for entry in entries:
                service.journal.acknowledge(entry.entry_id, entry.revision)
            return service.journal.entries()
        self._submit('acknowledge', acknowledge, read_only=True)

    def _finished(self, task, result):
        if not self._job or self._job[0] != task:
            return
        kind = self._job[1]
        cancelled = self._state == 'CANCELLING' or self._closed
        self._job = None
        if kind == 'prepare' and not cancelled:
            self._intent = result
            self._results(result.skipped)
            self._purge_acknowledged = False
            self._confirmation_model.replace(tuple(self._row(e) for e in result.entries))
            self._state = 'CONFIRM'
            self._notice = f'{len(result.entries)} files ready; {len(result.skipped)} unavailable files skipped. Files in Recovery still use storage.'
            if result.entries:
                self.changed.emit()
                return
            self._intent = None
        elif kind in {'refresh', 'acknowledge'}:
            self._ready = True
            self._apply_entries(result)
            self._notice = 'Recovery refreshed. Select files to restore; acknowledge results before permanent deletion.'
        elif kind == 'execute':
            outcomes, entries = result
            self._results(outcomes)
            self._apply_entries(entries)
            self.storage.invalidateAfterRecovery()
            counts = {status: sum(o.status == status for o in outcomes) for status in sorted({o.status for o in outcomes})}
            deleted = sum(o.logical_bytes for o in outcomes if o.status == 'deleted')
            self._notice = ', '.join(f'{n} {status}' for status, n in counts.items())
            self._notice += f'. Logical bytes deleted: {size_text(deleted)}. Review Recovery before continuing.'
            self._progress = f'{len(outcomes)} files accounted for'
        self._state = 'READY'
        self._release()
        self.changed.emit()

    def _failed(self, task, reason):
        if not self._job or self._job[0] != task:
            return
        self._job = None
        self._intent = None
        self._ready = False
        self._state, self._notice = 'UNAVAILABLE', reason
        self.coordinator.set_recovery_block('recovery', True)
        self._release()
        self.changed.emit()

    def _progressed(self, task, progress):
        if self._job and self._job[0] == task:
            self._progress = f'{progress.processed} / {progress.total} files · {size_text(progress.logical_bytes)} processed'
            self.changed.emit()

    def request_close(self):
        self._closed = True
        self._intent = None
        self._confirmation_model.replace(())
        self._purge_acknowledged = False
        if not self._job:
            self._release()
        return self.worker.request_close()

    def shutdown(self):
        self.request_close()
        self.worker.shutdown()
        self._release()
