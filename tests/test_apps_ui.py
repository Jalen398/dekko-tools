from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from dekko_tools.app import Controller, qml_path


def test_cleaner_views_load_and_preserve_tab(qtbot, tmp_path):
    controller = Controller(tmp_path / 'settings.json', start=False)
    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda warnings: errors.extend(str(w) for w in warnings))
    engine.rootContext().setContextProperty('backend', controller)
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    window = engine.rootObjects()[0]
    try:
        controller.selectModule('cleaner')
        assert controller.storageTools
        controller.storageTools.setView('apps')
        qtbot.waitUntil(lambda: window.findChild(QObject, 'appsResults') is not None)
        window.resize(680, 360)
        controller.selectSuite('messenger')
        controller.selectSuite('pc_tools')
        assert controller.storageTools.viewId == 'apps'
        qtbot.waitUntil(lambda: window.findChild(QObject, 'appsResults') is not None)
        controller.storageTools.setView('files')
        qtbot.waitUntil(lambda: window.findChild(QObject, 'storageResults') is not None)
        assert not errors
    finally:
        window.close()
        controller.shutdown()
