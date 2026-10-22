"""Single-use scan intent and conservative evidence reconciliation.

The production adapter is capability-gated; this contract is exercised with
injected Windows evidence until native acceptance establishes that capability.
"""
from datetime import datetime, timezone
from uuid import uuid4

from .security_models import ScanIntent, ScanObservation


class SecurityService:
    def __init__(self, adapter, clock=None):
        self.adapter = adapter
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.intent = None
        self.process = None
        self.observation = ScanObservation()
        self._closed = False
        self._watermark = 0
        self._request_at = None
        self._kind = None
        self._submission_unknown = False

    @property
    def outstanding(self):
        return self.observation.state in {'requesting', 'observing', 'unknown'} or (
            self.process is not None and self.poll_command() is None)

    def eligible(self, read):
        p = read.protection if read else None
        now = self.clock()
        if (self._closed or self.outstanding or not self.adapter.scan_capable or not p
                or not read.events_complete or p.captured_at.tzinfo is None
                or not 0 <= (now - p.captured_at).total_seconds() <= 15
                or p.service_enabled is not True or p.antivirus_enabled is not True
                or p.mode != 'Normal'):
            return False
        # Any unpaired start prevents a new request; old history is not called running.
        started = {e.scan_id for e in read.events if e.kind == 'started'}
        ended = {e.scan_id for e in read.events if e.kind in {'finished', 'stopped'}}
        return not (started - ended)

    def prepare(self, scan_type: str) -> ScanIntent:
        self.invalidate()
        if self._closed or self.outstanding or not self.adapter.scan_capable:
            raise ValueError('Scan unavailable; check Windows Security.')
        if scan_type not in {'QuickScan', 'FullScan'}:
            raise ValueError('Unsupported scan type.')
        self.intent = ScanIntent(uuid4().hex, scan_type)
        return self.intent

    def invalidate(self):
        self.intent = None

    def launch(self, intent: ScanIntent, baseline) -> None:
        valid = intent is self.intent and intent is not None
        self.invalidate()
        if not valid or not self.eligible(baseline):
            raise ValueError('Scan confirmation or Windows status changed. Refresh and review again.')
        self._watermark = max((e.record_id for e in baseline.events), default=0)
        self._request_at, self._kind = self.clock(), intent.scan_type
        self.observation = ScanObservation('requesting', self._kind,
                                           message='Requesting a Defender scan.')
        self.process = None
        self._submission_unknown = True
        try:
            self.process = self.adapter.launch_scan(intent.scan_type)
            self._submission_unknown = False
        except Exception:
            self.observation = ScanObservation('unknown', self._kind,
                                               message='Scan request could not be confirmed. Check Windows Security.')
            raise

    def poll_command(self) -> int | None:
        return self.process.poll() if self.process is not None else None

    def observe(self, read) -> ScanObservation:
        if self._request_at is None or self._closed:
            return self.observation
        code = self.poll_command()
        unknown = ScanObservation('unknown', self._kind,
                                  message='Scan outcome is unknown. Review Windows Security before another scan.')
        if self._submission_unknown or code not in {None, 0} or not read.events_complete:
            self.observation = unknown
            return unknown
        records = read.events
        if self._watermark and (not records or max(e.record_id for e in records) < self._watermark):
            self.observation = unknown
            return unknown
        events = [e for e in records if e.record_id > self._watermark
                  and e.occurred_at.tzinfo is not None
                  and self._request_at <= e.occurred_at <= self.clock()]
        starts = [e for e in events if e.kind == 'started']
        if len(starts) != 1 or starts[0].scan_type != self._kind:
            self.observation = unknown if code is not None or starts else ScanObservation(
                'requesting', self._kind, message='Waiting for Defender scan evidence.')
            return self.observation
        start = starts[0]
        ends = [e for e in events if e.scan_id == start.scan_id and e.kind in {'finished', 'stopped'}
                and e.record_id > start.record_id and e.occurred_at >= start.occurred_at
                and e.scan_type == self._kind]
        if len(ends) == 1 and code == 0:
            end = ends[0]
            self.observation = ScanObservation(end.kind, self._kind, start.scan_id,
                                               start.occurred_at, end.occurred_at,
                                               'Defender reported scan ' + end.kind + '. Review Windows Security for threats.')
        elif code is None and not ends:
            self.observation = ScanObservation('observing', self._kind, start.scan_id, start.occurred_at,
                                               message='Observing Defender scan activity.')
        else:
            self.observation = unknown
        return self.observation

    def detach(self) -> None:
        self.invalidate()
        self._closed = True
        # Retain the Popen object; no destructor-driven wait/termination and no pipes.
