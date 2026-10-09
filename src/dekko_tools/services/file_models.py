"""Immutable scan contracts. Records are local to this process."""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class ScanQuery:
    root: Path
    minimum_bytes: int = 100 * 1024**2
    maximum_bytes: int | None = None
    extensions: tuple[str, ...] = ()
    subfolder: str = ''
    modified_after: datetime | None = None
    modified_before: datetime | None = None
    exclusions: tuple[Path, ...] = ()

    def __post_init__(self):
        if type(self.minimum_bytes) is not int or self.minimum_bytes < 0:
            raise ValueError('Minimum size must be a nonnegative whole number.')
        if self.maximum_bytes is not None and (type(self.maximum_bytes) is not int or self.maximum_bytes < self.minimum_bytes):
            raise ValueError('Maximum size must be at least the minimum size.')
        for date in (self.modified_after, self.modified_before):
            if date is not None and (date.tzinfo is None or date.utcoffset() is None):
                raise ValueError('Date filters must have a timezone.')
        if self.modified_after and self.modified_before and self.modified_after > self.modified_before:
            raise ValueError('Date range is reversed.')
        parts = self.subfolder.replace('\\', '/').split('/')
        if self.subfolder.startswith(('/', '\\')) or ':' in self.subfolder or '..' in parts:
            raise ValueError('Subfolder must stay within the chosen root.')
        if any(not isinstance(x, str) or not x.startswith('.') or any(c in x for c in '/\\:*?') for x in self.extensions):
            raise ValueError('Use extensions such as .mp4 or .zip.')


@dataclass(frozen=True)
class FileEntry:
    path: Path
    relative_path: str
    logical_bytes: int
    modified_ns: int
    identity: tuple[int, int] | None
    attributes: int = 0


@dataclass(frozen=True)
class ScanProgress:
    task_id: str
    inspected: int = 0
    matched: int = 0
    skipped: int = 0
    elapsed_seconds: float = 0
    skip_counts: tuple[tuple[str, int], ...] = ()
    limit_reason: str = ''


@dataclass(frozen=True)
class ScanEvent:
    task_id: str
    kind: str
    payload: ScanProgress | tuple[FileEntry, ...]


@dataclass(frozen=True)
class ScanResult:
    task_id: str
    entries: tuple[FileEntry, ...]
    logical_bytes: int
    outcome: str
    started_at: datetime
    finished_at: datetime
    progress: ScanProgress
    skip_counts: tuple[tuple[str, int], ...] = field(default_factory=tuple)
