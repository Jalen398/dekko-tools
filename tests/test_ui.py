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
