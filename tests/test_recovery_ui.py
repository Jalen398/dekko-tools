from PySide6.QtCore import QUrl, QObject
from PySide6.QtQml import QQmlApplicationEngine

from dekko_tools.app import Controller, qml_path


def test_recovery_page_loads_and_starts_without_selection(qtbot, tmp_path):
    controller = Controller(tmp_path / 'settings.json', start=False)
    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda warnings: errors.extend(w.toString() for w in warnings))
    engine.rootContext().setContextProperty('backend', controller)
    try:
        engine.load(QUrl.fromLocalFile(str(qml_path())))
        assert engine.rootObjects()
        controller.selectModule('cleaner')
        controller.storageTools.setView('recovery')
        qtbot.wait(100)
        assert controller.recoveryTools.selectedCount == 0
        assert engine.rootObjects()[0].findChild(QObject, 'recoveryResults') is not None
        assert not errors
    finally:
        controller.shutdown()
        for root in engine.rootObjects():
            root.close()
        engine.deleteLater()


def test_close_waits_for_active_recovery_without_blocking_ui(qtbot, tmp_path):
    from threading import Event
    from contextlib import nullcontext
    from PySide6.QtCore import QTimer
    controller = Controller(tmp_path / 'settings.json', start=False)
    worker = controller._recovery_worker
    worker._source = lambda: nullcontext(object())
    entered, release = Event(), Event()
    beats, closed = [], []
    timer = QTimer()
    timer.setInterval(1)
    timer.timeout.connect(lambda: beats.append(True))
    controller.closeReady.connect(lambda: closed.append(True))
    def blocked(service, cancel, emit):
        entered.set()
        release.wait(5)
        assert cancel.is_set()
    try:
        worker.submit(blocked)
        qtbot.waitUntil(entered.is_set)
        timer.start()
        assert not controller.requestClose()
        qtbot.wait(50)
        assert beats and not closed
        release.set()
        qtbot.waitUntil(lambda: bool(closed))
        assert not worker.thread.is_alive()
    finally:
        release.set()
        timer.stop()
        controller.shutdown()
