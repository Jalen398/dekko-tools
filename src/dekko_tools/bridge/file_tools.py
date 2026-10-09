"""Persistent file-tool state and narrow, validated UI actions."""
import logging
import sys
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from platformdirs import user_config_path, user_log_path
from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from ..core.scan_tasks import ScanTaskManager
from ..core.tasks import TaskManager
from ..safety.windows_paths import windows_policy
from ..services.file_models import ScanQuery
from ..services.filesystem import fingerprint
from .file_list import FileListModel


def size_bytes(value, optional=False):
    if optional and not value.strip():
        return None
    try:
        number = Decimal(value.strip()) * 1024**2
        if not number.is_finite() or number < 0 or number != number.to_integral_value():
            raise ValueError()
        if number > 2**63 - 1:
            raise ValueError()
        return int(number)
    except (ValueError, InvalidOperation):
        raise ValueError('Enter a nonnegative MiB size within the supported range.') from None


def date_bound(value, end=False):
    if not value.strip():
        return None
    try:
        parsed = date.fromisoformat(value.strip())
        if parsed.isoformat() != value.strip():
            raise ValueError()
        return datetime.combine(parsed, time.max if end else time.min).astimezone()
    except (ValueError, OSError, OverflowError):
        raise ValueError('Enter dates as YYYY-MM-DD.') from None


class FileToolsBridge(QObject):
    changed = Signal()
    draftChanged = Signal()

    def __init__(self, parent=None, policy_factory=None, opener=None, settings_provider=None):
        super().__init__(parent)
        self._injected_policy = policy_factory
        self._settings_provider = settings_provider
        self._opener = opener or QDesktopServices.openUrl
        self._model = FileListModel(self)
        self.tasks = ScanTaskManager(self)
        self.tasks.event.connect(self._event)
        self.tasks.finished.connect(self._finished)
        self.tasks.failed.connect(self._failed)
        self._open_tasks = TaskManager(self)
        self._open_tasks.finished.connect(self._opened)
        self._open_tasks.failed.connect(self._open_failed)
        self._open_task = None
        self._task_id = None
        self._query = None
        self._state = 'READY TO SCAN'
        self._progress = 'Choose a local folder to begin.'
        self._summary = ''
        self._notice = ''
        self._selected = {}
        self._draft = dict(root='', minimum='100', maximum='', extensions='', subfolder='', after='', before='')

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
        return self.tasks.busy

    @Property('QVariantMap', notify=draftChanged)
    def draft(self):
        return self._draft

    @Property(str, notify=draftChanged)
    def displayRoot(self):
        return QUrl(self._draft['root']).toLocalFile()

    @Slot(str, str)
    def updateDraft(self, key, value):
        if key in self._draft and not self.busy:
            self._draft = {**self._draft, key: value}
            self.draftChanged.emit()

    def _policy_factory(self):
        if self._injected_policy:
            return self._injected_policy
        exclusions = tuple(Path(p) for p in self._settings_provider().exclusions) if self._settings_provider else ()
        app_paths = (Path(__file__).parents[1], user_config_path('DekkoTools', appauthor=False),
                     user_log_path('DekkoTools', appauthor=False))
        if getattr(sys, 'frozen', False):
            app_paths = (*app_paths, Path(sys.executable).parent)
        return lambda: windows_policy(exclusions, app_paths)

    @Slot(QUrl, str, str, str, str, str, str)
    def startScan(self, root_url, minimum_mib, maximum_mib, extensions, subfolder, modified_after, modified_before):
        if self.busy:
            return
        try:
            if not root_url.isLocalFile() or root_url.host() or not root_url.toLocalFile():
                raise ValueError('Choose a local folder with Choose folder.')
            query = ScanQuery(Path(root_url.toLocalFile()), size_bytes(minimum_mib),
                              size_bytes(maximum_mib, True),
                              tuple('.' + e.strip().lstrip('.').casefold() for e in extensions.split(',') if e.strip()),
                              subfolder.strip(), date_bound(modified_after), date_bound(modified_before, True))
        except ValueError as exc:
            self._notice = str(exc)
            self.changed.emit()
            return
        self._model.replace(())
        self._selected = {}
        self._notice = ''
        self._query = query
        self._summary = (f'{query.root} | Size: {minimum_mib}–{maximum_mib or "unlimited"} MiB'
                         f' | Types: {extensions or "all"} | Subfolder: {subfolder or "all"}'
                         f' | Modified: {modified_after or "any"} to {modified_before or "any"}')
        self._state = 'SCANNING'
        self._progress = 'Inspecting metadata. Total work is unknown. Live rows are not yet sorted.'
        self._task_id = self.tasks.start(query, self._policy_factory())
        self.changed.emit()

    @Slot()
    def cancelScan(self):
        if self.busy:
            self.tasks.cancel()
            self._state = 'CANCELLING'
            self._notice = 'Waiting for the current filesystem read to return.'
            self.changed.emit()

    def _event(self, task_id, event):
        if task_id != self._task_id:
            return
        if event.kind == 'batch':
            self._model.append(event.payload)
        elif event.kind == 'progress':
            p = event.payload
            self._progress = f'{p.inspected:,} inspected · {p.matched:,} matches · {p.skipped:,} skipped · {p.elapsed_seconds:.0f}s'
        self.changed.emit()

    def _finished(self, task_id, result):
        if task_id != self._task_id:
            return
        self._task_id = None
        self._model.replace(result.entries)
        self._selected = {}
        self._state = result.outcome
        self._progress = (f'{len(result.entries):,} matching files · {result.logical_bytes / 1024**3:.2f} GiB logical size'
                          f' · {result.progress.skipped:,} skipped · Largest first')
        reasons = ', '.join(f'{reason}: {count}' for reason, count in result.skip_counts)
        self._notice = reasons
        if result.outcome == 'CANCELLED':
            self._notice = 'Partial results. Scan cancelled before all files were inspected. ' + reasons
        elif result.outcome == 'RESULT LIMIT REACHED':
            self._notice = f'Incomplete scan: {result.progress.limit_reason} limit. Narrow the root or filters. ' + reasons
        logging.getLogger('dekko').info('File scan %s: %d matches, %d skipped', result.outcome,
                                        len(result.entries), result.progress.skipped)
        self.changed.emit()

    def _failed(self, task_id, reason):
        if task_id == self._task_id:
            self._task_id = None
            self._state = 'ERROR'
            self._notice = 'Scan unavailable. Check that the folder is local, accessible and not protected. File scanning requires Windows.'
            self._progress = 'Incomplete results. Nothing was changed.'
            self.changed.emit()

    @Slot(int)
    def selectRow(self, index):
        entry = self._model.entry_at(index)
        self._selected = {'row': index, 'path': str(entry.path), 'bytes': entry.logical_bytes} if entry else {}
        self.changed.emit()

    @Slot()
    def openSelectedFolder(self):
        if self.busy or self._open_task is not None or not self._selected or self._query is None:
            return
        entry = self._model.entry_at(self._selected['row'])
        root, factory = self._query.root, self._policy_factory()
        def validate(cancel):
            policy = factory()
            policy.validate_root(root)
            info, reason = policy.inspect(entry.path, root)
            if reason or info is None or fingerprint(info) != (entry.identity, entry.logical_bytes, entry.modified_ns):
                raise ValueError('File changed or unavailable.')
            policy.validate_root(entry.path.parent)
            return str(entry.path.parent)
        self._open_task = self._open_tasks.submit('pc_tools', 'large_files', validate)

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
        self.tasks.shutdown()
        self._open_tasks.shutdown()
