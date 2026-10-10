"""Immutable, session-only duplicate scan records."""
from dataclasses import dataclass
from datetime import datetime

from .file_models import FileEntry, ScanQuery


@dataclass(frozen=True)
class DuplicateQuery:
    scan: ScanQuery
    read_budget_bytes: int = 100 * 1024**3

    def __post_init__(self):
        value = self.read_budget_bytes
        if type(value) is not int or not 1024**3 <= value <= 1024 * 1024**3 or value % 1024**3:
            raise ValueError('Read budget must be a whole GiB between 1 and 1024.')
        if self.scan.modified_after is not None or self.scan.modified_before is not None:
            raise ValueError('Duplicate scans do not accept date filters.')


@dataclass(frozen=True)
class DuplicateGroup:
    group_id: str
    members: tuple[FileEntry, ...]
    digest: str

    def __post_init__(self):
        if not isinstance(self.members, tuple) or len(self.members) < 2:
            raise ValueError('A group requires at least two members in a tuple.')
        identities = {entry.identity for entry in self.members}
        if None in identities or len(identities) != len(self.members):
            raise ValueError('Group members require distinct known physical identities.')
        if any(entry.logical_bytes != self.size_bytes for entry in self.members) or self.size_bytes < 0:
            raise ValueError('Group members must have equal nonnegative sizes.')

    @property
    def size_bytes(self) -> int:
        return self.members[0].logical_bytes

    @property
    def redundant_bytes(self) -> int:
        return self.size_bytes * (len(self.members) - 1)


@dataclass(frozen=True)
class DuplicateProgress:
    task_id: str
    phase: str = 'FINDING CANDIDATES'
    inspected: int = 0
    candidates: int = 0
    hashed: int = 0
    bytes_read: int = 0
    groups: int = 0
    skipped: int = 0
    elapsed_seconds: float = 0
    skip_counts: tuple[tuple[str, int], ...] = ()
    limit_reason: str = ''


@dataclass(frozen=True)
class DuplicateEvent:
    task_id: str
    kind: str
    payload: DuplicateProgress | tuple[DuplicateGroup, ...]

    def __post_init__(self):
        if self.kind not in ('progress', 'groups'):
            raise ValueError('Unknown duplicate event kind.')


@dataclass(frozen=True)
class DuplicateResult:
    task_id: str
    groups: tuple[DuplicateGroup, ...]
    outcome: str
    started_at: datetime
    finished_at: datetime
    progress: DuplicateProgress

    def __post_init__(self):
        if not isinstance(self.groups, tuple):
            raise ValueError('Groups must be an immutable tuple.')
        for date in (self.started_at, self.finished_at):
            if date.tzinfo is None or date.utcoffset() is None:
                raise ValueError('Result timestamps require timezones.')

    @property
    def redundant_bytes(self) -> int:
        return sum(group.redundant_bytes for group in self.groups)
