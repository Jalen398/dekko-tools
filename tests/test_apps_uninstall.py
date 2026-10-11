from dataclasses import replace

import pytest

from dekko_tools.services.app_models import AppRecord
from dekko_tools.services.app_uninstall import UninstallService

APP = AppRecord('id', 'Example', '', 'user', 'desktop:user:64', 100, None, (),
                False, 'version1', 'windows_settings')


class Adapter:
    def __init__(self):
        self.app = APP
        self.launches = []
    def resolve(self, app_id):
        return self.app
    def launch(self, app):
        self.launches.append(app)
        return 'launched'


def test_confirmation_is_required_one_use_and_revalidated():
    adapter = Adapter()
    service = UninstallService(adapter)
    intent = service.prepare('id')
    assert not adapter.launches
    with pytest.raises(ValueError):
        service.launch(intent, 'wrong')
    assert not adapter.launches
    intent = service.prepare('id')
    service.launch(intent, intent.confirmation_token)
    assert len(adapter.launches) == 1
    with pytest.raises(ValueError):
        service.launch(intent, intent.confirmation_token)
    intent = service.prepare('id')
    adapter.app = replace(APP, registration_fingerprint='changed')
    with pytest.raises(ValueError):
        service.launch(intent, intent.confirmation_token)
    assert len(adapter.launches) == 1


def test_protected_and_cancelled_intent_cannot_launch():
    adapter = Adapter()
    service = UninstallService(adapter)
    intent = service.prepare('id')
    service.cancel()
    with pytest.raises(ValueError):
        service.launch(intent, intent.confirmation_token)
    adapter.app = replace(APP, protected=True)
    with pytest.raises(ValueError):
        service.prepare('id')
    assert not adapter.launches


def test_launch_is_not_removal_and_partial_discovery_is_unknown():
    adapter = Adapter()
    service = UninstallService(adapter)
    intent = service.prepare('id')
    service.launch(intent, intent.confirmation_token)
    assert service.verify(intent).state == 'still_installed'
    adapter.app = None
    assert service.verify(intent).state == 'removed'
    def unavailable(app_id):
        raise RuntimeError('partial inventory')
    adapter.resolve = unavailable
    assert service.verify(intent).state == 'unable_to_verify'


def test_native_adapter_never_executes_registry_commands(monkeypatch):
    import os
    from dekko_tools.services.app_uninstall import WindowsUninstallAdapter
    calls = []
    monkeypatch.setattr(os, 'startfile', lambda url: calls.append(url), raising=False)
    WindowsUninstallAdapter().launch(APP)
    assert calls == ['ms-settings:appsfeatures']


def test_cancel_during_revalidation_prevents_late_launch():
    from threading import Event, Thread
    adapter = Adapter()
    service = UninstallService(adapter)
    intent = service.prepare('id')
    entered, release = Event(), Event()
    def slow_resolve(app_id):
        entered.set()
        release.wait(2)
        return APP
    adapter.resolve = slow_resolve
    errors = []
    def launch():
        try:
            service.launch(intent, intent.confirmation_token)
        except ValueError:
            errors.append('cancelled')
    thread = Thread(target=launch)
    thread.start()
    assert entered.wait(1)
    service.cancel()
    release.set()
    thread.join(2)
    assert not adapter.launches
    assert errors == ['cancelled']
