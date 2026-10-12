"""Native adapter tests operate only on pytest-owned disposable fixtures."""
import os
from dataclasses import replace

import pytest

from dekko_tools.safety.storage_policy import StoragePolicy
from dekko_tools.safety.windows_recovery import WindowsRecoveryAdapter, NativeRecoveryApi
from dekko_tools.services.recovery_models import RecoveryCandidate, RecoveryRoot
from dekko_tools.services.storage_models import StorageNode

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows handle mutations')


@pytest.fixture
def setup(tmp_path):
    original = tmp_path / 'source'
    original.mkdir()
    payloads = tmp_path / 'payloads'
    payloads.mkdir()
    file = original / 'sample.txt'
    file.write_bytes(b'restore this exact payload')
    api = NativeRecoveryApi()
    with api.opened(payloads, directory=True) as h:
        stamp = api.stamp(h)
    root = RecoveryRoot(payloads, stamp.volume_id, stamp.file_id)
    adapter = WindowsRecoveryAdapter(root, lambda: StoragePolicy(windows=True))
    info = file.stat()
    node = StorageNode('file', None, file, 'file', (info.st_dev, info.st_ino),
                       info.st_size, info.st_mtime_ns, True, '', True, 1)
    return adapter, RecoveryCandidate(node, ()), file


def test_move_restore_preserves_identity_and_payload(setup):
    adapter, candidate, file = setup
    before = file.stat().st_ino
    with adapter.hold_original(candidate) as guard:
        assert guard.move_to_recovery().status == 'moved'
        entry = guard.entry
    assert not file.exists()
    payload = adapter.root.path / entry.payload_name
    assert payload.stat().st_ino == before
    with adapter.hold_stored(entry) as guard:
        assert guard.restore().status == 'restored'
    assert file.read_bytes() == b'restore this exact payload'
    assert file.stat().st_ino == before
    assert not payload.exists()


def test_collision_never_overwrites(setup):
    adapter, candidate, file = setup
    with adapter.hold_original(candidate) as guard:
        guard.move_to_recovery()
        entry = guard.entry
    file.write_bytes(b'new occupant')
    with adapter.hold_stored(entry) as guard:
        with pytest.raises(OSError):
            guard.restore()
    assert file.read_bytes() == b'new occupant'
    assert (adapter.root.path / entry.payload_name).exists()


def test_competing_rename_and_write_are_blocked(setup):
    adapter, candidate, file = setup
    with adapter.hold_original(candidate):
        with pytest.raises(OSError):
            file.rename(file.with_suffix('.changed'))
        with pytest.raises(OSError):
            file.write_bytes(b'changed')


def test_ancestor_replacement_is_blocked(setup):
    adapter, candidate, file = setup
    with adapter.hold_original(candidate):
        with pytest.raises(OSError):
            file.parent.rename(file.parent.with_name('other'))


def test_modified_or_unregistered_payload_is_rejected(setup):
    adapter, candidate, file = setup
    with adapter.hold_original(candidate) as guard:
        guard.move_to_recovery()
        entry = guard.entry
    (adapter.root.path / entry.payload_name).write_bytes(b'modified')
    with pytest.raises(ValueError):
        with adapter.hold_stored(entry):
            pass
    with pytest.raises(ValueError):
        replace(entry, payload_name='../outside')


def test_hard_link_and_stale_file_are_rejected(setup):
    adapter, candidate, file = setup
    os.link(file, file.with_suffix('.link'))
    with pytest.raises(ValueError):
        with adapter.hold_original(candidate):
            pass


def test_changed_scan_metadata_is_rejected(setup):
    adapter, candidate, file = setup
    file.write_bytes(b'changed size')
    with pytest.raises(ValueError):
        with adapter.hold_original(candidate):
            pass
