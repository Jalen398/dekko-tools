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


def test_competing_process_cannot_replace_guarded_paths(setup):
    import subprocess
    import sys
    adapter, candidate, file = setup
    script = '''
import pathlib,sys
p=pathlib.Path(sys.argv[1])
try:
    p.rename(p.with_name(p.name+'-renamed'))
except OSError as e:
    print(e.winerror)
else:
    raise SystemExit('unexpected rename')
'''
    with adapter.hold_original(candidate):
        for path in (file, file.parent):
            result = subprocess.run([sys.executable, '-c', script, str(path)],
                                    check=True, capture_output=True, text=True, timeout=15)
            assert int(result.stdout) in (5, 32)


def test_writable_mapping_is_rejected(setup):
    import mmap
    adapter, candidate, file = setup
    with file.open('r+b') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_WRITE):
        with pytest.raises(OSError):
            with adapter.hold_original(candidate):
                pass


def test_protected_file_is_rejected(setup):
    adapter, candidate, file = setup
    adapter.policy_factory = lambda: StoragePolicy(protected=(file.parent,), windows=True)
    with pytest.raises(ValueError):
        with adapter.hold_original(candidate):
            pass
    assert file.exists()


def test_reparse_source_is_rejected(setup):
    adapter, candidate, file = setup
    target = file.with_suffix('.target')
    file.rename(target)
    try:
        file.symlink_to(target)
    except OSError:
        pytest.skip('Host cannot create symbolic links')
    with pytest.raises((ValueError, OSError)):
        with adapter.hold_original(candidate):
            pass
    assert target.read_bytes() == b'restore this exact payload'


def test_unicode_name_roundtrip(setup):
    adapter, candidate, file = setup
    other = file.with_name('caf\u00e9-\u6587\u4ef6.txt')
    file.rename(other)
    candidate = replace(candidate, node=replace(candidate.node, path=other))
    with adapter.hold_original(candidate) as guard:
        guard.move_to_recovery()
        entry = guard.entry
    with adapter.hold_stored(entry) as guard:
        guard.restore()
    assert other.read_bytes() == b'restore this exact payload'


def test_unsupported_volume_identity_is_rejected(setup):
    adapter, candidate, file = setup
    adapter.root = replace(adapter.root, volume_id='not-this-volume')
    with pytest.raises(ValueError):
        with adapter.hold_original(candidate):
            pass
    assert file.exists()


def test_native_identity_matches_python_scan_identity(setup):
    adapter, candidate, file = setup
    for path, directory in ((file, False), (file.parent, True)):
        before = path.stat()
        with adapter.api.opened(path, directory=directory) as h:
            stamp = adapter.api.stamp(h)
        assert (int(stamp.volume_id), stamp.file_id) == (before.st_dev, before.st_ino)


def test_mapping_surviving_original_handle_close_is_rejected(setup):
    import mmap
    adapter, candidate, file = setup
    stream = file.open('r+b')
    mapping = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_WRITE)
    stream.close()
    try:
        with pytest.raises(OSError):
            with adapter.hold_original(candidate) as guard:
                guard.move_to_recovery()
        assert file.exists()
    finally:
        mapping.close()


def test_long_path_roundtrip(setup):
    adapter, candidate, file = setup
    directory = file.parent
    for i in range(5):
        directory = directory / (str(i) + 'a' * 50)
    directory.mkdir(parents=True)
    other = directory / file.name
    file.rename(other)
    candidate = replace(candidate, node=replace(candidate.node, path=other))
    with adapter.hold_original(candidate) as guard:
        guard.move_to_recovery()
        entry = guard.entry
    with adapter.hold_stored(entry) as guard:
        guard.restore()
    assert other.read_bytes() == b'restore this exact payload'


def test_restore_changed_parent_preserves_payload(setup):
    adapter, candidate, file = setup
    with adapter.hold_original(candidate) as guard:
        guard.move_to_recovery()
        entry = guard.entry
    file.parent.rename(file.parent.with_name('old-parent'))
    file.parent.mkdir()
    with adapter.hold_stored(entry) as guard:
        with pytest.raises(ValueError, match='parent changed'):
            guard.restore()
    assert (adapter.root.path / entry.payload_name).read_bytes() == b'restore this exact payload'
    assert not file.exists()


def test_observation_classifies_missing_and_changed_without_mutating(setup):
    adapter, candidate, file = setup
    with adapter.hold_original(candidate) as guard:
        entry = guard.entry
    assert adapter.observe(entry) == (True, False)
    with adapter.hold_original(candidate) as guard:
        guard.entry = entry
        guard.move_to_recovery()
        entry = guard.entry
    assert adapter.observe(entry) == (False, True)
    file.write_bytes(b'new occupant')
    assert adapter.observe(entry) == (None, True)
    assert file.read_bytes() == b'new occupant'
