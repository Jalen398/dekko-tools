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
