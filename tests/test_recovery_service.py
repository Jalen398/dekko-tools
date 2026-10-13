from contextlib import contextmanager
from dataclasses import replace
from threading import Event

import pytest

from dekko_tools.services.recovery_service import RecoveryService
from dekko_tools.services.recovery_journal import RecoveryJournal
from dekko_tools.services.recovery_models import RecoveryOutcome
from dekko_tools.services.storage_models import StorageNode, StorageSnapshot, StorageReview, StorageProgress
from test_recovery_journal import entry_at


class Adapter:
    def __init__(self, entry):
        self.root, self.entry = entry.root, entry
        self.calls = []
        self.presence = (False, True)

    @contextmanager
    def hold_original(self, candidate):
        yield self.guard()

    @contextmanager
    def hold_stored(self, entry):
        self.entry = entry
        yield self.guard()

    def guard(self):
        adapter = self
        class Guard:
            entry = adapter.entry
            def move_to_recovery(self):
                adapter.calls.append('move')
                self.entry = replace(self.entry, state='stored')
                return RecoveryOutcome(self.entry.entry_id, 'moved', '', self.entry.stamp.size)
            def restore(self):
                adapter.calls.append('restore')
                return RecoveryOutcome(self.entry.entry_id, 'restored', '', self.entry.stamp.size)
        return Guard()

    def observe(self, entry):
        return self.presence


@pytest.fixture
def setup(tmp_path):
    entry = entry_at(tmp_path)
    adapter = Adapter(entry)
    journal = RecoveryJournal(entry.root)
    service = RecoveryService(adapter, journal)
    node = StorageNode('f', None, entry.original, 'file', (1, 2), 3, 4, True, '', True, 1)
    snapshot = StorageSnapshot('g', ('f',), (node,), (), StorageProgress('s'), 'COMPLETE')
    review = StorageReview('g', ('f',), 3, 0, 0)
    yield service, adapter, journal, snapshot, review
    journal.close()


def test_move_is_journaled_and_token_is_one_use(setup):
    service, adapter, journal, snapshot, review = setup
    intent = service.prepare_move(snapshot, review, 1)
    assert not adapter.calls and not journal.entries()
    assert service.execute(intent, Event(), lambda p: None)[0].status == 'moved'
    assert journal.entries()[0].state == 'stored'
    with pytest.raises(ValueError):
        service.execute(intent, Event(), lambda p: None)
    assert adapter.calls == ['move']


def test_invalidated_confirmation_cannot_execute(setup):
    service, adapter, _, snapshot, review = setup
    intent = service.prepare_move(snapshot, review, 1)
    service.invalidate()
    with pytest.raises(ValueError):
        service.execute(intent, Event(), lambda p: None)
    assert not adapter.calls


@pytest.mark.parametrize('change', ['generation', 'unknown', 'directory', 'protected', 'duplicate'])
def test_invalid_review_is_rejected(setup, change):
    service, adapter, _, snapshot, review = setup
    if change == 'generation':
        review = replace(review, generation='old')
    elif change == 'unknown':
        review = replace(review, file_ids=('missing',))
    elif change == 'duplicate':
        review = replace(review, file_ids=('f', 'f'))
    else:
        node = replace(snapshot.nodes[0], kind='directory') if change == 'directory' else replace(snapshot.nodes[0], eligible=False)
        snapshot = replace(snapshot, nodes=(node,))
    with pytest.raises(ValueError):
        service.prepare_move(snapshot, review, 1)
    assert not adapter.calls


def test_cancel_does_not_begin_journal_or_mutate(setup):
    service, adapter, journal, snapshot, review = setup
    intent = service.prepare_move(snapshot, review, 1)
    cancel = Event()
    cancel.set()
    assert service.execute(intent, cancel, lambda p: None)[0].status == 'not-started'
    assert not adapter.calls and not journal.entries()


def test_failed_begin_cannot_mutate(setup, monkeypatch):
    service, adapter, journal, snapshot, review = setup
    intent = service.prepare_move(snapshot, review, 1)
    def fail(*args):
        raise OSError('disk full')
    monkeypatch.setattr(journal, 'begin', fail)
    assert service.execute(intent, Event(), lambda p: None)[0].status == 'failed'
    assert not adapter.calls


def test_failed_result_commit_keeps_pending_intent(setup, monkeypatch):
    service, adapter, journal, snapshot, review = setup
    intent = service.prepare_move(snapshot, review, 1)
    def fail(*args, **kwargs):
        raise OSError('disk full')
    monkeypatch.setattr(journal, 'finish', fail)
    assert service.execute(intent, Event(), lambda p: None)[0].status == 'uncertain'
    assert journal.entries()[0].state == 'preparing-move'
    assert adapter.calls == ['move']


@pytest.mark.parametrize('presence,state', [((False, True), 'stored'), ((True, False), 'restored'), ((True, True), 'uncertain'), ((False, False), 'uncertain')])
def test_reconcile_never_replays_native_action(setup, presence, state):
    service, adapter, journal, _, _ = setup
    journal.begin(adapter.entry, 'move')
    adapter.presence = presence
    assert service.reconcile()[0].state == state
    assert not adapter.calls


def test_stale_stored_revision_cannot_restore(setup):
    service, adapter, journal, snapshot, review = setup
    service.execute(service.prepare_move(snapshot, review, 1), Event(), lambda p: None)
    entry = journal.entries()[0]
    intent = service.prepare_entries('restore', (entry.entry_id,), 2)
    journal.acknowledge(entry.entry_id, entry.revision)
    outcomes = service.execute(intent, Event(), lambda p: None)
    assert outcomes[0].status == 'failed'
    assert adapter.calls == ['move']


def test_purge_unavailable(setup):
    with pytest.raises(ValueError):
        setup[0].prepare_entries('purge', (), 1)


def test_interrupted_purge_missing_payload_is_uncertain(setup):
    service, adapter, journal, _, _ = setup
    pending = journal.begin(adapter.entry, 'move')
    stored = journal.finish(pending.entry_id, pending.revision, 'stored')
    journal.acknowledge(stored.entry_id, stored.revision)
    journal.begin(journal.entries()[0], 'purge')
    adapter.presence = (False, False)
    assert service.reconcile()[0].state == 'uncertain'
    assert not adapter.calls


def test_purge_requires_prior_result_acknowledgment(setup):
    service, adapter, journal, snapshot, review = setup
    service.execute(service.prepare_move(snapshot, review, 1), Event(), lambda p: None)
    entry = journal.entries()[0]
    with pytest.raises(ValueError):
        service.prepare_entries('purge', (entry.entry_id,), 2)
    journal.acknowledge(entry.entry_id, entry.revision)
    intent = service.prepare_entries('purge', (entry.entry_id,), 3)
    assert intent.action == 'purge'


def test_restore_result_commit_failure_retains_action_across_restart(setup, monkeypatch):
    service, adapter, journal, snapshot, review = setup
    service.execute(service.prepare_move(snapshot, review, 1), Event(), lambda p: None)
    entry = journal.entries()[0]
    intent = service.prepare_entries('restore', (entry.entry_id,), 2)
    finish = journal.finish
    def fail_once(key, revision, state, stamp=None):
        if state == 'restored':
            raise OSError('transient disk full')
        return finish(key, revision, state, stamp)
    monkeypatch.setattr(journal, 'finish', fail_once)
    assert service.execute(intent, Event(), lambda p: None)[0].status == 'uncertain'
    monkeypatch.setattr(journal, 'finish', finish)
    adapter.presence = (True, False)
    reopened = RecoveryJournal(adapter.root)
    try:
        recovered = RecoveryService(adapter, reopened).reconcile()
        assert recovered[0].state == 'restored'
    finally:
        reopened.close()


def test_transient_observation_failure_does_not_lose_restore_action(setup):
    service, adapter, journal, snapshot, review = setup
    service.execute(service.prepare_move(snapshot, review, 1), Event(), lambda p: None)
    entry = journal.entries()[0]
    journal.begin(entry, 'restore')
    adapter.presence = (None, None)
    assert service.reconcile()[0].state == 'uncertain'
    adapter.presence = (True, False)
    assert service.reconcile()[0].state == 'restored'


def test_uncertain_purge_cannot_be_reclassified_as_restored(setup):
    service, adapter, journal, _, _ = setup
    pending = journal.begin(adapter.entry, 'move')
    stored = journal.finish(pending.entry_id, pending.revision, 'stored')
    journal.acknowledge(stored.entry_id, stored.revision)
    journal.begin(journal.entries()[0], 'purge')
    adapter.presence = (None, None)
    assert service.reconcile()[0].state == 'uncertain'
    adapter.presence = (True, False)
    assert service.reconcile()[0].state == 'uncertain'


def test_preparation_skips_keep_original_location(setup, monkeypatch):
    from contextlib import contextmanager
    service, adapter, _, snapshot, review = setup
    @contextmanager
    def unavailable(candidate):
        raise ValueError('Locked fixture')
        yield
    monkeypatch.setattr(adapter, 'hold_original', unavailable)
    intent = service.prepare_move(snapshot, review, 1)
    assert not intent.entries
    assert intent.skipped[0].original == snapshot.nodes[0].path
    assert intent.skipped[0].reason
    outcomes = service.execute(intent, Event(), lambda p: None)
    assert outcomes == intent.skipped
