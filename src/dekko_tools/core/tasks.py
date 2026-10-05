"""Bounded read-only tasks; results are drained only on the Qt event thread.

A persistent daemon worker lets the process exit even if an OS read hangs.
Do not use this pool for file mutations: those need a completion-safe lifecycle.
Reads are serialized to preserve sampler thread affinity.
"""
from concurrent.futures import Future
from queue import Queue
from threading import Event, Thread
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, Signal


class TaskManager(QObject):
    finished = Signal(str, str, str, object)
    failed = Signal(str, str, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = Queue()
        self._worker = Thread(target=self._run, args=(self._queue,), name='dekko-read', daemon=True)
        self._worker.start()
        self._tasks = {}
        self._closed = False
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._drain)
        self._timer.start()

    @property
    def active_count(self):
        return len(self._tasks)

    def submit(self, suite_id, module_id, operation):
        if self._closed or len(self._tasks) >= 2:
            raise RuntimeError('Worker capacity unavailable')
        task_id = uuid4().hex
        cancel = Event()
        future = Future()
        self._queue.put((future, operation, cancel))
        self._tasks[task_id] = (suite_id, module_id, cancel, future)
        return task_id

    @staticmethod
    def _run(queue):
        while (work := queue.get()) is not None:
            future, operation, cancel = work
            if not future.set_running_or_notify_cancel():
                continue
            try:
                future.set_result(operation(cancel))
            except BaseException as exc:
                future.set_exception(exc)

    def cancel(self, task_id):
        if task_id in self._tasks:
            self._tasks[task_id][2].set()
            self._tasks[task_id][3].cancel()

    def _drain(self):
        for task_id, (suite, module, cancel, future) in list(self._tasks.items()):
            if not future.done():
                continue
            del self._tasks[task_id]
            if cancel.is_set():
                continue
            try:
                result = future.result()
            except Exception as exc:
                # Only the exception type reaches the UI/logs; exception text may contain user paths.
                self.failed.emit(task_id, suite, module, type(exc).__name__)
            else:
                self.finished.emit(task_id, suite, module, result)

    def shutdown(self):
        if self._closed:
            return
        self._closed = True
        self._timer.stop()
        for task_id in list(self._tasks):
            self.cancel(task_id)
        self._queue.put(None)
