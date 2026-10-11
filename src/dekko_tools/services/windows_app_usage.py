"""History capability gate; no unvalidated Windows history decoder is enabled."""
from threading import Event

from .app_usage import UsageEvidence

CAPABILITY_NOTICE = 'Historical app usage is unavailable: no validated history provider is enabled.'


def collect_usage(cancel: Event, *, adapter=None) -> tuple[UsageEvidence, ...]:
    if cancel.is_set() or adapter is None:
        return ()
    return tuple(adapter.collect(cancel))
