import os
import pytest


@pytest.mark.skipif(os.name != "nt", reason="Installed Edge fixture runs on Windows")
def test_browser_fixture_with_installed_edge():
    from dekko_tools.messenger_fixture_check import run_check

    assert run_check() == 0


def test_fixture_handler_accepts_request_without_replacing_html():
    from dekko_tools.messenger_fixture_check import fixture_handler

    class Route:
        def fulfill(self, **kwargs):
            self.body = kwargs["body"]

    route = Route()
    fixture_handler("<main>fixture</main>")(route, object())
    assert route.body == "<main>fixture</main>"
