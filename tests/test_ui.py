from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlApplicationEngine

from dekko_tools.app import Controller, qml_path


def test_qml_load_and_suite_switch(qtbot, tmp_path):
    controller = Controller(tmp_path / 'settings.json', start=False)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('backend', controller)
    errors = []
    engine.warnings.connect(lambda warnings: errors.extend(str(w) for w in warnings))
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    assert engine.rootObjects(), errors
    window = engine.rootObjects()[0]
    controller.selectModule('network')
    controller.selectSuite('messenger')
    assert controller.suiteId == 'messenger'
    controller.selectSuite('pc_tools')
    assert controller.moduleId == 'network'
    assert not errors
    window.close()
    controller.shutdown()


def test_adapter_error_preserves_other_metrics(qtbot, tmp_path, monkeypatch):
    controller = Controller(tmp_path / 'settings.json', start=False)
    monkeypatch.setattr(controller.service, 'sample', lambda: {'cpu': 25, 'warnings': (), 'download': 0, 'upload': 0})
    def broken_adapters():
        raise OSError('permission denied')
    monkeypatch.setattr(controller.service, 'adapters', broken_adapters)
    controller.refresh()
    qtbot.waitUntil(lambda: controller._telemetry_id is None)
    assert controller.metrics['cpu'] == 25
    assert controller.status == 'PARTIAL DATA'
    assert controller.adapters == []
    controller.shutdown()


def test_window_fits_scaled_laptop(qtbot, tmp_path):
    controller = Controller(tmp_path / 'settings.json', start=False)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('backend', controller)
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    window = engine.rootObjects()[0]
    assert window.minimumWidth() <= 640
    assert window.minimumHeight() <= 340
    window.resize(680, 360)
    assert window.width() == 680
    assert window.height() == 360
    window.close()
    controller.shutdown()


def test_initial_window_leaves_room_for_frame(qtbot, tmp_path):
    controller = Controller(tmp_path / 'settings.json', start=False)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('backend', controller)
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    window = engine.rootObjects()[0]
    available = window.screen().availableGeometry()
    try:
        assert window.height() <= available.height() - 64
        assert window.width() <= available.width() - 48
    finally:
        window.close()
        controller.shutdown()


def test_intro_finishes_and_respects_reduced_motion(qtbot, tmp_path):
    from PySide6.QtCore import QMetaObject
    controller = Controller(tmp_path / 'settings.json', start=False)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('backend', controller)
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    window = engine.rootObjects()[0]
    try:
        assert QMetaObject.invokeMethod(window, 'showIntro')
        assert window.property('introVisible') is True
        qtbot.waitUntil(lambda: window.property('introVisible') is False, timeout=3000)
        controller.savePreferences(True, 'Midnight')
        QMetaObject.invokeMethod(window, 'showIntro')
        assert window.property('introVisible') is False
    finally:
        window.close()
        controller.shutdown()


def test_intro_can_be_skipped_with_escape(qtbot, tmp_path):
    from PySide6.QtCore import QMetaObject, Qt
    from PySide6.QtTest import QTest
    controller = Controller(tmp_path / 'settings.json', start=False)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('backend', controller)
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    window = engine.rootObjects()[0]
    try:
        QMetaObject.invokeMethod(window, 'showIntro')
        qtbot.waitUntil(lambda: window.property('introVisible') is True)
        QTest.keyClick(window, Qt.Key_Escape)
        qtbot.waitUntil(lambda: window.property('introVisible') is False)
    finally:
        window.close()
        controller.shutdown()


def test_windows_icon_has_small_and_large_images(qtbot):
    from PySide6.QtGui import QIcon
    icon = QIcon(str(qml_path().parents[1] / 'assets' / 'dekko.ico'))
    assert not icon.isNull()
    assert {16, 32, 48, 256}.issubset({size.width() for size in icon.availableSizes()})
    assert not icon.pixmap(32, 32).isNull()
