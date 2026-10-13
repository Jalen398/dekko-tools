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


def test_service_move_acknowledge_purge_roundtrip(setup):
    from threading import Event
    from dekko_tools.services.recovery_journal import RecoveryJournal
    from dekko_tools.services.recovery_service import RecoveryService
    from dekko_tools.services.storage_models import StorageSnapshot, StorageReview, StorageProgress
    adapter, candidate, file = setup
    journal = RecoveryJournal(adapter.root)
    service = RecoveryService(adapter, journal)
    node = candidate.node
    snapshot = StorageSnapshot('g', (node.id,), (node,), (), StorageProgress('s'), 'COMPLETE')
    review = StorageReview('g', (node.id,), node.logical_bytes, 0, 0)
    try:
        result = service.execute(service.prepare_move(snapshot, review, 1), Event(), lambda p: None)
        assert result[0].status == 'moved'
        entry = journal.entries()[0]
        journal.acknowledge(entry.entry_id, entry.revision)
        intent = service.prepare_entries('purge', (entry.entry_id,), 2)
        result = service.execute(intent, Event(), lambda p: None)
        assert result[0].status == 'deleted'
        assert journal.entries()[0].state == 'deleted'
        assert not file.exists() and not (adapter.root.path / entry.payload_name).exists()
    finally:
        journal.close()


def test_packaged_fixture_entrypoint(qapp):
    from dekko_tools.recovery_fixture_check import run_fixture_check
    assert run_fixture_check() == 0


def test_retained_reader_keeps_deletion_uncertain_until_closed(setup):
    from threading import Event
    from dekko_tools.services.recovery_journal import RecoveryJournal
    from dekko_tools.services.recovery_service import RecoveryService
    adapter, candidate, _ = setup
    journal = RecoveryJournal(adapter.root)
    with adapter.hold_original(candidate) as guard:
        pending = journal.begin(guard.entry, 'move')
        guard.entry = pending
        guard.move_to_recovery()
        entry = journal.finish(pending.entry_id, pending.revision, 'stored', guard.entry.stamp)
    journal.acknowledge(entry.entry_id, entry.revision)
    service = RecoveryService(adapter, journal)
    payload = adapter.root.path / entry.payload_name
    reader = adapter.api.create(str(payload), 0x80000000, 7, None, 3, 0, None)
    assert reader != adapter.api.c.c_void_p(-1).value
    try:
        result = service.execute(service.prepare_entries('purge', (entry.entry_id,), 1), Event(), lambda p: None)
        assert result[0].status == 'uncertain'
        assert journal.entries()[0].state == 'uncertain'
    finally:
        adapter.api.close(reader)
    try:
        assert not payload.exists()
        assert service.reconcile()[0].state == 'uncertain'
    finally:
        journal.close()
