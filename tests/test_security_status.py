import json
from datetime import datetime, timezone
from threading import Event

import pytest

NOW = datetime(2026, 10, 22, tzinfo=timezone.utc)


def test_unknown_fields_never_become_enabled():
    from dekko_tools.services.windows_defender import parse_status
    result = parse_status(b'{"RealTimeProtectionEnabled":"false","AntivirusEnabled":false}', NOW)
    assert result.service_enabled is None
    assert result.realtime_enabled is None
    assert result.antivirus_enabled is False


@pytest.mark.parametrize('value', [None, '', '1601-01-01T00:00:00Z', '2027-01-01T00:00:00Z',
                                   '2026-10-20T00:00:00', 1])
def test_status_rejects_invalid_dates_and_types(value):
    from dekko_tools.services.windows_defender import parse_status
    result = parse_status(json.dumps({'QuickScanEndTime': value}).encode(), NOW)
    assert result.quick_completed is None


def test_status_preserves_valid_values():
    from dekko_tools.services.windows_defender import parse_status
    result = parse_status(b'{"AMServiceEnabled":true,"AMRunningMode":"Passive",'
                          b'"QuickScanEndTime":"2026-10-21T12:00:00+08:00"}', NOW)
    assert result.service_enabled is True
    assert result.mode == 'Passive'
    assert result.quick_completed.hour == 4


@pytest.mark.parametrize('payload', [b'[]', b'null', b'bad', b' ' * (256 * 1024 + 1)],
                         ids=['array', 'null', 'invalid', 'oversize'])
def test_query_payload_is_bounded_and_structured(payload):
    from dekko_tools.services.windows_defender import parse_status
    with pytest.raises(ValueError):
        parse_status(payload, NOW)


def test_unverified_events_do_not_claim_coverage():
    from dekko_tools.services.windows_defender import WindowsDefenderAdapter
    adapter = WindowsDefenderAdapter()
    adapter._read_status = lambda cancel: b'{"AMServiceEnabled":true}'
    result = adapter.read(Event())
    assert result.protection.service_enabled is True
    assert not result.events_complete
    assert not adapter.scan_capable


def test_read_query_uses_explicit_bounds(monkeypatch):
    from dekko_tools.services import windows_defender as module
    from pathlib import Path
    calls = []
    monkeypatch.setattr(module, 'system_directory', lambda: Path('C:/Windows/System32'))
    def run(argv, cancel, **kwargs):
        calls.append((argv, kwargs))
        return b'{}'
    monkeypatch.setattr(module, 'bounded_output', run)
    module.WindowsDefenderAdapter()._read_status(Event())
    argv, kwargs = calls[0]
    assert kwargs == {'timeout': 15, 'max_bytes': 256 * 1024}
    assert '-NoProfile' in argv and '-NonInteractive' in argv
    assert 'Start-MpScan' not in argv[-1]


def test_windows_security_handoff_uses_documented_fixed_uri(monkeypatch):
    from types import SimpleNamespace
    from dekko_tools.services import windows_defender as module
    calls = []
    monkeypatch.setattr(module, 'os', SimpleNamespace(name='nt', startfile=calls.append))
    assert module.WindowsDefenderAdapter().open_windows_security()
    assert calls == ['ms-settings:windowsdefender']


def test_windows_security_missing_handler_returns_failure(monkeypatch):
    from types import SimpleNamespace
    from dekko_tools.services import windows_defender as module
    def unavailable(uri):
        raise OSError('Missing handler')
    monkeypatch.setattr(module, 'os', SimpleNamespace(name='nt', startfile=unavailable))
    assert not module.WindowsDefenderAdapter().open_windows_security()
