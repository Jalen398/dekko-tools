import os
import subprocess
import sys
from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import QUrl

from dekko_tools.bridge.file_tools import FileToolsBridge
from dekko_tools.core.file_scan_coordinator import FileScanCoordinator
from dekko_tools.core.tasks import TaskManager
from dekko_tools.safety.paths import PathPolicy
from dekko_tools.services.file_models import ScanEvent


def test_second_tool_scan_rejected_without_clearing_results(qtbot, tmp_path):
    (tmp_path / 'a').write_bytes(b'a')
    coordinator = FileScanCoordinator()
    bridge = FileToolsBridge(coordinator=coordinator, policy_factory=lambda: PathPolicy())
    def start():
        bridge.startScan(QUrl.fromLocalFile(str(tmp_path)), '0', '', '', '', '', '')
    start()
    qtbot.waitUntil(lambda: not bridge.busy)
    bridge.selectRow(0)
    previous = (bridge.querySummary, bridge.selectedDetails, bridge.state)
    gate = Event()
    try:
        coordinator.start('duplicates', lambda *args: gate.wait(2), None, PathPolicy)
        start()
        assert bridge.model.rowCount() == 1
        assert (bridge.querySummary, bridge.selectedDetails, bridge.state) == previous
        assert bridge.scanBlocked and bridge.activeScanOwner == 'duplicates'
        assert not bridge.busy
        assert bridge.notice
    finally:
        gate.set()
        bridge.shutdown()
        coordinator.shutdown()


def test_only_owner_can_cancel(qtbot):
    gate = Event()
    coordinator = FileScanCoordinator()
    try:
        task = coordinator.start('duplicates', lambda *a: gate.wait(2), None, PathPolicy)
        assert not coordinator.cancel('large_files', task)
        assert not coordinator.cancel('duplicates', 'old')
        assert not coordinator.manager._cancel.is_set()
        assert coordinator.cancel('duplicates', task)
        assert coordinator.manager._cancel.is_set()
    finally:
        gate.set()
        coordinator.shutdown()


def test_blocked_cancel_keeps_owner_until_ack(qtbot):
    gate = Event()
    coordinator = FileScanCoordinator()
    try:
        task = coordinator.start('duplicates', lambda *a: gate.wait(2), None, PathPolicy)
        coordinator.cancel('duplicates', task)
        assert coordinator.busy and coordinator.owner == 'duplicates'
        with pytest.raises(RuntimeError):
            coordinator.start('large_files', lambda *a: None, None, PathPolicy)
        gate.set()
        qtbot.waitUntil(lambda: not coordinator.busy)
        assert coordinator.owner == ''
    finally:
        gate.set()
        coordinator.shutdown()


def test_full_queue_cancel_and_terminal_routing(qtbot):
    started = Event()
    def flood(task, query, policy, cancel, emit):
        started.set()
        while emit(ScanEvent(task, 'batch', ())):
            pass
        return 'cancelled snapshot'
    coordinator = FileScanCoordinator()
    results = []
    coordinator.finished.connect(lambda *args: results.append(args))
    task = coordinator.start('duplicates', flood, None, PathPolicy)
    coordinator.manager._timer.stop()
    assert started.wait(1)
    qtbot.waitUntil(lambda: coordinator.manager._events.full())
    coordinator.cancel('duplicates', task)
    qtbot.waitUntil(lambda: coordinator.manager._future.done())
    assert coordinator.owner == 'duplicates'
    coordinator.manager._drain()
    assert results == [('duplicates', task, 'cancelled snapshot')]
    assert not coordinator.busy
    coordinator.shutdown()


def test_stale_task_ignored_across_owners(qtbot):
    coordinator = FileScanCoordinator()
    old = coordinator.start('large_files', lambda *a: None, None, PathPolicy)
    qtbot.waitUntil(lambda: not coordinator.busy)
    gate = Event()
    events, finished = [], []
    coordinator.event.connect(lambda *args: events.append(args))
    coordinator.finished.connect(lambda *args: finished.append(args))
    try:
        task = coordinator.start('duplicates', lambda *a: gate.wait(2), None, PathPolicy)
        coordinator.manager.event.emit(old, ScanEvent(old, 'batch', ()))
        coordinator.manager.finished.emit(old, None)
        coordinator.manager.failed.emit(old, 'OldError')
        assert not events and not finished
        assert coordinator.owner == 'duplicates'
        assert coordinator.cancel('duplicates', task)
    finally:
        gate.set()
        coordinator.shutdown()


def test_telemetry_runs_during_duplicate_scan(qtbot):
    gate = Event()
    coordinator, telemetry = FileScanCoordinator(), TaskManager()
    try:
        coordinator.start('duplicates', lambda *a: gate.wait(2), None, PathPolicy)
        with qtbot.waitSignal(telemetry.finished, timeout=1000):
            telemetry.submit('pc_tools', 'dashboard', lambda cancel: {'cpu': 10})
        assert coordinator.busy
    finally:
        gate.set()
        coordinator.shutdown()
        telemetry.shutdown()


def test_close_during_blocked_duplicate_read():
    script = '''
from threading import Event
from PySide6.QtCore import QCoreApplication
from dekko_tools.core.file_scan_coordinator import FileScanCoordinator
app = QCoreApplication([])
started = Event()
def blocked(*args):
    started.set()
    Event().wait(60)
coordinator = FileScanCoordinator()
coordinator.start('duplicates', blocked, None, lambda: None)
assert started.wait(1)
coordinator.shutdown()
'''
    subprocess.run([sys.executable, '-c', script], timeout=3, check=True,
                   env=dict(os.environ, PYTHONPATH=str(Path(__file__).parents[1] / 'src')))


def test_protection_discovery_failure_routes_to_terminal_error(qtbot, tmp_path):
    from functools import partial
    from dekko_tools.services.content_reader import ReadProtectionUnavailable
    from dekko_tools.services.duplicate_models import DuplicateQuery
    from dekko_tools.services.duplicates import scan_duplicates
    from dekko_tools.services.file_models import ScanQuery

    class UnavailableReader:
        def prepare(self, root, root_identity):
            raise ReadProtectionUnavailable()
        def open(self, entry, root):
            pytest.fail('Content must not open after a fatal protection failure')

    coordinator = FileScanCoordinator()
    results, failures = [], []
    coordinator.finished.connect(lambda *args: results.append(args))
    coordinator.failed.connect(lambda *args: failures.append(args))
    task = coordinator.start('duplicates', partial(scan_duplicates, reader=UnavailableReader()),
                             DuplicateQuery(ScanQuery(tmp_path)), PathPolicy)
    qtbot.waitUntil(lambda: not coordinator.busy)
    assert not results
    assert failures == [('duplicates', task, 'ReadProtectionUnavailable')]
    coordinator.shutdown()


def test_external_reservation_excludes_scans_and_wrong_release(qtbot):
    coordinator = FileScanCoordinator()
    token = coordinator.reserve_external('apps')
    assert coordinator.busy and coordinator.owner == 'apps'
    assert not coordinator.cancel('apps', token)
    assert not coordinator.release_external('other', token)
    with pytest.raises(RuntimeError):
        coordinator.start('large_files', lambda *args: None, None, PathPolicy)
    assert coordinator.release_external('apps', token)
    assert not coordinator.busy
    task = coordinator.start('large_files', lambda *args: None, None, PathPolicy)
    with pytest.raises(RuntimeError):
        coordinator.reserve_external('apps')
    assert not coordinator.release_external('apps', task)
    qtbot.waitUntil(lambda: not coordinator.busy)
    coordinator.shutdown()


def test_recovery_blockers_are_independent(qtbot):
    from dekko_tools.core.file_scan_coordinator import FileScanCoordinator
    import pytest
    coordinator = FileScanCoordinator()
    coordinator.set_recovery_block('apps', True)
    coordinator.set_recovery_block('recovery', True)
    assert not coordinator.busy
    with pytest.raises(RuntimeError):
        coordinator.reserve_external('apps')
    coordinator.set_recovery_block('apps', False)
    with pytest.raises(RuntimeError):
        coordinator.reserve_external('apps')
    coordinator.set_recovery_block('recovery', False)
    token = coordinator.reserve_external('apps')
    assert coordinator.release_external('apps', token)
    coordinator.shutdown()
