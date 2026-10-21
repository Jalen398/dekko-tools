from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from dekko_tools.app import Controller, qml_path


def test_messenger_workspace_retains_state_without_browser(qtbot, tmp_path):
    controller = Controller(tmp_path / "settings.json", start=False)
    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda warnings: errors.extend(str(w) for w in warnings))
    engine.rootContext().setContextProperty("backend", controller)
    try:
        assert controller.messengerTools
        controller.messengerTools.setMessage("hello\nworld")
        engine.load(QUrl.fromLocalFile(str(qml_path())))
        window = engine.rootObjects()[0]
        controller.selectSuite("messenger")
        qtbot.waitUntil(lambda: window.findChild(QObject, "messengerResults") is not None)
        window.resize(680, 360)
        controller.selectSuite("pc_tools")
        controller.selectSuite("messenger")
        assert controller.messengerTools.message == "hello\nworld"
        assert not controller.messengerTools.busy
        assert not errors
        window.close()
    finally:
        controller.shutdown()


def test_close_waits_for_both_workers(qtbot, tmp_path):
    from threading import Event
    from contextlib import nullcontext

    controller = Controller(tmp_path / "settings.json", start=False)
    first, second, release_first, release_second = (Event() for _ in range(4))
    controller._recovery_worker._source = lambda: nullcontext(object())
    controller._messenger_worker._source = lambda: nullcontext(object())

    def work(entered, release):
        def operation(service, cancel, emit):
            entered.set()
            release.wait(5)
            assert cancel.is_set()

        return operation

    closed = []
    controller.closeReady.connect(lambda: closed.append(True))
    try:
        controller._recovery_worker.submit(work(first, release_first))
        controller._messenger_worker.submit(work(second, release_second))
        qtbot.waitUntil(lambda: first.is_set() and second.is_set())
        assert not controller.requestClose()
        release_first.set()
        qtbot.wait(100)
        assert not closed
        release_second.set()
        qtbot.waitUntil(lambda: bool(closed))
    finally:
        release_first.set()
        release_second.set()
        controller.shutdown()
