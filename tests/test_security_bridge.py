from datetime import datetime, timezone
from threading import Event
from PySide6.QtCore import QTimer

from dekko_tools.services.security_models import DefenderRead, ProtectionSnapshot


class Adapter:
    scan_capable = True
    capability_reason = 'Fixture unavailable'

    def __init__(self):
        self.calls = []
        self.release = None
        self.failure = False

    def read(self, cancel):
        if self.release:
            self.release.wait(3)
        if self.failure:
            return DefenderRead(None, issue='Unavailable')
        return DefenderRead(ProtectionSnapshot(True, True, True, 'Normal', None, None, None,
                                               datetime.now(timezone.utc)), (), True)

    def launch_scan(self, kind):
        self.calls.append(kind)
        return type('Process', (), {'poll': lambda self: None})()

    def open_windows_security(self):
        return False


def test_refresh_coalesces_and_keeps_old_snapshot(qtbot):
    from dekko_tools.bridge.security import SecurityBridge
    adapter = Adapter()
    bridge = SecurityBridge(adapter=adapter)
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: not bridge.busy)
        assert bridge.snapshot['service'] == 'Enabled'
        adapter.failure = True
        bridge.refresh()
        bridge.refresh()
        qtbot.waitUntil(lambda: not bridge.busy)
        assert bridge.snapshot['service'] == 'Enabled' and bridge.stale
        assert not bridge.canScan
        assert adapter.calls == []
    finally:
        bridge.shutdown()


def test_background_read_keeps_qt_alive_and_shutdown_ignores_result(qtbot):
    from dekko_tools.bridge.security import SecurityBridge
    adapter = Adapter()
    adapter.release = Event()
    bridge = SecurityBridge(adapter=adapter)
    beats = []
    timer = QTimer()
    timer.timeout.connect(lambda: beats.append(1))
    timer.start(5)
    try:
        bridge.setVisible(True)
        qtbot.waitUntil(lambda: len(beats) >= 3)
        assert bridge.busy
        bridge.shutdown()
        adapter.release.set()
        qtbot.wait(60)
        assert bridge.snapshot['service'] == 'Unknown'
        assert not bridge.canScan
    finally:
        timer.stop()
        adapter.release.set()
        bridge.shutdown()


def test_confirm_once_tab_persistence_and_close_detaches(qtbot):
    from dekko_tools.bridge.security import SecurityBridge
    adapter = Adapter()
    bridge = SecurityBridge(adapter=adapter)
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: not bridge.busy)
        bridge.requestScan('QuickScan')
        token = bridge.confirmation['token']
        bridge.confirmScan(token)
        bridge.confirmScan(token)
        qtbot.waitUntil(lambda: not bridge.busy)
        assert adapter.calls == ['QuickScan']
        bridge.setVisible(False)
        assert bridge.observation['state'] == 'requesting'
        assert not bridge.request_close()
        assert bridge.closeNeedsConfirmation
        bridge.allowClose()
        qtbot.waitUntil(bridge.request_close)
    finally:
        bridge.allowClose()
        bridge.shutdown()


def test_cancel_confirmation_and_windows_security_fallback(qtbot):
    from dekko_tools.bridge.security import SecurityBridge
    adapter = Adapter()
    bridge = SecurityBridge(adapter=adapter)
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: not bridge.busy)
        bridge.requestScan('FullScan')
        token = bridge.confirmation['token']
        bridge.cancelConfirmation()
        bridge.confirmScan(token)
        assert adapter.calls == []
        bridge.openWindowsSecurity()
        assert 'Start' in bridge.notice
    finally:
        bridge.shutdown()
