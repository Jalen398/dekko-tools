"""Application-wide ownership of the single bounded file-scan worker."""
from uuid import uuid4

from PySide6.QtCore import QObject, Signal

from .scan_tasks import ScanTaskManager


class FileScanCoordinator(QObject):
    changed = Signal()
    event = Signal(str, str, object)
    finished = Signal(str, str, object)
    failed = Signal(str, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.manager = ScanTaskManager(self)
        self.manager.event.connect(self._event)
        self.manager.finished.connect(self._finished)
        self.manager.failed.connect(self._failed)
        self._external_token = None
        self._recovery_blocks = set()
        self._owner = ''
        self._task_id = None

    @property
    def busy(self):
        return self._task_id is not None or self._external_token is not None

    @property
    def owner(self):
        return self._owner

    @property
    def mutations_blocked(self):
        return bool(self._recovery_blocks)

    def set_recovery_block(self, owner, blocked):
        if blocked:
            self._recovery_blocks.add(owner)
        else:
            self._recovery_blocks.discard(owner)
        self.changed.emit()

    def reserve_external(self, owner, *, read_only=False):
        if self.busy or (self.mutations_blocked and not read_only):
            raise RuntimeError('Another file scan or uninstall is active.')
        if not owner:
            raise ValueError('An operation requires an owner.')
        self._owner, self._external_token = owner, uuid4().hex
        self.changed.emit()
        return self._external_token

    def release_external(self, owner, token):
        if not self._external_token or owner != self._owner or token != self._external_token:
            return False
        self._owner, self._external_token = '', None
        self.changed.emit()
        return True

    def start(self, owner, operation, query, policy_factory):
        if self.busy:
            raise RuntimeError('Another file scan is active.')
        if not owner or not callable(operation):
            raise ValueError('A scan requires an owner and operation.')
        task = self.manager.start(query, policy_factory, operation=operation)
        self._owner, self._task_id = owner, task
        self.changed.emit()
        return task

    def cancel(self, owner, task_id):
        if self._external_token or not self.busy or owner != self._owner or task_id != self._task_id:
            return False
        self.manager.cancel()
        return True

    def _event(self, task_id, event):
        if task_id == self._task_id:
            self.event.emit(self._owner, task_id, event)

    def _finished(self, task_id, result):
        if task_id != self._task_id:
            return
        owner = self._owner
        self._owner, self._task_id = '', None
        self.finished.emit(owner, task_id, result)
        self.changed.emit()

    def _failed(self, task_id, reason):
        if task_id != self._task_id:
            return
        owner = self._owner
        self._owner, self._task_id = '', None
        self.failed.emit(owner, task_id, reason)
        self.changed.emit()

    def shutdown(self):
        self.manager.shutdown()
