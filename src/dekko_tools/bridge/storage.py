"""Persistent storage snapshot UI; all large tree projections stay on one worker."""
import sys
from pathlib import Path

from platformdirs import user_config_path, user_log_path
from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from ..core.file_scan_coordinator import FileScanCoordinator
from ..core.storage_selection import StorageSelection
from ..core.tasks import TaskManager
from ..safety.storage_policy import make_storage_policy
from ..services.storage_inventory import scan_storage
from ..services.storage_models import StorageQuery
from ..services.windows_drives import discover_drives
from .app_list import RowModel, size_text

ROLES = ('nodeId', 'name', 'kind', 'path', 'sizeText', 'exactBytesText', 'fileCountText',
         'coverageText', 'eligible', 'protectionReason', 'checkState')


class StorageBridge(QObject):
    changed = Signal()

    def __init__(self, parent=None, coordinator=None, policy_factory=None, drive_provider=None,
                 opener=None, settings_provider=None):
        super().__init__(parent)
        self.coordinator = coordinator or FileScanCoordinator(self)
        self.policy_factory = policy_factory or self._default_policy
        self.settings_provider = settings_provider
        self.drive_provider = drive_provider or discover_drives
        self.opener = opener or QDesktopServices.openUrl
        self._model, self._review_model = RowModel(ROLES, self), RowModel(ROLES, self)
        self.tasks = TaskManager(self)
        self.tasks.finished.connect(self._projected)
        self.tasks.failed.connect(self._projection_failed)
        self.coordinator.finished.connect(self._scanned)
        self.coordinator.failed.connect(self._failed)
        self.coordinator.event.connect(self._progress)
        self.coordinator.changed.connect(self.changed)
        self._scan = self._projection = None
        self._selection = None  # Used exclusively by projection worker.
        self._directory = None
        self._history = []
        self._drives = []
        self._folder = None
        self._view_id = 'files'
        self._state = 'READY'
        self._notice = 'Use Recovery to enable reviewed file moves. Moving files does not free space.'
        self._summary = 'Choose a folder or discover local drives.'
        self._details = {}
        self._breadcrumbs = []
        self._selected_bytes = self._selected_count = 0
        self._closed = False
        self._review_visible = False
        self._recovery_export = None
        self._revision = 0
        self._stale = False

    @Property(str, notify=changed)
    def viewId(self):
        return self._view_id

    @Slot(str)
    def setView(self, view):
        if view in ('files', 'apps', 'recovery'):
            self._view_id = view
            self.changed.emit()

    def _default_policy(self):
        settings = self.settings_provider() if self.settings_provider else None
        app_paths = (Path(__file__).parents[1], user_config_path('DekkoTools', appauthor=False),
                     user_log_path('DekkoTools', appauthor=False))
        if getattr(sys, 'frozen', False):
            app_paths += (Path(sys.executable).parent,)
        return make_storage_policy(tuple(Path(p) for p in settings.exclusions) if settings else (), app_paths)

    @Property(QObject, constant=True)
    def model(self):
        return self._model

    @Property(QObject, constant=True)
    def reviewModel(self):
        return self._review_model

    @Property('QVariantList', notify=changed)
    def drives(self):
        return self._drives

    @Property('QVariantList', notify=changed)
    def breadcrumbs(self):
        return self._breadcrumbs

    @Property('QVariantMap', notify=changed)
    def selectedDetails(self):
        return self._details

    @Property(bool, notify=changed)
    def busy(self):
        return self._scan is not None

    @Property(bool, notify=changed)
    def projectionBusy(self):
        return self._projection is not None

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def notice(self):
        return self._notice

    @Property(str, notify=changed)
    def summary(self):
        return self._summary

    @Property(str, notify=changed)
    def selectedBytesText(self):
        return size_text(self._selected_bytes)

    @Property(int, notify=changed)
    def selectedCount(self):
        return self._selected_count

    @Property(str, notify=changed)
    def activeScanOwner(self):
        return self.coordinator.owner

    @Property(bool, notify=changed)
    def reviewVisible(self):
        return self._review_visible

    def _submit(self, kind, operation):
        if self._closed or self.projectionBusy or self.busy:
            return False
        self._revision += 1
        self._recovery_export = None
        self._projection = (self.tasks.submit('cleaner', kind, operation), kind)
        self.changed.emit()
        return True

    @Slot()
    def refreshDrives(self):
        self._submit('drives', lambda cancel: self.drive_provider())

    @Slot(str, bool)
    def setDriveSelected(self, drive_id, selected):
        if self.busy or self.projectionBusy:
            return
        self._folder = None
        self._drives = [dict(d, selected=selected) if d['id'] == drive_id and d['ready'] else d for d in self._drives]
        self.changed.emit()

    @Slot(QUrl)
    def setFolderRoot(self, url):
        if not self.busy and not self.projectionBusy and url.isLocalFile():
            self._folder = Path(url.toLocalFile())
            self._summary = str(self._folder)
            self.changed.emit()

    @Slot()
    def startScan(self):
        if self.busy or self.projectionBusy:
            return
        try:
            roots = (self._folder,) if self._folder else tuple(Path(d['path']) for d in self._drives if d['selected'])
            query = StorageQuery(roots)
            self._scan = self.coordinator.start('cleaner', scan_storage, query, self.policy_factory)
        except (ValueError, RuntimeError):
            self._notice = 'Choose targets and wait for other scans or uninstalling to finish.'
            self.changed.emit()
            return
        self._selection = None
        self._recovery_export = None
        self._stale = False
        self._revision += 1
        self._model.replace(())
        self._review_model.replace(())
        self._selected_count = self._selected_bytes = 0
        self._directory = None
        self._history = []
        self._details = {}
        self._state = 'SCANNING'
        self._review_visible = False
        self.changed.emit()

    @Slot()
    def cancelScan(self):
        if self._scan:
            self.coordinator.cancel('cleaner', self._scan)
            self._state = 'CANCELLING'
            self.changed.emit()

    def _progress(self, owner, task, event):
        if owner == 'cleaner' and task == self._scan:
            p = event.payload if hasattr(event, 'payload') else None
            if p:
                self._summary = f'{p.inspected:,} entries inspected • {p.skipped:,} skipped'
                self.changed.emit()

    def _row(self, node, checked, eligible):
        count, total = checked.get(node.id, 0), eligible.get(node.id, 0)
        return {'nodeId': node.id, 'name': node.path.name or str(node.path), 'kind': node.kind,
                'path': str(node.path), 'sizeText': ('at least ' if not node.complete else '') + size_text(node.logical_bytes),
                'exactBytesText': str(node.logical_bytes) if node.logical_bytes is not None else 'Unknown',
                'fileCountText': str(node.file_count), 'coverageText': 'Complete' if node.complete else 'Incomplete',
                'eligible': node.eligible and total > 0, 'protectionReason': node.protection_reason,
                'checkState': 0 if not count else 2 if count == total else 1}

    def _view(self, directory, detail_id=None, review=False):
        selection = self._selection
        projection = selection.projection()
        checked, eligible = dict(projection.checked_counts), dict(projection.eligible_counts)
        ids = selection.snapshot.roots if directory is None else selection.children[directory]
        rows = tuple(self._row(selection.nodes[i], checked, eligible) for i in ids)
        review_rows = ()
        if review:
            review_rows = tuple(self._row(selection.nodes[i], checked, eligible) for i in selection.review().file_ids)
        crumbs = []
        current = directory
        while current:
            node = selection.nodes[current]
            crumbs.append({'nodeId': current, 'name': node.path.name or str(node.path)})
            current = node.parent_id
        details = self._row(selection.nodes[detail_id], checked, eligible) if detail_id in selection.nodes else {}
        return rows, review_rows, projection.logical_bytes, len(projection.selected_ids), list(reversed(crumbs)), details, (selection.snapshot, selection.review())

    def _scanned(self, owner, task, snapshot):
        if self._closed or task != self._scan or owner != 'cleaner':
            return
        self._scan = None
        self._state = snapshot.outcome
        self._summary = f'{len(snapshot.nodes):,} entries • {snapshot.progress.skipped:,} skipped • {snapshot.progress.elapsed_seconds:.1f}s'
        self._notice = 'Use Recovery to enable reviewed file moves. Moving files does not free space.'
        if snapshot.progress.limit_reason:
            self._notice += ' ' + snapshot.progress.limit_reason
        if snapshot.progress.skip_counts:
            self._notice += ' Skipped: ' + ', '.join(f'{k}: {v}' for k, v in snapshot.progress.skip_counts)
        def initialize(cancel):
            self._selection = StorageSelection(snapshot)
            return self._view(None)
        self._submit('view', initialize)

    def _failed(self, owner, task, reason):
        if task == self._scan and owner == 'cleaner':
            self._scan = None
            self._state = 'FAILED'
            self._notice = 'Storage scan unavailable. No files were changed.'
            self.changed.emit()

    @Slot(str)
    def openDirectory(self, node_id):
        if self._selection is None or self.projectionBusy or self.busy:
            return
        node = self._selection.nodes.get(node_id)
        if node is None or node.kind != 'directory':
            return
        previous = self._directory
        if self._submit('view', lambda cancel: self._view(node_id)):
            self._history.append(previous)
            self._directory = node_id

    @Slot()
    def goBack(self):
        if self._history and not self.projectionBusy and not self.busy:
            directory = self._history.pop()
            if self._submit('view', lambda cancel: self._view(directory)):
                self._directory = directory

    @Slot(str)
    def inspectNode(self, node_id):
        if self._selection:
            directory = self._directory
            self._submit('view', lambda cancel: self._view(directory, node_id))

    @Slot(str, bool)
    def setChecked(self, node_id, checked):
        if self._selection is None:
            return
        directory = self._directory
        review = self._review_visible
        def change(cancel):
            self._selection.set_checked(node_id, checked)
            return self._view(directory, node_id, review=review)
        self._submit('review' if review else 'view', change)

    @Slot()
    def showReview(self):
        if self._selection and self._submit('review', lambda cancel: self._view(self._directory, review=True)):
            self._review_visible = True

    @Slot()
    def closeReview(self):
        self._review_visible = False
        self.changed.emit()

    @Slot()
    def openSelectedFolder(self):
        node_id = self._details.get('nodeId')
        if not self._selection or node_id not in self._selection.nodes:
            return
        node = self._selection.nodes[node_id]
        def validate(cancel):
            policy = self.policy_factory()
            current = node
            target = node.path if node.kind == 'directory' else node.path.parent
            root = node
            while root.parent_id:
                root = self._selection.nodes[root.parent_id]
            while current:
                info, reason = policy.inspect(current.path, root.path)
                if reason or info is None or (info.st_dev, info.st_ino) != current.identity:
                    raise ValueError('Path changed')
                current = self._selection.nodes.get(current.parent_id)
            return QUrl.fromLocalFile(str(target))
        self._submit('open', validate)

    def _projected(self, task, suite, kind, result):
        if self._closed or not self._projection or task != self._projection[0]:
            return
        self._projection = None
        if kind == 'drives':
            self._drives = [{'id': d.id, 'path': str(d.root), 'label': d.label, 'kind': d.kind,
                             'ready': d.ready, 'reason': d.reason, 'selected': d.ready and d.kind == 'fixed'} for d in result]
            self._folder = None
            self._summary = 'Ready fixed drives are selected. Removable drives are opt-in.'
        elif kind == 'open':
            if not self.opener(result):
                self._notice = 'Folder could not be opened.'
        else:
            rows, review_rows, self._selected_bytes, self._selected_count, self._breadcrumbs, self._details, export = result
            self._recovery_export = (*export, self._revision)
            self._model.replace(rows)
            if kind == 'review':
                self._review_model.replace(review_rows)
        self.changed.emit()

    def _projection_failed(self, task, suite, kind, reason):
        if self._projection and self._projection[0] == task:
            self._projection = None
            self._notice = 'This operation is unavailable or the item has changed.'
            self.changed.emit()

    def exportRecoveryReview(self):
        if self._closed or self.busy or self.projectionBusy or self._stale or not self._recovery_export:
            raise ValueError('A fresh settled storage review is required')
        return self._recovery_export

    def invalidateAfterRecovery(self):
        self._stale = True
        self._recovery_export = None
        self._revision += 1
        self._review_visible = False
        self._notice = 'Storage results are stale. Rescan before moving more files.'
        self.changed.emit()

    def shutdown(self):
        self._closed = True
        self.cancelScan()
        self.tasks.shutdown()
