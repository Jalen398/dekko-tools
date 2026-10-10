"""One read-only scan, separate from telemetry, with bounded event delivery."""
from concurrent.futures import Future
from queue import Empty, Full, Queue
from threading import Event, Thread
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, Signal

from ..services.large_files import scan_large_files


class ScanTaskManager(QObject):
    event = Signal(str, object)
    finished = Signal(str, object)
    failed = Signal(str, str)

    def __init__(self, parent=None, operation=scan_large_files):
        super().__init__(parent)
        self._operation = operation
        self._events = Queue(maxsize=8)
        self._future = None
        self._task_id = None
        self._cancel = Event()
        self._closed = False
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._drain)

    @property
    def busy(self):
        return self._task_id is not None

    def start(self, query, policy, *, operation=None):
        if self._closed or self.busy:
            raise RuntimeError('A scan is already active or the app is closing.')
        self._task_id = uuid4().hex
        self._cancel = Event()
        self._events = Queue(maxsize=8)
        self._future = Future()
        # Worker receives no QObject, and cannot invoke UI slots.
        Thread(target=self._run, args=(operation if operation is not None else self._operation, self._task_id, query, policy,
                                      self._cancel, self._events, self._future),
               daemon=True, name='dekko-scan').start()
        self._timer.start()
        return self._task_id

    @staticmethod
    def _run(operation, task_id, query, policy, cancel, events, future):
        def emit(event):
            while not cancel.is_set():
                try:
                    events.put(event, timeout=0.05)
                    return True
                except Full:
                    pass
            return False
        try:
            future.set_result(operation(task_id, query, policy() if callable(policy) else policy, cancel, emit))
        except BaseException as exc:
            future.set_exception(exc)

    def _drain(self):
        if self._closed or not self.busy:
            return
        if self._future.done():
            # Terminal snapshot supersedes all progressive batches, including queued ones.
            task_id, future = self._task_id, self._future
            self._task_id = None
            self._timer.stop()
            self._events = Queue(maxsize=8)
            try:
                result = future.result()
            except BaseException as exc:
                self.failed.emit(task_id, type(exc).__name__)
            else:
                self.finished.emit(task_id, result)
            return
        try:
            event = self._events.get_nowait()
        except Empty:
            return
        if event.task_id == self._task_id and not self._cancel.is_set():
            self.event.emit(self._task_id, event)

    def cancel(self):
        self._cancel.set()

    def shutdown(self):
        self._closed = True
        self._timer.stop()
        self._cancel.set()
