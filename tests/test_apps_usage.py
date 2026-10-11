from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Event

from dekko_tools.services.app_models import AppRecord
from dekko_tools.services.app_usage import UsageEvidence, format_usage, match_usage
from dekko_tools.services.windows_app_usage import collect_usage

NOW = datetime(2026, 10, 11, tzinfo=timezone.utc)
APP = AppRecord('id', 'App', '', 'user', 'desktop', None, None,
                (r'C:\Apps\app.exe',), False, 'fingerprint', 'windows_settings')


def test_verified_exact_path_and_elapsed():
    evidence = UsageEvidence(r'c:\apps\APP.exe', NOW - timedelta(days=12), 'verified fixture', 'verified')
    usage = match_usage((APP,), (evidence,), NOW)[0]
    row, details = format_usage(usage, NOW)
    assert row == 'Last recorded open: 12 days ago'
    assert 'verified fixture' in details


def test_shared_paths_or_unverified_evidence_are_unknown():
    evidence = UsageEvidence(APP.executable_paths[0], NOW, 'fixture', 'verified')
    apps = (APP, replace(APP, app_id='other'))
    assert all(u.opened_at_utc is None for u in match_usage(apps, (evidence,), NOW))
    weak = replace(evidence, confidence='guess')
    assert match_usage((APP,), (weak,), NOW)[0].opened_at_utc is None


def test_missing_future_and_naive_dates_are_unknown():
    for evidence in ((), (UsageEvidence(APP.executable_paths[0], NOW + timedelta(days=1), 'fixture', 'verified'),),
                     (UsageEvidence(APP.executable_paths[0], NOW.replace(tzinfo=None), 'fixture', 'verified'),)):
        usage = match_usage((APP,), evidence, NOW)[0]
        assert format_usage(usage, NOW)[0] == 'Unknown'


def test_clock_reversal_and_unsupported_collector():
    evidence = UsageEvidence(APP.executable_paths[0], NOW, 'fixture', 'verified')
    usage = match_usage((APP,), (evidence,), NOW)[0]
    assert format_usage(usage, NOW - timedelta(seconds=1))[0] == 'Unknown'
    assert collect_usage(Event()) == ()
