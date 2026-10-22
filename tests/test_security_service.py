from datetime import datetime, timedelta, timezone
from dataclasses import replace

import pytest
from dekko_tools.services.security_models import DefenderRead, ProtectionSnapshot, ScanEvent

NOW = datetime(2026, 10, 22, tzinfo=timezone.utc)


class Process:
    code = None

    def poll(self):
        return self.code


class Adapter:
    scan_capable = True
    capability_reason = 'Unavailable'

    def __init__(self):
        self.calls = []
        self.process = Process()

    def launch_scan(self, kind):
        self.calls.append(kind)
        return self.process


def baseline():
    return DefenderRead(ProtectionSnapshot(True, True, True, 'Normal', None, None, None, NOW), (), True)


def service():
    from dekko_tools.services.security_service import SecurityService
    adapter = Adapter()
    return SecurityService(adapter, lambda: NOW), adapter


def test_confirmation_is_consumed_once_and_forgery_rejected():
    s, a = service()
    intent = s.prepare('QuickScan')
    with pytest.raises(ValueError):
        s.launch(replace(intent), baseline())
    assert a.calls == []
    intent = s.prepare('QuickScan')
    s.launch(intent, baseline())
    with pytest.raises(ValueError):
        s.launch(intent, baseline())
    assert a.calls == ['QuickScan']


@pytest.mark.parametrize('kind', ['FullScan; Remove-Item', 'CustomScan', '', 'quick'])
def test_invalid_scan_type_never_launches(kind):
    s, a = service()
    with pytest.raises(ValueError):
        s.prepare(kind)
    assert not a.calls


def test_duplicate_request_and_cancelled_confirmation_are_blocked():
    s, a = service()
    intent = s.prepare('FullScan')
    s.invalidate()
    with pytest.raises(ValueError):
        s.launch(intent, baseline())
    s.launch(s.prepare('FullScan'), baseline())
    with pytest.raises(ValueError):
        s.prepare('QuickScan')
    assert a.calls == ['FullScan']


@pytest.mark.parametrize('change', ['stale', 'passive', 'unknown', 'history'])
def test_changed_or_unverified_baseline_refuses_launch(change):
    s, a = service()
    read = baseline()
    if change == 'stale':
        read = replace(read, protection=replace(read.protection, captured_at=NOW-timedelta(seconds=16)))
    elif change == 'passive':
        read = replace(read, protection=replace(read.protection, mode='Passive'))
    elif change == 'unknown':
        read = replace(read, protection=None)
    else:
        read = replace(read, events_complete=False)
    with pytest.raises(ValueError):
        s.launch(s.prepare('QuickScan'), read)
    assert not a.calls


def event(record, scan_id, kind):
    return ScanEvent(record, scan_id, kind, 'QuickScan', NOW)


def test_only_unique_terminal_evidence_can_complete():
    s, a = service()
    s.launch(s.prepare('QuickScan'), baseline())
    a.process.code = 0
    assert s.observe(baseline()).state == 'unknown'
    read = replace(baseline(), events=(event(1, 'one', 'started'), event(2, 'one', 'finished')))
    assert s.observe(read).state == 'finished'


def test_competing_scan_events_are_not_attributed():
    s, a = service()
    s.launch(s.prepare('QuickScan'), baseline())
    a.process.code = 0
    read = replace(baseline(), events=(event(1, 'other', 'started'), event(2, 'one', 'started'),
                                      event(3, 'one', 'finished')))
    assert s.observe(read).state == 'unknown'


def test_log_rollover_makes_outcome_unknown():
    s, a = service()
    old = replace(baseline(), events=(event(90, 'old', 'finished'),))
    s.launch(s.prepare('QuickScan'), old)
    a.process.code = 0
    assert s.observe(replace(baseline(), events=(event(1, 'one', 'finished'),))).state == 'unknown'


def test_nonzero_exit_after_launch_is_not_retried():
    s, a = service()
    s.launch(s.prepare('QuickScan'), baseline())
    a.process.code = 1
    assert s.observe(baseline()).state == 'unknown'
    with pytest.raises(ValueError):
        s.prepare('QuickScan')
    assert a.calls == ['QuickScan']


def test_detach_does_not_wait_or_terminate():
    s, a = service()
    s.launch(s.prepare('QuickScan'), baseline())
    s.detach()  # Process intentionally provides no wait/kill/terminate methods.
    with pytest.raises(ValueError):
        s.prepare('QuickScan')


def test_production_adapter_cannot_launch():
    from dekko_tools.services.windows_defender import WindowsDefenderAdapter
    adapter = WindowsDefenderAdapter()
    with pytest.raises(RuntimeError):
        adapter.launch_scan('QuickScan')


@pytest.mark.parametrize('previous_success', [False, True])
def test_launch_exception_never_uses_old_process_or_becomes_requesting(previous_success):
    s, a = service()
    read = baseline()
    if previous_success:
        s.launch(s.prepare('QuickScan'), read)
        a.process.code = 0
        read = replace(read, events=(event(1, 'old', 'started'), event(2, 'old', 'finished')))
        assert s.observe(read).state == 'finished'
    def failed(kind):
        raise OSError('Submission may already have occurred')
    a.launch_scan = failed
    with pytest.raises(OSError):
        s.launch(s.prepare('QuickScan'), read)
    assert s.observe(read).state == 'unknown'
    read = replace(read, events=read.events + (event(3, 'other', 'started'), event(4, 'other', 'finished')))
    assert s.observe(read).state == 'unknown'
    assert not s.eligible(read)
