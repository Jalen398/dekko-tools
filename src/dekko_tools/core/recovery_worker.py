"""Single non-daemon owner of recovery service, native handles and SQLite."""
from contextlib import nullcontext
from queue import Queue
from threading import Event, Lock, Thread
from uuid import uuid4

from PySide6.QtCore import QObject, Signal, QTimer


class RecoveryWorker(QObject):
    error_message = 'Recovery unavailable. Files may need review; no operation will be retried automatically.'
    progress = Signal(str, object)
    finished = Signal(str, object)
    failed = Signal(str, str)
    idle = Signal()

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self._source = service
        self._queue = Queue()
        self._lock = Lock()
        self._active = self._closing = False
        self._cancel = Event()
        self._latest = None
        self.thread = Thread(target=self._run, name='DekkoRecovery', daemon=False)
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._deliver_progress)
        self._timer.start()
        self.thread.start()

    def submit(self, operation):
        with self._lock:
            if self._closing or self._active:
                raise RuntimeError('Recovery worker unavailable')
            self._active = True
            self._cancel = Event()
            task = uuid4().hex
            self._queue.put((task, operation, self._cancel))
            return task

    def cancel(self):
        self._cancel.set()

    def request_close(self):
        with self._lock:
            if not self._closing:
                self._closing = True
                self._cancel.set()
                self._queue.put(None)
        return not self.thread.is_alive()

    def shutdown(self):
        self.request_close()
        self.thread.join()
        self._timer.stop()

    def _deliver_progress(self):
        with self._lock:
            latest, self._latest = self._latest, None
        if latest:
            self.progress.emit(*latest)

    def _run(self):
        from contextlib import ExitStack
        try:
            with ExitStack() as stack:
                service = None
                while (job := self._queue.get()) is not None:
                    task, operation, cancel = job
                    def emit(value):
                        with self._lock:
                            self._latest = (task, value)
                    failure = None
                    try:
                        if service is None:
                            context = self._source() if callable(self._source) else nullcontext(self._source)
                            service = stack.enter_context(context)
                        result = operation(service, cancel, emit)
                    except Exception:
                        failure = self.error_message
                    finally:
                        with self._lock:
                            self._active = False
                            self._latest = None
                    # Release admission before receivers can submit the next job.
                    # Never clear the flag again after publishing this result.
                    if failure is not None:
                        self.failed.emit(task, failure)
                    else:
                        self.finished.emit(task, result)
                    self.idle.emit()
        finally:
            self.idle.emit()
