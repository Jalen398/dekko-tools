"""Windows-only session; lifetime is entirely owned by RecoveryWorker."""
from contextlib import ExitStack, contextmanager

from ..safety.recovery_root import open_recovery_root, RecoveryMutex, SecurityApi
from ..safety.windows_recovery import WindowsRecoveryAdapter
from .recovery_journal import RecoveryJournal
from .recovery_service import RecoveryService


@contextmanager
def recovery_session(policy_factory):
    root = open_recovery_root()
    with RecoveryMutex(root), ExitStack() as guards:
        security = SecurityApi()
        adapter = WindowsRecoveryAdapter(root, policy_factory)
        adapter.validate_root = lambda: (security.verify(root.path.parent), security.verify(root.path))
        adapter._root_guard(guards)
        security.verify(root.path.parent)
        security.verify(root.path)
        journal_path = root.path.parent / 'journal.sqlite3'
        if not journal_path.exists() and any(root.path.iterdir()):
            raise ValueError('Recovery contents have no journal')
        for name in ('journal.sqlite3', 'journal.sqlite3-journal', 'journal.sqlite3-wal', 'journal.sqlite3-shm'):
            path = root.path.parent / name
            if path.exists() or path.is_symlink():
                with security.api.opened(path) as handle:
                    if security.api.stamp(handle).links != 1:
                        raise ValueError('Journal has additional links')
        journal = RecoveryJournal(root)
        try:
            yield RecoveryService(adapter, journal)
        finally:
            journal.close()
