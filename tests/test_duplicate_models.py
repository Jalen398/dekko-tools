from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Event

import pytest

from dekko_tools.services.content_reader import ReadBudget, ReadCancelled, ReadLimitReached, ReadRejected
from dekko_tools.services.duplicate_models import DuplicateGroup, DuplicateProgress, DuplicateQuery, DuplicateResult
from dekko_tools.services.file_models import FileEntry, ScanQuery


def entries():
    return tuple(FileEntry(Path(str(i)), str(i), 256 * 1024**2, 0, (1, i)) for i in range(3))


def test_query_defaults_and_budget_bounds(tmp_path):
    scan = ScanQuery(tmp_path, minimum_bytes=1024**2)
    assert DuplicateQuery(scan).read_budget_bytes == 100 * 1024**3
    for value in (0, -1, True, 1, 1.5, 1025 * 1024**3):
        with pytest.raises(ValueError):
            DuplicateQuery(scan, value)
    for value in (1, 1024):
        assert DuplicateQuery(scan, value * 1024**3).read_budget_bytes == value * 1024**3
    with pytest.raises(ValueError):
        DuplicateQuery(replace(scan, modified_after=datetime.now(timezone.utc)))


def test_group_distinct_identity_and_totals():
    members = entries()
    group = DuplicateGroup('g', members, 'digest')
    assert group.size_bytes == 256 * 1024**2
    assert group.redundant_bytes == 512 * 1024**2
    for invalid in ((), members[:1], (members[0], members[0]),
                    (members[0], replace(members[1], identity=None)),
                    (members[0], replace(members[1], logical_bytes=1))):
        with pytest.raises(ValueError):
            DuplicateGroup('g', invalid, 'digest')
    now = datetime.now(timezone.utc)
    result = DuplicateResult('t', (group,), 'SCAN COMPLETE', now, now, DuplicateProgress('t'))
    assert result.redundant_bytes == group.redundant_bytes
    with pytest.raises(ValueError):
        replace(result, started_at=now.replace(tzinfo=None))


def test_records_are_frozen(tmp_path):
    for record, field in ((DuplicateQuery(ScanQuery(tmp_path)), 'read_budget_bytes'),
                          (DuplicateGroup('g', entries(), 'digest'), 'digest'),
                          (DuplicateProgress('t'), 'phase')):
        with pytest.raises(FrozenInstanceError):
            setattr(record, field, None)


class Stream(BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.requests = []

    def read(self, amount):
        self.requests.append(amount)
        return super().read(amount)


def test_budget_counts_actual_reads():
    stream = Stream(b'abc')
    budget = ReadBudget(10)
    assert budget.read(stream, 8, Event()) == b'abc'
    assert budget.used == 3
    assert budget.remaining == 7
    assert budget.read(stream, 8, Event()) == b''
    assert stream.requests == [8, 7]
    assert budget.used == 3


def test_budget_never_reads_after_limit():
    stream = Stream(b'abcdef')
    budget = ReadBudget(3)
    assert budget.read(stream, 6, Event()) == b'abc'
    with pytest.raises(ReadLimitReached):
        budget.read(stream, 1, Event())
    assert stream.requests == [3]


def test_cancel_prevents_next_read():
    cancel = Event()
    cancel.set()
    stream = Stream(b'a')
    with pytest.raises(ReadCancelled):
        ReadBudget(10).read(stream, 1, cancel)
    assert stream.requests == []


def test_chunk_bound():
    stream = Stream(b'a')
    budget = ReadBudget(2 * 1024**2)
    for value in (0, -1, True, 1.5, 1024**2 + 1):
        with pytest.raises(ValueError):
            budget.read(stream, value, Event())
    assert stream.requests == []
    budget.read(stream, 1024**2, Event())
    assert max(stream.requests) == 1024**2


def test_faulty_reader_cannot_overreturn():
    class Faulty:
        def read(self, amount):
            return b'abc'
    budget = ReadBudget(2)
    with pytest.raises(ReadRejected):
        budget.read(Faulty(), 1, Event())
    assert budget.used == 3
    assert budget.remaining == 0
