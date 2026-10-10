import hashlib
import os
from contextlib import contextmanager
from dataclasses import replace
from threading import Event

import pytest

from dekko_tools.safety.paths import PathPolicy
from dekko_tools.services.content_reader import ReadBudget, ReadProtectionUnavailable, ReadRejected
from dekko_tools.services.duplicate_models import DuplicateQuery
from dekko_tools.services.duplicates import scan_duplicates
from dekko_tools.services.file_models import ScanQuery
from dekko_tools.services.filesystem import fingerprint


class Reader:
    def __init__(self):
        self.opened = []
        self.bytes_returned = 0
        self.live = self.max_open_handles = 0
        self.hook = None
        self.short = set()
        self.denied = set()

    def prepare(self, root, root_identity):
        assert root_identity is not None

    @contextmanager
    def open(self, entry, root):
        if entry.path.name in self.denied:
            raise ReadRejected('unavailable')
        self.opened.append(entry.path.name)
        self.live += 1
        self.max_open_handles = max(self.max_open_handles, self.live)
        try:
            if self.hook:
                self.hook(entry, 'open')
            with entry.path.open('rb') as handle:
                owner = self
                class Stream:
                    def verify(self):
                        if owner.hook:
                            owner.hook(entry, 'verify')
                        try:
                            if fingerprint(entry.path.stat()) != (entry.identity, entry.logical_bytes, entry.modified_ns):
                                raise ReadRejected('changed')
                        except OSError:
                            raise ReadRejected('unavailable') from None

                    def read(self, amount):
                        if owner.hook:
                            owner.hook(entry, 'read')
                        data = handle.read(min(amount, 1) if entry.path.name in owner.short else amount)
                        owner.bytes_returned += len(data)
                        return data
                yield Stream()
        finally:
            self.live -= 1


def run(tmp_path, files, *, reader=None, cancel=None, emit=None, scan=None, **kwargs):
    for name, data in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    reader = reader or Reader()
    query = DuplicateQuery(scan or ScanQuery(tmp_path, minimum_bytes=0))
    result = scan_duplicates('t', query, PathPolicy(), cancel or Event(), emit or (lambda e: True), reader=reader, **kwargs)
    assert reader.live == 0
    assert reader.max_open_handles <= 2
    assert result.progress.bytes_read == reader.bytes_returned
    return result


def names(result):
    return [{e.path.name for e in g.members} for g in result.groups]


def test_identical_bytes_different_names_group(tmp_path):
    result = run(tmp_path, {'a': b'abc', 'b': b'abc', 'c': b'xyz'})
    assert names(result) == [{'a', 'b'}]
    assert result.redundant_bytes == 3
    assert result.groups[0].digest == hashlib.sha256(b'abc').hexdigest()


def test_same_name_or_size_is_not_equality(tmp_path):
    assert not run(tmp_path, {'one/a': b'abc', 'two/a': b'xyz'}).groups


def test_forced_hash_collision_byte_partitions(tmp_path):
    class Collision:
        def update(self, data):
            pass
        def hexdigest(self):
            return 'forced'
    result = run(tmp_path, {'a': b'aaa', 'b': b'bbb', 'c': b'aaa', 'd': b'bbb'}, hash_factory=Collision)
    assert names(result) == [{'a', 'c'}, {'b', 'd'}]


def test_hardlinks_count_once(tmp_path):
    (tmp_path / 'a').write_bytes(b'a')
    os.link(tmp_path / 'a', tmp_path / 'link')
    result = run(tmp_path, {'b': b'a'})
    assert len(result.groups[0].members) == 2
    assert result.redundant_bytes == 1
    assert dict(result.progress.skip_counts)['hard-link'] == 1


def test_empty_files_zero_redundancy(tmp_path):
    result = run(tmp_path, {'a': b'', 'b': b''})
    assert names(result) == [{'a', 'b'}]
    assert result.redundant_bytes == 0


def test_unknown_identity_skipped(tmp_path, monkeypatch):
    from dekko_tools.services import duplicates
    original = duplicates.walk_files
    def unknown(*args, **kwargs):
        for entry in original(*args, **kwargs):
            yield replace(entry, identity=None)
    monkeypatch.setattr(duplicates, 'walk_files', unknown)
    reader = Reader()
    result = run(tmp_path, {'a': b'a', 'b': b'a'}, reader=reader)
    assert not reader.opened
    assert dict(result.progress.skip_counts)['unknown-identity'] == 2


def test_unique_sizes_never_opened(tmp_path):
    reader = Reader()
    run(tmp_path, {'a': b'a', 'b': b'ab', 'c': b'abc'}, reader=reader)
    assert reader.opened == []


def test_filters_apply_before_hashing(tmp_path):
    reader = Reader()
    scan = ScanQuery(tmp_path, minimum_bytes=2, maximum_bytes=3, extensions=('.txt',), subfolder='in')
    result = run(tmp_path, {'in/a.txt': b'ab', 'in/b.txt': b'ab', 'in/c.bin': b'ab',
                            'out/d.txt': b'ab', 'in/s.txt': b'a'}, reader=reader, scan=scan)
    assert names(result) == [{'a.txt', 'b.txt'}]
    assert set(reader.opened) == {'a.txt', 'b.txt'}


def test_groups_sort_by_numeric_redundancy(tmp_path):
    result = run(tmp_path, {'a': b'x', 'b': b'x', 'c': b'xx', 'd': b'xx', 'e': b'xx'})
    assert [g.redundant_bytes for g in result.groups] == [4, 1]


@pytest.mark.parametrize('mutation', ['missing', 'same-size', 'growth'])
def test_changed_or_missing_representative_discards_pending_group(tmp_path, mutation):
    reader = Reader()
    done = False
    def hook(entry, action):
        nonlocal done
        if not done and entry.path.name == 'a' and reader.opened.count('a') == 2:
            done = True
            if mutation == 'missing':
                entry.path.unlink()
            else:
                entry.path.write_bytes(b'xyz' if mutation == 'same-size' else b'abcd')
                os.utime(entry.path, ns=(entry.modified_ns + 100, entry.modified_ns + 100))
    reader.hook = hook
    result = run(tmp_path, {'a': b'abc', 'b': b'abc', 'c': b'abc'}, reader=reader)
    assert not result.groups
    assert result.progress.skipped


def test_short_read_and_growth_skip_candidate(tmp_path):
    reader = Reader()
    reader.short.add('a')
    result = run(tmp_path, {'a': b'abc', 'b': b'abc', 'c': b'abc'}, reader=reader)
    assert names(result) == [{'b', 'c'}]


def test_permission_failure_preserves_other_groups(tmp_path):
    reader = Reader()
    reader.denied.add('a')
    result = run(tmp_path, {'a': b'a', 'b': b'a', 'c': b'xx', 'd': b'xx'}, reader=reader)
    assert names(result) == [{'c', 'd'}]
    assert result.outcome == 'COMPLETED WITH SKIPS'


def test_group_members_revalidated_before_publish(tmp_path):
    reader = Reader()
    def hook(entry, action):
        if entry.path.name == 'a' and reader.opened.count('a') == 3:
            raise ReadRejected('changed')
    reader.hook = hook
    assert not run(tmp_path, {'a': b'a', 'b': b'a'}, reader=reader).groups


@pytest.mark.parametrize('phase', ['FINDING CANDIDATES', 'HASHING', 'VERIFYING'])
def test_cancel_during_each_phase(tmp_path, monkeypatch, phase):
    from dekko_tools.services import duplicates
    clock = iter(range(100000))
    monkeypatch.setattr(duplicates.time, 'monotonic', lambda: next(clock))
    cancel = Event()
    def emit(event):
        if event.kind == 'progress' and event.payload.phase == phase:
            cancel.set()
        return True
    result = run(tmp_path, {'a': b'abc', 'b': b'abc'}, cancel=cancel, emit=emit)
    assert result.outcome == 'CANCELLED'
    assert not result.groups


def test_budget_counts_both_comparison_sides(tmp_path):
    result = run(tmp_path, {'a': b'abc', 'b': b'abc'})
    assert result.progress.bytes_read == 12


def test_limit_never_accepts_partial_digest(tmp_path):
    result = run(tmp_path, {'a': b'abc', 'b': b'abc'}, budget=ReadBudget(4))
    assert not result.groups
    assert result.outcome == 'RESULT LIMIT REACHED'
    assert result.progress.bytes_read == 4


def test_partial_enumeration_stays_incomplete(tmp_path):
    result = run(tmp_path, {'a': b'a', 'b': b'a', 'c': b'a'}, max_candidates=2)
    assert result.outcome == 'RESULT LIMIT REACHED'
    assert result.progress.limit_reason == 'candidates'


def test_at_most_two_handles(tmp_path):
    reader = Reader()
    result = run(tmp_path, {str(i): b'x' * (1024**2 + 5) for i in range(4)}, reader=reader)
    assert len(result.groups[0].members) == 4
    assert reader.max_open_handles == 2


def test_result_paths_and_digests_not_logged(tmp_path, caplog):
    result = run(tmp_path, {'secret-a': b'private', 'secret-b': b'private'})
    assert str(tmp_path) not in caplog.text
    assert result.groups[0].digest not in caplog.text
    assert 'private' not in caplog.text


def test_budget_limit_keeps_prior_completed_size_group(tmp_path):
    result = run(tmp_path, {'a': b'x', 'b': b'x', 'c': b'yy', 'd': b'yy'}, budget=ReadBudget(5))
    assert names(result) == [{'a', 'b'}]
    assert result.outcome == 'RESULT LIMIT REACHED'
    assert result.progress.bytes_read == 5


def test_emit_rejection_cancels_without_another_read(tmp_path):
    reader = Reader()
    result = run(tmp_path, {'a': b'x', 'b': b'x'}, reader=reader, emit=lambda event: False)
    assert result.outcome == 'CANCELLED'
    assert not reader.opened


def test_budget_keeps_completed_digest_group_of_same_size(tmp_path):
    result = run(tmp_path, {'a': b'aaa', 'b': b'aaa', 'c': b'bbb', 'd': b'bbb'}, budget=ReadBudget(19))
    assert names(result) == [{'a', 'b'}]
    assert result.outcome == 'RESULT LIMIT REACHED'
    assert result.progress.bytes_read == 19


def test_cancel_keeps_completed_digest_group_of_same_size(tmp_path):
    reader, cancel = Reader(), Event()
    def hook(entry, action):
        if entry.path.name == 'c' and reader.opened.count('c') == 2:
            cancel.set()
    reader.hook = hook
    result = run(tmp_path, {'a': b'aaa', 'b': b'aaa', 'c': b'bbb', 'd': b'bbb'}, reader=reader, cancel=cancel)
    assert names(result) == [{'a', 'b'}]
    assert result.outcome == 'CANCELLED'


def test_required_protection_failure_stops_scan_before_content(tmp_path):
    from test_windows_reader import FakeApi
    from dekko_tools.safety.windows_reader import WindowsContentReader
    (tmp_path / 'a').write_bytes(b'abc')
    (tmp_path / 'b').write_bytes(b'abc')
    protected = tmp_path / 'protected'
    protected.mkdir()
    api = FakeApi()
    original = api.final_path
    def unavailable(handle):
        if api.handles[handle] == protected:
            raise PermissionError()
        return original(handle)
    api.final_path = unavailable
    reader = WindowsContentReader(PathPolicy(protected=(protected,)), api=api)
    with pytest.raises(ReadProtectionUnavailable, match='protection_unavailable'):
        scan_duplicates('t', DuplicateQuery(ScanQuery(tmp_path, minimum_bytes=0)),
                        PathPolicy(protected=(protected,)), Event(), lambda e: True, reader=reader)
    assert api.reads == 0
    assert not api.handles
