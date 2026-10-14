"""Persistent Apps inventory and explicit Windows Settings uninstall handoff."""
from datetime import datetime, timezone
from pathlib import Path
from threading import Event

from platformdirs import user_config_path
from PySide6.QtCore import QObject, Property, Signal, Slot

from ..core.file_scan_coordinator import FileScanCoordinator
from ..core.tasks import TaskManager
from ..services.app_uninstall import UninstallService
from ..services.app_usage import format_usage, match_usage
from ..services.windows_app_usage import CAPABILITY_NOTICE, collect_usage
from ..services.windows_apps import discover_apps
from .app_list import AppListModel, size_text


class AppsBridge(QObject):
    changed = Signal()

    def __init__(self, parent=None, coordinator=None, discovery=None, usage=None,
                 uninstaller=None, marker_path=None):
        super().__init__(parent)
        self.coordinator = coordinator or FileScanCoordinator(self)
        self.discovery = discovery or discover_apps
        self.usage = usage or collect_usage
        self.uninstaller = uninstaller or UninstallService()
        self.marker = Path(marker_path) if marker_path else user_config_path('DekkoTools', appauthor=False) / 'uninstall-pending'
        self._model = AppListModel(self)
        self.tasks = TaskManager(self)
        self.tasks.finished.connect(self._finished)
        self.tasks.failed.connect(self._failed)
        self._job = None
        self._cancel = Event()
        self._closed = False
        self._inventory = None
        self._rows = ()
        self._selected = ''
        self._search = ''
        self._notice = ''
        self._stale = False
        self._intent = None
        self._confirmation = {}
        self._reservation = None
        self._interrupted = self.marker.exists()
        self._active = False
        if self._interrupted:
            self.coordinator.set_recovery_block('apps', True)
            self._notice = 'An uninstall flow was left open. Finish any installer, then acknowledge below.'

    @Property(QObject, constant=True)
    def model(self):
        return self._model

    @Property(bool, notify=changed)
    def busy(self):
        return self._job is not None

    @Property(bool, notify=changed)
    def stale(self):
        return self._stale

    @Property(str, notify=changed)
    def coverageText(self):
        coverage = 'Refresh to discover installed apps.' if self._inventory is None else (
            'Inventory complete.' if self._inventory.complete else 'Partial inventory; some sources were unavailable.')
        return coverage + ' Sizes are estimates. ' + CAPABILITY_NOTICE

    @Property('QVariantMap', notify=changed)
    def selectedDetails(self):
        return next((r for r in self._rows if r['appId'] == self._selected), {})

    @Property('QVariantMap', notify=changed)
    def confirmationDetails(self):
        return self._confirmation

    @Property(bool, notify=changed)
    def uninstallActive(self):
        return self._active or self._interrupted

    @Property(bool, notify=changed)
    def interrupted(self):
        return self._interrupted

    @Property(str, notify=changed)
    def notice(self):
        return self._notice

    def _submit(self, kind, operation):
        if self.busy or self._closed:
            return False
        self._cancel = Event()
        self._job = (self.tasks.submit('pc_tools', kind, operation), kind)
        self.changed.emit()
        return True

    @Slot()
    def refresh(self):
        if self.uninstallActive or self._confirmation or self.busy:
            return
        def operation(cancel):
            inventory = self.discovery(self._cancel)
            usages = match_usage(inventory.apps, self.usage(self._cancel), datetime.now(timezone.utc))
            rows = []
            for app, usage in zip(inventory.apps, usages):
                row, detail = format_usage(usage, datetime.now(timezone.utc))
                rows.append({'appId': app.app_id, 'name': app.name, 'publisher': app.publisher,
                             'scope': app.scope, 'source': app.source, 'version': app.version,
                             'nativeIdentity': app.native_identity,
                             'sizeText': size_text(app.estimated_bytes) + (' (estimated)' if app.estimated_bytes is not None else ''),
                             'exactBytesText': str(app.estimated_bytes) if app.estimated_bytes is not None else 'Unknown',
                             'sizeKnown': app.estimated_bytes is not None, 'lastOpenedText': row,
                             'usageDetails': detail, 'iconUrl': '',
                             'actionAvailable': not app.protected and app.action_kind == 'windows_settings'})
            return inventory, tuple(rows)
        self._submit('refresh', operation)

    @Slot()
    def cancelRefresh(self):
        if self._job and self._job[1] == 'refresh':
            self._cancel.set()
            self._notice = 'Cancelling discovery…'
            self.changed.emit()

    @Slot(str)
    def setSearch(self, text):
        self._search = text.casefold().strip()
        self._apply_rows()

    def _apply_rows(self):
        self._model.replace(r for r in self._rows if self._search in (r['name'] + ' ' + r['publisher']).casefold())
        self.changed.emit()

    @Slot(str)
    def selectApp(self, app_id):
        if not self.busy and not self._confirmation and not self.uninstallActive:
            self._selected = app_id if any(r['appId'] == app_id for r in self._rows) else ''
            self.changed.emit()

    @Slot()
    def requestUninstall(self):
        if self.busy or self.uninstallActive or self.coordinator.busy or not self.selectedDetails.get('actionAvailable'):
            self._notice = 'Select an eligible app and wait for active scans to finish.'
            self.changed.emit()
            return
        app_id = self._selected
        self._submit('prepare', lambda cancel: self.uninstaller.prepare(app_id))

    @Slot()
    def cancelConfirmation(self):
        self.uninstaller.cancel()
        self._confirmation = {}
        self._intent = None
        self.changed.emit()

    @Slot(str)
    def confirmUninstall(self, token):
        if self.busy or not self._intent or token != self._confirmation.get('token'):
            return
        try:
            self._reservation = self.coordinator.reserve_external('apps')
            self.marker.parent.mkdir(parents=True, exist_ok=True)
            self.marker.write_text('unfinished\n', encoding='utf-8')
        except (OSError, RuntimeError):
            if self._reservation:
                self.coordinator.release_external('apps', self._reservation)
                self._reservation = None
            self._notice = 'Uninstall could not start; finish scans and check settings access.'
            self.changed.emit()
            return
        intent = self._intent
        self._confirmation = {}
        self._active = True
        # Only opens the fixed Settings URI; no removal runs inside this read worker.
        self._submit('launch', lambda cancel: self.uninstaller.launch(intent, token) if not cancel.is_set() else None)

    @Slot()
    def finishUninstall(self):
        if self._active and not self.busy:
            intent = self._intent
            self._submit('verify', lambda cancel: self.uninstaller.verify(intent))

    def _release(self):
        try:
            self.marker.unlink(missing_ok=True)
        except OSError:
            self._notice += ' Restart acknowledgement could not be cleared.'
        if self._reservation:
            self.coordinator.release_external('apps', self._reservation)
        self._reservation = None
        self._active = self._interrupted = False
        self.coordinator.set_recovery_block('apps', False)
        self._intent = None

    @Slot()
    def acknowledgeInterruptedFlow(self):
        if self._interrupted and not self.busy:
            self._release()
            self._notice = 'Acknowledged. No uninstall was restarted.'
            self.changed.emit()

    def _finished(self, task_id, suite, kind, result):
        if self._closed or not self._job or self._job[0] != task_id:
            return
        self._job = None
        if kind == 'refresh':
            if self._cancel.is_set():
                self._notice = 'Discovery cancelled; previous results retained.'
            elif not result[0].apps and not result[0].complete and self._inventory:
                self._stale = True
                self._notice = 'Discovery unavailable; showing previous inventory.'
            else:
                self._inventory, self._rows = result
                self._stale = False
                self._apply_rows()
        elif kind == 'prepare':
            self._intent = result
            self._confirmation = {'token': result.confirmation_token, 'name': result.app.name,
                                  'version': result.app.version, 'nativeIdentity': result.app.native_identity,
                                  'scope': result.app.scope, 'source': result.app.source,
                                  'message': 'Open Windows installed apps, then choose this app to uninstall. Its uninstaller may remove saved data. Finish or cancel it before returning here.'}
        elif kind == 'launch':
            self._notice = 'Windows installed apps opened. Choose the selected app. Return here after its uninstaller finishes or is cancelled.'
        elif kind == 'verify':
            self._notice = result.state + ': ' + result.reason
            self._release()
            self._stale = True
        self.changed.emit()

    def _failed(self, task_id, suite, kind, reason):
        if self._closed or not self._job or self._job[0] != task_id:
            return
        self._job = None
        self._notice = 'Operation unavailable; no removal was confirmed.'
        if kind == 'refresh':
            self._stale = True
        elif kind == 'launch':
            self._release()
        self.changed.emit()

    def shutdown(self):
        self._closed = True
        self._cancel.set()
        self.uninstaller.cancel()
        self.tasks.shutdown()
