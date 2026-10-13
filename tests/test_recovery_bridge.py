from threading import Event
from contextlib import contextmanager
from dekko_tools.services.recovery_journal import RecoveryJournal
from dekko_tools.services.recovery_service import RecoveryService

from dekko_tools.bridge.recovery import RecoveryBridge
from dekko_tools.core.file_scan_coordinator import FileScanCoordinator
from dekko_tools.core.recovery_worker import RecoveryWorker
from test_recovery_service import setup  # noqa: F401


def worker_for(service):
    @contextmanager
    def factory():
        journal = RecoveryJournal(service.adapter.root)
        try:
            yield RecoveryService(service.adapter, journal)
        finally:
            journal.close()
    return RecoveryWorker(factory)


class Storage:
    def __init__(self, snapshot, review):
        self.export = snapshot, review, 1
        self.stale = False
    def exportRecoveryReview(self):
        return self.export
    def invalidateAfterRecovery(self):
        self.stale = True


def test_confirmation_holds_reservation_and_cancel_releases(qtbot, setup):  # noqa: F811
    service, adapter, _, snapshot, review = setup
    coordinator = FileScanCoordinator()
    bridge = RecoveryBridge(Storage(snapshot, review), coordinator, worker_for(service))
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: bridge.state == 'READY')
        bridge.prepareMove()
        qtbot.waitUntil(lambda: bridge.state == 'CONFIRM')
        assert coordinator.busy and bridge.confirmationModel.rowCount() == 1
        assert not adapter.calls
        bridge.cancel()
        qtbot.waitUntil(lambda: not coordinator.busy)
        bridge.confirm()
        assert not adapter.calls
    finally:
        bridge.shutdown()
        coordinator.shutdown()


def test_changed_review_cannot_be_confirmed(qtbot, setup):  # noqa: F811
    service, adapter, _, snapshot, review = setup
    storage = Storage(snapshot, review)
    coordinator = FileScanCoordinator()
    bridge = RecoveryBridge(storage, coordinator, worker_for(service))
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: bridge.state == 'READY')
        bridge.prepareMove()
        qtbot.waitUntil(lambda: bridge.state == 'CONFIRM')
        storage.export = snapshot, review, 2
        bridge.confirm()
        qtbot.waitUntil(lambda: not coordinator.busy)
        assert not adapter.calls
    finally:
        bridge.shutdown()
        coordinator.shutdown()


def test_stored_rows_start_unchecked_and_search_preserves_selection(qtbot, setup):  # noqa: F811
    service, _, journal, snapshot, review = setup
    service.execute(service.prepare_move(snapshot, review, 1), Event(), lambda p: None)
    coordinator = FileScanCoordinator()
    bridge = RecoveryBridge(Storage(snapshot, review), coordinator, worker_for(service))
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: bridge.state == 'READY')
        assert bridge.selectedCount == 0
        entry = journal.entries()[0]
        bridge.setChecked(entry.entry_id, True)
        assert bridge.selectedCount == 1
        bridge.setSearch('no-match')
        assert bridge.model.rowCount() == 0 and bridge.selectedCount == 1
        bridge.setSearch('')
        assert bridge.model.rows[0]['checked']
    finally:
        bridge.shutdown()
        coordinator.shutdown()


def test_purge_confirmation_requires_fresh_checkbox(qtbot, setup):  # noqa: F811
    service, adapter, journal, snapshot, review = setup
    service.execute(service.prepare_move(snapshot, review, 1), Event(), lambda p: None)
    entry = journal.entries()[0]
    journal.acknowledge(entry.entry_id, entry.revision)
    coordinator = FileScanCoordinator()
    bridge = RecoveryBridge(Storage(snapshot, review), coordinator, worker_for(service))
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: bridge.state == 'READY')
        bridge.setChecked(entry.entry_id, True)
        bridge.preparePurge()
        qtbot.waitUntil(lambda: bridge.state == 'CONFIRM')
        bridge.confirm()
        assert bridge.state == 'CONFIRM' and adapter.calls == ['move']
        bridge.setPurgeAcknowledged(True)
        assert bridge.purgeAcknowledged
        bridge.cancel()
        qtbot.waitUntil(lambda: bridge.state == 'READY')
        bridge.preparePurge()
        qtbot.waitUntil(lambda: bridge.state == 'CONFIRM')
        assert not bridge.purgeAcknowledged
    finally:
        bridge.shutdown()
        coordinator.shutdown()


def test_other_recovery_block_is_not_cleared_by_refresh(qtbot, setup):  # noqa: F811
    service, _, _, snapshot, review = setup
    coordinator = FileScanCoordinator()
    coordinator.set_recovery_block('apps', True)
    bridge = RecoveryBridge(Storage(snapshot, review), coordinator, worker_for(service))
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: bridge.state == 'READY')
        assert coordinator.mutations_blocked and not bridge.canMove
    finally:
        bridge.shutdown()
        coordinator.shutdown()


def test_results_retain_each_path_status_and_reason(qtbot, setup, monkeypatch):  # noqa: F811
    service, adapter, _, snapshot, review = setup
    from dekko_tools.services.recovery_models import RecoveryOutcome
    coordinator = FileScanCoordinator()
    bridge = RecoveryBridge(Storage(snapshot, review), coordinator, worker_for(service))
    try:
        bridge._job = ('task', 'execute')
        outcome = RecoveryOutcome('f', 'failed', 'File changed', 0, original=snapshot.nodes[0].path)
        bridge._finished('task', ((outcome,), ()))
        assert bridge.resultModel.rows[0]['path'] == str(snapshot.nodes[0].path)
        assert bridge.resultModel.rows[0]['status'] == 'failed'
        assert bridge.resultModel.rows[0]['reason'] == 'File changed'
    finally:
        bridge.shutdown()
        coordinator.shutdown()


def test_final_deleted_bytes_do_not_depend_on_progress_signal(qtbot, setup):  # noqa: F811
    from dekko_tools.services.recovery_models import RecoveryOutcome
    service, _, _, snapshot, review = setup
    coordinator = FileScanCoordinator()
    bridge = RecoveryBridge(Storage(snapshot, review), coordinator, worker_for(service))
    try:
        bridge._job = ('task', 'execute')
        results = tuple(RecoveryOutcome(str(i), status, reason, size, snapshot.nodes[0].path)
                        for i, (status, reason, size) in enumerate((('deleted', '', 2048),
                            ('failed', 'Changed file', 0), ('not-started', 'Cancelled', 0))))
        bridge._finished('task', (results, ()))
        assert bridge.resultModel.rowCount() == 3
        assert 'Logical bytes deleted: 2.00 KiB' in bridge.notice
        assert bridge.resultModel.rows[1]['reason'] == 'Changed file'
        assert bridge.resultModel.rows[2]['status'] == 'not-started'
    finally:
        bridge.shutdown()
        coordinator.shutdown()
