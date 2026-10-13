"""Packaged safety smoke check: accepts no paths and owns every fixture it changes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from .safety.recovery_root import register_recovery_root, RecoveryMutex
from .safety.storage_policy import StoragePolicy
from .safety.windows_recovery import WindowsRecoveryAdapter
from .services.recovery_journal import RecoveryJournal
from .services.recovery_service import RecoveryService
from .services.storage_models import StorageNode, StorageSnapshot, StorageReview, StorageProgress


def run_fixture_check():
    with TemporaryDirectory(prefix='Dekko-owned-recovery-check-') as temporary:
        base = Path(temporary).resolve()
        root = register_recovery_root(base / 'private')
        source = base / 'original.txt'
        unchecked = base / 'unchecked.txt'
        payload = b'Dekko generated fixture; never user data.'
        source.write_bytes(payload)
        unchecked.write_bytes(b'keep')
        info = source.stat()
        node = StorageNode('f', None, source, 'file', (info.st_dev, info.st_ino), info.st_size,
                           info.st_mtime_ns, True, '', True, 1)
        snapshot = StorageSnapshot('fixture', ('f',), (node,), (), StorageProgress('fixture'), 'COMPLETE')
        review = StorageReview('fixture', ('f',), info.st_size, 0, 0)
        adapter = WindowsRecoveryAdapter(root, lambda: StoragePolicy(windows=True))
        with RecoveryMutex(root):
            journal = RecoveryJournal(root)
            try:
                service = RecoveryService(adapter, journal)
                intent = service.prepare_move(snapshot, review, 1)
                cancelled = Event()
                cancelled.set()
                assert service.execute(intent, cancelled, lambda p: None)[0].status == 'not-started'
                result = service.execute(service.prepare_move(snapshot, review, 2), Event(), lambda p: None)
                assert result[0].status == 'moved'
                entry = journal.entries()[0]
            finally:
                journal.close()
            # Reopen all journal/service state as on application restart.
            assert register_recovery_root(base / 'private') == root
            journal = RecoveryJournal(root)
            try:
                service = RecoveryService(adapter, journal)
                assert service.reconcile()[0].state == 'stored'
                source.write_bytes(b'occupied')
                intent = service.prepare_entries('restore', (entry.entry_id,), 3)
                assert service.execute(intent, Event(), lambda p: None)[0].status == 'uncertain'
                assert source.read_bytes() == b'occupied'
                source.unlink()  # Only this check's known generated collision fixture.
                entry = service.reconcile()[0]
                assert entry.state == 'stored'
                result = service.execute(service.prepare_entries('restore', (entry.entry_id,), 4), Event(), lambda p: None)
                assert result[0].status == 'restored'
                assert source.read_bytes() == payload and source.stat().st_ino == info.st_ino
                journal.acknowledge(journal.entries()[0].entry_id, journal.entries()[0].revision)
                result = service.execute(service.prepare_move(snapshot, review, 5), Event(), lambda p: None)
                assert result[0].status == 'moved'
                entry = journal.entries()[0]
                journal.acknowledge(entry.entry_id, entry.revision)
                result = service.execute(service.prepare_entries('purge', (entry.entry_id,), 6), Event(), lambda p: None)
                assert result[0].status == 'deleted'
                assert not source.exists() and not (root.path / entry.payload_name).exists()
                assert unchecked.read_bytes() == b'keep'
            finally:
                journal.close()
        _partial_cancel_and_shutdown(base, root)
    return 0


def _partial_cancel_and_shutdown(base, root):
    from contextlib import contextmanager
    from PySide6.QtCore import QCoreApplication
    from .core.recovery_worker import RecoveryWorker
    app = QCoreApplication.instance() or QCoreApplication([])
    assert app is not None

    def selection(paths):
        nodes = []
        for index, path in enumerate(paths):
            info = path.stat()
            nodes.append(StorageNode(str(index), None, path, 'file', (info.st_dev, info.st_ino),
                                     info.st_size, info.st_mtime_ns, True, '', True, 1))
        ids = tuple(n.id for n in nodes)
        return (StorageSnapshot('extra-fixture', ids, tuple(nodes), (), StorageProgress('fixture'), 'COMPLETE'),
                StorageReview('extra-fixture', ids, sum(n.logical_bytes for n in nodes), 0, 0))

    first, second = base / 'partial-first.txt', base / 'partial-second.txt'
    for path in (first, second):
        path.write_bytes(b'generated partial cancel fixture')
    journal = RecoveryJournal(root)
    try:
        adapter = WindowsRecoveryAdapter(root, lambda: StoragePolicy(windows=True))
        service = RecoveryService(adapter, journal)
        cancel = Event()
        intent = service.prepare_move(*selection((first, second)), 10)
        result = service.execute(intent, cancel, lambda progress: cancel.set())
        assert [item.status for item in result] == ['moved', 'not-started']
        assert not first.exists() and second.read_bytes() == b'generated partial cancel fixture'
    finally:
        journal.close()

    closing = base / 'shutdown-fixture.txt'
    closing.write_bytes(b'generated close during purge fixture')
    snapshot, review = selection((closing,))
    entered, release = Event(), Event()
    @contextmanager
    def factory():
        owned = RecoveryJournal(root)
        try:
            yield RecoveryService(WindowsRecoveryAdapter(root, lambda: StoragePolicy(windows=True)), owned)
        finally:
            owned.close()
    def operation(service, cancel, emit):
        result = service.execute(service.prepare_move(snapshot, review, 11), cancel, emit)
        assert result[0].status == 'moved'
        entry = next(e for e in service.journal.entries() if e.original == closing)
        service.journal.acknowledge(entry.entry_id, entry.revision)
        intent = service.prepare_entries('purge', (entry.entry_id,), 12)
        native = service.adapter.api.set_info
        def delayed(*args):
            result = native(*args)
            entered.set()
            if not release.wait(20):
                raise RuntimeError('Fixture release timeout')
            return result
        service.adapter.api.set_info = delayed
        return service.execute(intent, cancel, emit)
    worker = RecoveryWorker(factory)
    try:
        worker.submit(operation)
        assert entered.wait(20)
        assert not worker.request_close()
    finally:
        release.set()
        worker.shutdown()
    assert not worker.thread.is_alive() and not closing.exists()
    journal = RecoveryJournal(root)
    try:
        entry = next(e for e in journal.entries() if e.original == closing)
        assert entry.state == 'deleted'  # Durable despite no Qt terminal delivery.
        assert second.read_bytes() == b'generated partial cancel fixture'
    finally:
        journal.close()
