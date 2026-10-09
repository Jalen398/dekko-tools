import os
import subprocess
import sys
from pathlib import Path
from threading import Event

import pytest

from dekko_tools.core.scan_tasks import ScanTaskManager
from dekko_tools.core.tasks import TaskManager
from dekko_tools.bridge.file_list import FileListModel
from dekko_tools.services.file_models import FileEntry, ScanEvent, ScanQuery
from dekko_tools.safety.paths import PathPolicy


def test_blocked_scan_does_not_block_telemetry(qtbot, tmp_path):
    gate = Event()
    def blocked(task, query, policy, cancel, emit):
        gate.wait(2)
    scan = ScanTaskManager(operation=blocked)
    telemetry = TaskManager()
    scan.start(ScanQuery(tmp_path), PathPolicy())
    with qtbot.waitSignal(telemetry.finished, timeout=1000):
        telemetry.submit('pc_tools', 'dashboard', lambda c: {'cpu': 10})
    gate.set()
    scan.shutdown()
    telemetry.shutdown()


def test_one_scan_admitted_and_cancel_waits_for_acknowledgement(qtbot, tmp_path):
    gate = Event()
    manager = ScanTaskManager(operation=lambda *a: gate.wait(2))
    manager.start(ScanQuery(tmp_path), PathPolicy())
    manager.cancel()
    assert manager.busy
    with pytest.raises(RuntimeError):
        manager.start(ScanQuery(tmp_path), PathPolicy())
    gate.set()
    qtbot.waitUntil(lambda: not manager.busy)
    manager.shutdown()


def test_full_queue_cancellation_exits(qtbot, tmp_path):
    started = Event()
    def flood(task, query, policy, cancel, emit):
        started.set()
        while emit(ScanEvent(task, 'batch', ())):
            pass
    manager = ScanTaskManager(operation=flood)
    manager._timer.stop()
    manager.start(ScanQuery(tmp_path), PathPolicy())
    assert started.wait(1)
    manager.cancel()
    qtbot.waitUntil(lambda: manager._future.done())
    assert manager._events.qsize() <= 8
    manager.shutdown()


def test_stale_event_ignored(qtbot, tmp_path):
    gate = Event()
    manager = ScanTaskManager(operation=lambda *a: gate.wait(2))
    received = []
    manager.event.connect(lambda *args: received.append(args))
    manager.start(ScanQuery(tmp_path), PathPolicy())
    manager._events.put(ScanEvent('old', 'batch', ()))
    manager._drain()
    assert not received
    gate.set()
    manager.shutdown()


def test_model_roles_and_numeric_bytes(qtbot, tmp_path):
    model = FileListModel()
    entry = FileEntry(tmp_path / 'x.zip', 'x.zip', 200, 1700000000000000000, (1, 2))
    model.append((entry,))
    roles = {name.decode(): role for role, name in model.roleNames().items()}
    assert model.data(model.index(0), roles['logicalBytes']) == 200
    assert model.data(model.index(0), roles['relativePath']) == 'x.zip'
    assert model.entry_at(-1) is None
    model.replace(())
    assert model.rowCount() == 0


def test_close_during_blocked_read():
    script = '''
from threading import Event
from pathlib import Path
from PySide6.QtCore import QCoreApplication
from dekko_tools.core.scan_tasks import ScanTaskManager
from dekko_tools.services.file_models import ScanQuery
from dekko_tools.safety.paths import PathPolicy
app=QCoreApplication([])
started=Event()
def blocked(*args):
    started.set()
    Event().wait(60)
m=ScanTaskManager(operation=blocked)
m.start(ScanQuery(Path.cwd()),PathPolicy())
assert started.wait(1)
m.shutdown()
'''
    subprocess.run([sys.executable, '-c', script], timeout=3, check=True,
                   env=dict(os.environ, PYTHONPATH=str(Path(__file__).parents[1] / 'src')))
