"""All irreversible operations target generated pytest fixtures only."""
from dataclasses import replace
import os

import pytest

import test_recovery_handles as handles

setup = handles.setup

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows fixture purge')


def stored(setup):
    adapter, candidate, file = setup
    with adapter.hold_original(candidate) as guard:
        guard.move_to_recovery()
        entry = guard.entry
    return adapter, replace(entry, acknowledged=True), file


def test_purge_requires_acknowledged_stored_guard(setup):
    adapter, candidate, file = setup
    with adapter.hold_original(candidate) as guard:
        with pytest.raises(ValueError):
            guard.purge()
    assert file.exists()
    adapter, entry, _ = stored(setup)
    with adapter.hold_stored(replace(entry, acknowledged=False)) as guard:
        with pytest.raises(ValueError):
            guard.purge()
    assert (adapter.root.path / entry.payload_name).exists()


def test_purge_removes_only_exact_payload_after_handle_close(setup):
    adapter, entry, _ = stored(setup)
    sibling = adapter.root.path / 'unchecked.txt'
    sibling.write_bytes(b'keep this')
    with adapter.hold_stored(entry) as guard:
        guard.purge()
        with pytest.raises(ValueError):
            guard.purge()
    assert not (adapter.root.path / entry.payload_name).exists()
    assert sibling.read_bytes() == b'keep this'


def test_extra_hardlink_rejects_purge(setup):
    adapter, entry, _ = stored(setup)
    path = adapter.root.path / entry.payload_name
    os.link(path, path.with_suffix('.extra'))
    with pytest.raises(ValueError):
        with adapter.hold_stored(entry) as guard:
            guard.purge()
    assert path.exists()


def test_replaced_payload_is_not_purged(setup):
    adapter, entry, _ = stored(setup)
    path = adapter.root.path / entry.payload_name
    path.rename(path.with_suffix('.saved'))
    path.write_bytes(b'new occupant')
    with pytest.raises(ValueError):
        with adapter.hold_stored(entry) as guard:
            guard.purge()
    assert path.read_bytes() == b'new occupant'
