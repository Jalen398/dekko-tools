"""Bounded content access contracts; no paths or content in exception messages."""
from pathlib import Path
from threading import Event
from typing import ContextManager, Protocol

from .file_models import FileEntry

CHUNK_BYTES = 1024**2


class ReadRejected(Exception):
    def __init__(self, reason: str):
        # Classification only, never pass through an OS exception containing paths.
        if not reason or any(c not in 'abcdefghijklmnopqrstuvwxyz_-' for c in reason):
            reason = 'read_rejected'
        self.reason = reason
        super().__init__(reason)


class ReadProtectionUnavailable(ReadRejected):
    """Fatal scan setup failure, never an isolated candidate skip."""
    def __init__(self):
        super().__init__('protection_unavailable')


class ReadLimitReached(ReadRejected):
    def __init__(self):
        super().__init__('read_budget')


class ReadCancelled(ReadRejected):
    def __init__(self):
        super().__init__('cancelled')


class GuardedStream(Protocol):
    def read(self, amount: int) -> bytes: ...
    def verify(self) -> None: ...


class ContentReader(Protocol):
    def prepare(self, root: Path, root_identity: tuple[int, int]) -> None: ...
    def open(self, entry: FileEntry, root: Path) -> ContextManager[GuardedStream]: ...


class ReadBudget:
    def __init__(self, limit: int):
        if type(limit) is not int or limit <= 0:
            raise ValueError('Read limit must be a positive integer.')
        self.limit = limit
        self.used = 0

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)

    def read(self, stream: GuardedStream, amount: int, cancel: Event) -> bytes:
        if cancel.is_set():
            raise ReadCancelled()
        if type(amount) is not int or not 1 <= amount <= CHUNK_BYTES:
            raise ValueError('Read amount must be between one byte and one MiB.')
        if not self.remaining:
            raise ReadLimitReached()
        requested = min(amount, self.remaining)
        data = stream.read(requested)
        if not isinstance(data, bytes):
            raise ReadRejected('invalid_read')
        self.used += len(data)
        if len(data) > requested:
            raise ReadRejected('oversized_read')
        return data
