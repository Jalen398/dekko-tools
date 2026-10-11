"""Session-only storage inventory and review contracts; no mutation authority."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DriveTarget:
    id: str
    root: Path
    label: str
    kind: str
    ready: bool
    reason: str = ''
    volume_id: str | None = None


@dataclass(frozen=True)
class StorageQuery:
    roots: tuple[Path, ...]
    exclusions: tuple[Path, ...] = ()

    def __post_init__(self):
        if not self.roots or len(self.roots) > 64:
            raise ValueError('Choose between one and 64 local roots.')


@dataclass(frozen=True)
class StorageNode:
    id: str
    parent_id: str | None
    path: Path
    kind: str
    identity: tuple[int, int] | None
    logical_bytes: int | None
    modified_ns: int | None
    eligible: bool
    protection_reason: str
    complete: bool
    file_count: int


@dataclass(frozen=True)
class StorageProgress:
    task_id: str
    inspected: int = 0
    retained: int = 0
    skipped: int = 0
    elapsed_seconds: float = 0
    skip_counts: tuple[tuple[str, int], ...] = ()
    limit_reason: str = ''


@dataclass(frozen=True)
class StorageSnapshot:
    generation: str
    roots: tuple[str, ...]
    nodes: tuple[StorageNode, ...]
    children: tuple[tuple[str, tuple[str, ...]], ...]
    progress: StorageProgress
    outcome: str


@dataclass(frozen=True)
class SelectionProjection:
    generation: str
    selected_ids: frozenset[str]
    checked_counts: tuple[tuple[str, int], ...]
    eligible_counts: tuple[tuple[str, int], ...]
    logical_bytes: int


@dataclass(frozen=True)
class StorageReview:
    generation: str
    file_ids: tuple[str, ...]
    logical_bytes: int
    excluded_count: int
    protected_count: int
