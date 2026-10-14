from dataclasses import replace
from uuid import uuid4

import pytest

from dekko_tools.services.recovery_models import FileStamp, RecoveryRoot, RecoveryEntry
from dekko_tools.services.recovery_journal import RecoveryJournal


def entry_at(tmp_path):
    root = tmp_path / 'objects'
    root.mkdir(exist_ok=True)
    key = uuid4().hex
    return RecoveryEntry(key, tmp_path / 'original.txt', ((str(tmp_path), '1', 1),),
                         key + '.payload', FileStamp('1', 2, 3, 4, 5, 1),
                         RecoveryRoot(root, '1', 10), '2026-10-12T00:00:00+00:00', 'preparing-move', 0)


def test_intent_survives_reopen(tmp_path):
    entry = entry_at(tmp_path)
    journal = RecoveryJournal(entry.root)
    pending = journal.begin(entry, 'move')
    journal.close()
    journal = RecoveryJournal(entry.root)
    assert journal.entries() == (pending,)
    assert pending.state == 'preparing-move'
    journal.close()


def test_revision_and_acknowledgment(tmp_path):
    entry = entry_at(tmp_path)
    journal = RecoveryJournal(entry.root)
    pending = journal.begin(entry, 'move')
    stored = journal.finish(entry.entry_id, pending.revision, 'stored')
    with pytest.raises(ValueError):
        journal.finish(entry.entry_id, pending.revision, 'deleted')
    journal.acknowledge(stored.entry_id, stored.revision)
    acknowledged = journal.entries()[0]
    assert acknowledged.acknowledged and acknowledged.revision > stored.revision
    with pytest.raises(ValueError):
        journal.begin(stored, 'restore')
    current = journal.begin(acknowledged, 'restore')
    restored = journal.finish(current.entry_id, current.revision, 'restored')
    journal.acknowledge(restored.entry_id, restored.revision)
    assert journal.entries() == ()
    journal.close()


def test_corrupt_database_is_not_replaced(tmp_path):
    entry = entry_at(tmp_path)
    db = entry.root.path.parent / 'journal.sqlite3'
    db.write_bytes(b'not a SQLite journal')
    with pytest.raises(Exception):
        RecoveryJournal(entry.root)
    assert db.read_bytes() == b'not a SQLite journal'


def test_unknown_and_uncertain_entries_cannot_be_purged(tmp_path):
    entry = entry_at(tmp_path)
    journal = RecoveryJournal(entry.root)
    with pytest.raises(ValueError):
        journal.begin(entry, 'purge')
    pending = journal.begin(entry, 'move')
    uncertain = journal.finish(entry.entry_id, pending.revision, 'uncertain')
    journal.acknowledge(uncertain.entry_id, uncertain.revision)
    assert journal.entries()[0].state == 'uncertain'
    with pytest.raises(ValueError):
        journal.begin(uncertain, 'purge')
    with pytest.raises(ValueError):
        replace(entry, payload_name='../../victim')
    journal.close()


def test_invalid_transition_cannot_change_payload_mapping(tmp_path):
    entry = entry_at(tmp_path)
    journal = RecoveryJournal(entry.root)
    pending = journal.begin(entry, 'move')
    with pytest.raises(ValueError):
        journal.finish(entry.entry_id, pending.revision, 'deleted')
    assert journal.entries() == (pending,)
    journal.close()


def test_failed_intent_write_rolls_back(tmp_path, monkeypatch):
    entry = entry_at(tmp_path)
    journal = RecoveryJournal(entry.root)
    def fail(entry):
        raise OSError('disk full')
    monkeypatch.setattr(journal, '_write', fail)
    with pytest.raises(OSError):
        journal.begin(entry, 'move')
    assert journal.entries() == ()
    journal.close()


def test_failed_result_write_preserves_pending_intent(tmp_path, monkeypatch):
    entry = entry_at(tmp_path)
    journal = RecoveryJournal(entry.root)
    pending = journal.begin(entry, 'move')
    def fail(entry):
        raise OSError('disk full')
    monkeypatch.setattr(journal, '_write', fail)
    with pytest.raises(OSError):
        journal.finish(pending.entry_id, pending.revision, 'stored')
    assert journal.entries() == (pending,)
    journal.close()


def test_database_index_must_match_serialized_record(tmp_path):
    entry = entry_at(tmp_path)
    journal = RecoveryJournal(entry.root)
    journal.begin(entry, 'move')
    journal.db.execute('UPDATE entries SET revision=123')
    with pytest.raises(ValueError):
        journal.entries()
    journal.close()


def test_invalid_scalar_types_rejected_on_read(tmp_path):
    import json
    from dekko_tools.services.recovery_journal import encode, decode
    entry = entry_at(tmp_path)
    data = json.loads(encode(entry))
    for field, value in [('file_id', True), ('size', 1.5), ('volume_id', 1)]:
        broken = json.loads(encode(entry))
        broken['stamp'][field] = value
        with pytest.raises(ValueError):
            decode(json.dumps(broken))
    data['ancestors'] = []
    with pytest.raises(ValueError):
        decode(json.dumps(data))
