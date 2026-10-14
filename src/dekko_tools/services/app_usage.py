"""Conservative matching: only verified, uniquely attributed execution evidence."""
import ntpath
from dataclasses import dataclass
from datetime import datetime

from .app_models import AppRecord


@dataclass(frozen=True)
class UsageEvidence:
    executable_path: str
    opened_at_utc: datetime
    source: str
    confidence: str


@dataclass(frozen=True)
class AppUsage:
    app_id: str
    opened_at_utc: datetime | None
    source: str
    reason: str


def _key(path):
    drive, tail = ntpath.splitdrive(path)
    if not drive or drive.startswith('\\\\') or not tail.startswith(('\\', '/')):
        return None
    return ntpath.normcase(ntpath.normpath(path))


def match_usage(apps: tuple[AppRecord, ...], evidence: tuple[UsageEvidence, ...],
                now_utc: datetime) -> tuple[AppUsage, ...]:
    owners = {}
    for app in apps:
        for path in app.executable_paths:
            if key := _key(path):
                owners.setdefault(key, set()).add(app.app_id)
    matched = {}
    for item in evidence:
        ids = owners.get(_key(item.executable_path), set())
        if (len(ids) != 1 or item.confidence != 'verified' or item.opened_at_utc.tzinfo is None
                or now_utc.tzinfo is None or item.opened_at_utc > now_utc):
            continue
        app_id = next(iter(ids))
        if app_id not in matched or item.opened_at_utc > matched[app_id].opened_at_utc:
            matched[app_id] = item
    return tuple(AppUsage(app.app_id, matched[app.app_id].opened_at_utc,
                          matched[app.app_id].source, '') if app.app_id in matched else
                 AppUsage(app.app_id, None, '', 'No verified usage record available') for app in apps)


def format_usage(usage: AppUsage, now_utc: datetime) -> tuple[str, str]:
    when = usage.opened_at_utc
    if when is None or when.tzinfo is None or now_utc.tzinfo is None or when > now_utc:
        return 'Unknown', usage.reason or 'Usage timestamp cannot be verified'
    days = (now_utc - when).days
    elapsed = 'today' if days == 0 else f'{days} day{ "s" if days != 1 else ""} ago'
    return f'Last recorded open: {elapsed}', f'{when.astimezone().isoformat(timespec="seconds")} • {usage.source}'
