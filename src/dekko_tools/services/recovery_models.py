"""Immutable recovery records; only the service authorizes transitions."""
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from .storage_models import StorageNode

STATES = frozenset({'preparing-move', 'stored', 'preparing-restore', 'preparing-purge',
                    'restored', 'deleted', 'conflict', 'uncertain'})


@dataclass(frozen=True)
class FileStamp:
    volume_id: str
    file_id: int
    size: int
    modified_ns: int
    created_ns: int
    links: int

    def __post_init__(self):
        if (type(self.volume_id) is not str or not self.volume_id
                or any(type(v) is not int for v in (self.file_id, self.size, self.modified_ns, self.created_ns, self.links))
                or self.file_id <= 0 or self.size < 0 or self.links < 1
                or self.modified_ns < 0 or self.created_ns < 0):
            raise ValueError('Invalid file stamp')


@dataclass(frozen=True)
class RecoveryRoot:
    path: Path
    volume_id: str
    file_id: int

    def __post_init__(self):
        if (not self.path.is_absolute() or type(self.volume_id) is not str or not self.volume_id
                or type(self.file_id) is not int or self.file_id <= 0):
            raise ValueError('Invalid recovery root')


@dataclass(frozen=True)
class RecoveryCandidate:
    node: StorageNode
    ancestors: tuple[StorageNode, ...]


@dataclass(frozen=True)
class RecoveryEntry:
    entry_id: str
    original: Path
    ancestors: tuple[tuple[str, str, int], ...]
    payload_name: str
    stamp: FileStamp
    root: RecoveryRoot
    moved_at: str
    state: str
    revision: int
    acknowledged: bool = False
    pending_action: str | None = None

    def __post_init__(self):
        if (self.pending_action not in {None, 'move', 'restore', 'purge'}
                or type(self.revision) is not int or type(self.acknowledged) is not bool or not self.ancestors
                or UUID(self.entry_id).hex != self.entry_id or self.payload_name != self.entry_id + '.payload'
                or not self.original.is_absolute() or self.state not in STATES or self.revision < 0):
            raise ValueError('Invalid recovery entry')


@dataclass(frozen=True)
class RecoveryOutcome:
    entry_id: str
    status: str
    reason: str
    logical_bytes: int
    original: Path | None = None


@dataclass(frozen=True)
class RecoveryIntent:
    token: str
    action: str
    revision: int
    generation: str | None
    entries: tuple[RecoveryEntry, ...]
    skipped: tuple[RecoveryOutcome, ...]


@dataclass(frozen=True)
class RecoveryProgress:
    processed: int
    total: int
    logical_bytes: int
