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
    return 0
