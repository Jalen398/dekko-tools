from dekko_tools.core.tasks import TaskManager


def test_failure_reaches_ui(qtbot):
    manager = TaskManager()
    with qtbot.waitSignal(manager.failed, timeout=2000) as result:
        manager.submit('pc_tools', 'test', lambda cancel: 1 / 0)
    assert result.args[1:3] == ['pc_tools', 'test']
    assert result.args[3] == 'ZeroDivisionError'
    manager.shutdown()


def test_cancel_suppresses_result(qtbot):
    manager = TaskManager()
    results = []
    manager.finished.connect(lambda *args: results.append(args))
    def run(cancel):
        cancel.wait(1)
        return 42
    task = manager.submit('pc_tools', 'test', run)
    manager.cancel(task)
    qtbot.waitUntil(lambda: manager.active_count == 0, timeout=2000)
    assert not results
    manager.shutdown()


def test_origin_retained(qtbot):
    manager = TaskManager()
    with qtbot.waitSignal(manager.finished, timeout=2000) as result:
        manager.submit('pc_tools', 'dashboard', lambda cancel: {'cpu': 10})
    assert result.args[1:3] == ['pc_tools', 'dashboard']
    assert result.args[3] == {'cpu': 10}
    manager.shutdown()


def test_shutdown_exits_with_blocked_read():
    import os
    import subprocess
    import sys
    from pathlib import Path
    environment = dict(os.environ, PYTHONPATH=str(Path(__file__).parents[1] / 'src'))
    script = '''
from threading import Event
from PySide6.QtCore import QCoreApplication
from dekko_tools.core.tasks import TaskManager
app = QCoreApplication([])
started = Event()
def blocked(cancel):
    started.set()
    Event().wait(60)
m = TaskManager()
m.submit('pc_tools', 'dashboard', blocked)
assert started.wait(1)
m.shutdown()
'''
    subprocess.run([sys.executable, '-c', script], env=environment, timeout=3, check=True)
