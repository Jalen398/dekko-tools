"""In-memory Defender evidence, independent of Qt and Windows imports."""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ProtectionSnapshot:
    service_enabled: bool | None
    antivirus_enabled: bool | None
    realtime_enabled: bool | None
    mode: str | None
    signatures_updated: datetime | None
    quick_completed: datetime | None
    full_completed: datetime | None
    captured_at: datetime
    issue: str = ''


@dataclass(frozen=True)
class ScanEvent:
    record_id: int
    scan_id: str
    kind: str
    scan_type: str | None
    occurred_at: datetime


@dataclass(frozen=True)
class DefenderRead:
    protection: ProtectionSnapshot | None
    events: tuple[ScanEvent, ...] = ()
    events_complete: bool = False
    issue: str = ''


@dataclass(frozen=True)
class ScanIntent:
    token: str
    scan_type: str


@dataclass(frozen=True)
class ScanObservation:
    state: str = 'idle'
    scan_type: str | None = None
    scan_id: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    message: str = 'No scan requested by Dekko.'
