import os
import pytest


@pytest.mark.skipif(os.name != "nt", reason="Installed Edge fixture runs on Windows")
def test_browser_fixture_with_installed_edge():
    from dekko_tools.messenger_fixture_check import run_check

    assert run_check() == 0
