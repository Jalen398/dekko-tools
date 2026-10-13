"""Subprocess crash points operate exclusively in this test's disposable tree."""
import os
import subprocess
import sys

import pytest

from dekko_tools.safety.windows_recovery import NativeRecoveryApi, WindowsRecoveryAdapter
from dekko_tools.safety.storage_policy import StoragePolicy
from dekko_tools.services.recovery_models import RecoveryRoot
from dekko_tools.services.recovery_journal import RecoveryJournal
from dekko_tools.services.recovery_service import RecoveryService

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows crash fixtures')

SCRIPT = '''
import os,sys
from pathlib import Path
from dekko_tools.safety.windows_recovery import NativeRecoveryApi,WindowsRecoveryAdapter
from dekko_tools.safety.storage_policy import StoragePolicy
from dekko_tools.services.recovery_models import RecoveryRoot,RecoveryCandidate
from dekko_tools.services.recovery_journal import RecoveryJournal
from dekko_tools.services.storage_models import StorageNode
base=Path(sys.argv[1]); point=sys.argv[2]
root=base/'objects'; root.mkdir()
source=base/'original.txt'; source.write_bytes(b'crash fixture content')
api=NativeRecoveryApi()
with api.opened(root,directory=True) as h: stamp=api.stamp(h)
registration=RecoveryRoot(root,stamp.volume_id,stamp.file_id)
adapter=WindowsRecoveryAdapter(registration,lambda:StoragePolicy(windows=True))
journal=RecoveryJournal(registration)
info=source.stat()
node=StorageNode('f',None,source,'file',(info.st_dev,info.st_ino),info.st_size,info.st_mtime_ns,True,'',True,1)
with adapter.hold_original(RecoveryCandidate(node,())) as guard:
    if point=='before-intent': os._exit(0)
    pending=journal.begin(guard.entry,'move'); guard.entry=pending
    if point=='after-intent': os._exit(0)
    guard.move_to_recovery()
    if point=='after-native': os._exit(0)
    journal.finish(pending.entry_id,pending.revision,'stored',guard.entry.stamp)
    os._exit(0)
'''


@pytest.mark.parametrize('point,state', [('before-intent', None), ('after-intent', 'restored'),
                                         ('after-native', 'stored'), ('after-result', 'stored')])
def test_crash_reconciliation_never_replays(tmp_path, point, state):
    subprocess.run([sys.executable, '-c', SCRIPT, str(tmp_path), point], check=True, timeout=20)
    api = NativeRecoveryApi()
    with api.opened(tmp_path / 'objects', directory=True) as h:
        stamp = api.stamp(h)
    root = RecoveryRoot(tmp_path / 'objects', stamp.volume_id, stamp.file_id)
    journal = RecoveryJournal(root)
    adapter = WindowsRecoveryAdapter(root, lambda: StoragePolicy(windows=True))
    service = RecoveryService(adapter, journal)
    try:
        entries = service.reconcile()
        if state is None:
            assert not entries
        else:
            assert entries[0].state == state
        source = tmp_path / 'original.txt'
        path = root.path / entries[0].payload_name if state == 'stored' else source
        assert path.read_bytes() == b'crash fixture content'
        assert source.exists() == (state != 'stored')
    finally:
        journal.close()

PURGE_SCRIPT = SCRIPT[:SCRIPT.index('    if point==\'after-native\'')] + '''
    entry=journal.finish(pending.entry_id,pending.revision,'stored',guard.entry.stamp)
journal.acknowledge(entry.entry_id,entry.revision)
entry=journal.entries()[0]
with adapter.hold_stored(entry) as guard:
    pending=journal.begin(entry,'purge'); guard.entry=pending
    if point=='purge-intent': os._exit(0)
    guard.purge()
    os._exit(0)
'''


@pytest.mark.parametrize('point,state', [('purge-intent', 'stored'), ('purge-disposition', 'uncertain')])
def test_interrupted_purge_never_infers_deleted(tmp_path, point, state):
    subprocess.run([sys.executable, '-c', PURGE_SCRIPT, str(tmp_path), point], check=True, timeout=20)
    api = NativeRecoveryApi()
    with api.opened(tmp_path / 'objects', directory=True) as handle:
        stamp = api.stamp(handle)
    root = RecoveryRoot(tmp_path / 'objects', stamp.volume_id, stamp.file_id)
    journal = RecoveryJournal(root)
    try:
        service = RecoveryService(WindowsRecoveryAdapter(root, lambda: StoragePolicy(windows=True)), journal)
        assert service.reconcile()[0].state == state
    finally:
        journal.close()
