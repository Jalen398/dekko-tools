"""Persistent Security UI state; reads never block telemetry or Qt."""
from contextlib import nullcontext
from datetime import datetime, timezone

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot

from ..core.tasks import TaskManager
from ..core.recovery_worker import RecoveryWorker
from ..services.security_service import SecurityService
from ..services.windows_defender import WindowsDefenderAdapter


class ScanRequestWorker(RecoveryWorker):
    error_message = 'Scan request could not be confirmed. Check Windows Security before trying again.'


def _date(value):
    return value.astimezone().isoformat(timespec='seconds') if value else 'Unknown'


def _flag(value):
    return 'Enabled' if value is True else 'Disabled' if value is False else 'Unknown'


class SecurityBridge(QObject):
    changed = Signal()
    closeApproved = Signal()

    def __init__(self, parent=None, adapter=None, clock=None):
        super().__init__(parent)
        self.adapter = adapter or WindowsDefenderAdapter()
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.service = SecurityService(self.adapter, self.clock)
        self.tasks = TaskManager(self)
        self.tasks.finished.connect(self._read_finished)
        self.tasks.failed.connect(self._read_failed)
        self.worker = ScanRequestWorker(lambda: nullcontext(self.service), self)
        self.worker.finished.connect(self._launch_finished)
        self.worker.failed.connect(self._launch_failed)
        self._read_id = self._launch_id = None
        self._read = None
        self._stale = False
        self._visible = self._closed = self._closing = self._allow_close = self._close_prompt = False
        self._notice = self.adapter.capability_reason
        self._confirmation = {}
        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.refresh)

    @Property('QVariantMap', notify=changed)
    def snapshot(self):
        p = self._read.protection if self._read else None
        return {'service': _flag(p.service_enabled if p else None),
                'antivirus': _flag(p.antivirus_enabled if p else None),
                'realtime': _flag(p.realtime_enabled if p else None),
                'mode': (p.mode if p else None) or 'Unknown',
                'signatures': _date(p.signatures_updated if p else None),
                'quick': _date(p.quick_completed if p else None),
                'full': _date(p.full_completed if p else None),
                'refreshed': _date(p.captured_at if p else None)}

    @Property('QVariantMap', notify=changed)
    def observation(self):
        o = self.service.observation
        elapsed = max(0, int((self.clock() - o.started_at).total_seconds())) if o.started_at else 0
        return {'state': o.state, 'message': o.message, 'type': o.scan_type or '',
                'started': _date(o.started_at), 'ended': _date(o.ended_at), 'elapsed': elapsed}

    @Property(bool, notify=changed)
    def busy(self):
        return self._read_id is not None or self._launch_id is not None

    @Property(bool, notify=changed)
    def stale(self):
        return self._stale

    @Property(bool, notify=changed)
    def canScan(self):
        return not (self._closed or self._closing or self.busy or self._stale) and self.service.eligible(self._read)

    @Property('QVariantMap', notify=changed)
    def confirmation(self):
        return self._confirmation

    @Property(str, notify=changed)
    def notice(self):
        return self._notice

    @Property(bool, notify=changed)
    def closeNeedsConfirmation(self):
        return self._close_prompt

    def _polling(self):
        active = not (self._closed or self._closing) and (self._visible or self.service.outstanding)
        self._timer.start() if active else self._timer.stop()

    @Slot(bool)
    def setVisible(self, visible):
        self._visible = visible
        self._polling()
        if visible:
            self.refresh()

    @Slot()
    def refresh(self):
        if self._closed or self._closing or self.busy:
            return
        self._read_id = self.tasks.submit('pc_tools', 'security', self.adapter.read)
        self.changed.emit()

    def _read_finished(self, task, suite, module, result):
        if self._closed or self._closing or task != self._read_id:
            return
        self._read_id = None
        self._stale = result.protection is None
        if not self._stale:
            self._read = result
        self._notice = result.issue or self.adapter.capability_reason
        self.service.observe(result)
        if self._stale:
            self.cancelConfirmation()
        self._polling()
        self.changed.emit()

    def _read_failed(self, task, suite, module, reason):
        if self._closed or self._closing or task != self._read_id:
            return
        self._read_id = None
        self._stale = True
        self._notice = 'Unable to refresh Defender status. Open Windows Security for current information.'
        self.cancelConfirmation()
        self.changed.emit()

    @Slot(str)
    def requestScan(self, kind):
        if not self.canScan:
            self._notice = self.adapter.capability_reason
            self.changed.emit()
            return
        try:
            intent = self.service.prepare(kind)
        except ValueError:
            return
        self._confirmation = {'token': intent.token, 'type': intent.scan_type}
        self.changed.emit()

    @Slot()
    def cancelConfirmation(self):
        if self._launch_id is None:
            self.service.invalidate()
        self._confirmation = {}
        self.changed.emit()

    @Slot(str)
    def confirmScan(self, token):
        if not self.canScan or token != self._confirmation.get('token'):
            return
        intent = self.service.intent
        self._confirmation = {}
        def launch(service, cancel, emit):
            read = self.adapter.read(cancel)
            if cancel.is_set():
                service.invalidate()
                return
            service.launch(intent, read)
        self._launch_id = self.worker.submit(launch)
        self.changed.emit()

    def _launch_finished(self, task, result):
        if task != self._launch_id:
            return
        self._launch_id = None
        if self._closed or self._closing:
            return
        self._polling()
        self.changed.emit()

    def _launch_failed(self, task, message):
        if task != self._launch_id:
            return
        self._launch_finished(task, None)
        if not (self._closed or self._closing):
            self._notice = message
            self.changed.emit()

    @Slot()
    def openWindowsSecurity(self):
        if self._closed:
            return
        if self.adapter.open_windows_security():
            self._notice = 'Windows Security settings opened. Choose Open Windows Security there.'
        else:
            self._notice = 'Open Windows Security from the Windows Start menu.'
        self.changed.emit()

    def request_close(self):
        if not self._allow_close and (self._launch_id is not None or self.service.outstanding):
            self._close_prompt = True
            self.changed.emit()
            return False
        self._closing = True
        self._timer.stop()
        self.tasks.shutdown()
        # Wait asynchronously for a potentially in-flight launch, never for the scan process.
        if not self.worker.request_close():
            return False
        self.service.detach()
        return True

    @Slot()
    def allowClose(self):
        self._allow_close = True
        self._close_prompt = False
        self.changed.emit()
        self.closeApproved.emit()

    @Slot()
    def keepOpen(self):
        self._close_prompt = False
        self.changed.emit()

    @Slot()
    def shutdown(self):
        if self._closed:
            return
        self._closed = True
        self._timer.stop()
        self.tasks.shutdown()
        self.worker.shutdown()  # Normal window close already drains this short launch worker.
        self.service.detach()
