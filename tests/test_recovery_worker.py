from threading import Event, get_ident

import pytest

from dekko_tools.core.recovery_worker import RecoveryWorker


def test_worker_keeps_ui_responsive_and_defers_close(qtbot):
    entered, release = Event(), Event()
    worker = RecoveryWorker(object())
    done = []
    worker.finished.connect(lambda task, result: done.append(result))
    def block(service, cancel, emit):
        entered.set()
        release.wait(5)
        assert cancel.is_set()
        return get_ident()
    worker.submit(block)
    qtbot.waitUntil(entered.is_set)
    assert not worker.thread.daemon
    with pytest.raises(RuntimeError):
        worker.submit(block)
    assert not worker.request_close()
    release.set()
    qtbot.waitUntil(lambda: bool(done))
    worker.shutdown()
    assert done[0] != get_ident()
    assert worker.request_close()


def test_worker_sanitizes_errors_and_still_shuts_down(qtbot):
    worker = RecoveryWorker(object())
    failures = []
    worker.failed.connect(lambda task, reason: failures.append(reason))
    def fail(*args):
        raise OSError('/private/path')
    worker.submit(fail)
    qtbot.waitUntil(lambda: bool(failures))
    worker.shutdown()
    assert '/private' not in failures[0]


def test_terminal_delivery_allows_immediate_next_operation(qtbot):
    worker = RecoveryWorker(object())
    seen = []
    def finished(task, result):
        seen.append(result)
        if len(seen) < 20:
            worker.submit(lambda *args: len(seen))
    worker.finished.connect(finished)
    try:
        worker.submit(lambda *args: 0)
        qtbot.waitUntil(lambda: len(seen) == 20)
    finally:
        worker.shutdown()
