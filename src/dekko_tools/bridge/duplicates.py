"""Persistent, read-only duplicate inspection state and validated folder actions."""
from pathlib import Path
from datetime import datetime

from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from ..core.config import Settings
from ..core.file_scan_coordinator import FileScanCoordinator
from ..core.tasks import TaskManager
from ..services.duplicate_models import DuplicateQuery
from ..services.duplicates import scan_duplicates
from ..services.file_models import ScanQuery
from .duplicate_list import DuplicateListModel
from .file_actions import policy_factory, validated_parent
from .file_tools import size_bytes


class DuplicatesBridge(QObject):
    changed = Signal()
    draftChanged = Signal()

    def __init__(self, parent=None, coordinator=None, settings_provider=None, policy_factory=None, opener=None):
        super().__init__(parent)
        self._owns_coordinator = coordinator is None
        self.coordinator = coordinator if coordinator is not None else FileScanCoordinator(self)
        self.coordinator.changed.connect(self.changed)
        self.coordinator.event.connect(self._event)
        self.coordinator.finished.connect(self._finished)
        self.coordinator.failed.connect(self._failed)
        self._settings_provider = settings_provider or Settings
        self._injected_policy = policy_factory
        self._opener = opener or QDesktopServices.openUrl
        self._model = DuplicateListModel(self)
        self._task_id = self._query = None
        self._state = 'READY TO SCAN'
        self._progress = 'Choose a local folder to find exact copies.'
        self._summary = self._notice = ''
        self._selected = {}
        self._draft = dict(root='', minimum='1', maximum='', extensions='', subfolder='', readBudgetGiB='100')
        self._open_task = None
        self._open_tasks = TaskManager(self)
        self._open_tasks.finished.connect(self._opened)
        self._open_tasks.failed.connect(self._open_failed)

    @Property(QObject, constant=True)
    def model(self):
        return self._model

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def progressText(self):
        return self._progress

    @Property(str, notify=changed)
    def querySummary(self):
        return self._summary

    @Property(str, notify=changed)
    def notice(self):
        return self._notice

    @Property('QVariantMap', notify=changed)
    def selectedDetails(self):
        return self._selected

    @Property(bool, notify=changed)
    def busy(self):
        return self.coordinator.busy and self.coordinator.owner == 'duplicates'

    @Property(bool, notify=changed)
    def scanBlocked(self):
        return self.coordinator.busy and self.coordinator.owner != 'duplicates'

    @Property(str, notify=changed)
    def activeScanOwner(self):
        return self.coordinator.owner

    @Property('QVariantMap', notify=draftChanged)
    def draft(self):
        return self._draft

    @Property(str, notify=draftChanged)
    def displayRoot(self):
        return QUrl(self._draft['root']).toLocalFile()

    def _policy_factory(self):
        return self._injected_policy or policy_factory(self._settings_provider())

    @Slot(str, str)
    def updateDraft(self, key, value):
        if key in self._draft and not self.busy:
            self._draft = {**self._draft, key: value}
            self.draftChanged.emit()

    @Slot()
    def startScan(self):
        if self.busy:
            return
        d = self._draft
        try:
            url = QUrl(d['root'])
            if not url.isLocalFile() or url.host() or not url.toLocalFile():
                raise ValueError('Choose a local folder with Choose folder.')
            if not d['readBudgetGiB'].isascii() or not d['readBudgetGiB'].isdigit():
                raise ValueError('Read budget must be a whole GiB between 1 and 1024.')
            query = DuplicateQuery(ScanQuery(Path(url.toLocalFile()), size_bytes(d['minimum']),
                size_bytes(d['maximum'], True), tuple('.' + e.strip().lstrip('.').casefold()
                for e in d['extensions'].split(',') if e.strip()), d['subfolder'].strip()),
                int(d['readBudgetGiB']) * 1024**3)
            task = self.coordinator.start('duplicates', scan_duplicates, query, self._policy_factory())
        except (ValueError, RuntimeError) as exc:
            self._notice = str(exc)
            self.changed.emit()
            return
        self._task_id, self._query = task, query.scan
        self._model.replace(())
        self._selected = {}
        self._notice = ''
        self._summary = (f'{query.scan.root} | Size: {d["minimum"]}–{d["maximum"] or "unlimited"} MiB'
                         f' | Types: {d["extensions"] or "all"} | Subfolder: {d["subfolder"] or "all"}'
                         f' | Read budget: {d["readBudgetGiB"]} GiB')
        self._state = 'FINDING CANDIDATES'
        self._progress = 'Inspecting metadata. Total work is unknown.'
        self.changed.emit()

    @Slot()
    def cancelScan(self):
        if self.coordinator.cancel('duplicates', self._task_id):
            self._state = 'CANCELLING'
            self._notice = 'Waiting for the current filesystem read to return.'
            self.changed.emit()

    def _event(self, owner, task_id, event):
        if owner != 'duplicates' or task_id != self._task_id:
            return
        if event.kind == 'groups':
            self._model.append(event.payload)
        elif event.kind == 'progress':
            p = event.payload
            if self._state != 'CANCELLING':
                self._state = p.phase
            self._progress = (f'{p.inspected:,} inspected · {p.candidates:,} candidates · {p.hashed:,} hashed'
                              f' · {p.bytes_read / 1024**3:.2f} GiB read · {p.groups:,} groups · {p.skipped:,} skipped'
                              f' · {p.elapsed_seconds:.0f}s elapsed')
        self.changed.emit()

    def _finished(self, owner, task_id, result):
        if owner != 'duplicates' or task_id != self._task_id:
            return
        self._task_id = None
        self._model.replace(result.groups)
        self._selected = {}
        self._state = result.outcome
        self._progress = (f'{len(result.groups):,} verified groups · {result.redundant_bytes:,} redundant logical bytes'
                          f' · {result.progress.bytes_read / 1024**3:.2f} GiB read · {result.progress.skipped:,} skipped'
                          f' · {result.progress.elapsed_seconds:.0f}s elapsed')
        self._notice = ', '.join(f'{reason}: {count}' for reason, count in result.progress.skip_counts)
        if result.outcome in ('CANCELLED', 'RESULT LIMIT REACHED'):
            self._notice = f'Incomplete scan: {result.progress.limit_reason or "cancelled"}. Only completed groups are shown. ' + self._notice
        self.changed.emit()

    def _failed(self, owner, task_id, reason):
        if owner == 'duplicates' and task_id == self._task_id:
            self._task_id = None
            self._state = 'ERROR'
            self._notice = 'Scan unavailable. Windows and verified local protection are required. No files were changed.'
            self._progress = 'Incomplete scan. Any visible groups cover only processed files.'
            self.changed.emit()

    @Slot(str)
    def toggleGroup(self, group_id):
        self._model.toggle_group(group_id)
        if self._selected and self._model.entry_for_key(self._selected['key']) is None:
            self._selected = {}
        self.changed.emit()

    @Slot(str)
    def selectKey(self, key):
        entry = self._model.entry_for_key(key)
        self._selected = {}
        if entry:
            try:
                modified = datetime.fromtimestamp(entry.modified_ns / 1e9).astimezone().strftime('%Y-%m-%d %H:%M')
            except (ValueError, OSError, OverflowError):
                modified = 'Date unavailable'
            size = (f'{entry.logical_bytes / 1024**3:.2f} GiB' if entry.logical_bytes >= 1024**3 else
                    f'{entry.logical_bytes / 1024**2:.2f} MiB' if entry.logical_bytes >= 1024**2 else
                    f'{entry.logical_bytes:,} bytes')
            self._selected = {'key': key, 'path': str(entry.path), 'exactBytes': str(entry.logical_bytes),
                              'modifiedText': modified, 'sizeText': size}
        self.changed.emit()

    @Slot()
    def openSelectedFolder(self):
        if self.busy or self._open_task is not None or not self._selected or self._query is None:
            return
        entry = self._model.entry_for_key(self._selected['key'])
        if entry is None:
            return
        root, factory = self._query.root, self._policy_factory()
        self._open_task = self._open_tasks.submit('pc_tools', 'duplicates',
            lambda cancel: str(validated_parent(entry, root, factory())))

    def _opened(self, task_id, suite, module, folder):
        if task_id != self._open_task:
            return
        self._open_task = None
        if not self._opener(QUrl.fromLocalFile(folder)):
            self._notice = 'File Explorer could not open that folder.'
            self.changed.emit()

    def _open_failed(self, task_id, suite, module, reason):
        if task_id == self._open_task:
            self._open_task = None
            self._notice = 'The selected file or folder changed, is protected, or is unavailable.'
            self.changed.emit()

    def shutdown(self):
        self._open_tasks.shutdown()
        if self._owns_coordinator:
            self.coordinator.shutdown()
