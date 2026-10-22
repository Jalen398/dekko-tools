import os
from threading import Event
import pytest


@pytest.mark.skipif(os.name != 'nt', reason='Native Windows Defender status')
def test_native_status_returns_explicit_coverage():
    from dekko_tools.services.windows_defender import WindowsDefenderAdapter
    adapter = WindowsDefenderAdapter()
    result = adapter.read(Event())
    assert result.protection is not None or result.issue
    assert not adapter.scan_capable


@pytest.mark.skipif(os.name != 'nt', reason='Native detached process')
def test_detached_fixture_survives_parent_exit():
    from dekko_tools.security_fixture_check import run_check
    assert run_check() == 0
