from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from dekko_tools.app import Controller, qml_path


def test_security_page_loads_with_unknown_status_and_reachable_actions(qtbot, tmp_path):
    controller = Controller(tmp_path / 'settings.json', start=False)
    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda values: errors.extend(str(x) for x in values))
    engine.rootContext().setContextProperty('backend', controller)
    try:
        assert controller.securityTools.snapshot['service'] == 'Unknown'
        engine.load(QUrl.fromLocalFile(str(qml_path())))
        assert engine.rootObjects()
        window = engine.rootObjects()[0]
        window.resize(680, 360)
        controller.selectModule('security')
        qtbot.waitUntil(lambda: window.findChild(QObject, 'securityPage') is not None)
        assert not window.findChild(QObject, 'securityQuickScan').property('enabled')
        assert window.findChild(QObject, 'securityOpenWindows').property('enabled')
        controller.securityTools.requestScan('QuickScan')
        assert not controller.securityTools.confirmation
        assert not errors
        window.close()
    finally:
        controller.shutdown()


def test_controller_keeps_window_open_until_scan_close_approved(qtbot, tmp_path):
    from dekko_tools.services.security_models import ScanObservation
    controller = Controller(tmp_path / 'settings.json', start=False)
    try:
        controller.securityTools.service.observation = ScanObservation('unknown')
        assert not controller.requestClose()
        assert controller.securityTools.closeNeedsConfirmation
        controller.cancelClose()
        assert not controller.securityTools.closeNeedsConfirmation
        assert not controller._close_timer.isActive()
        controller.securityTools.allowClose()
        qtbot.waitUntil(controller.requestClose)
    finally:
        controller.shutdown()
