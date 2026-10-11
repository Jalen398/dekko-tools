from threading import Event

import pytest

from dekko_tools.services.windows_apps import discover_apps, resolve_app


class Adapter:
    def __init__(self, sources):
        self.data = sources

    def sources(self):
        return tuple(self.data)

    def entries(self, source, cancel):
        value = self.data[source]
        if isinstance(value, Exception):
            raise value
        yield from value


def entry(key='a', size=10, **extra):
    return {'identity': key, 'name': 'Same name', 'scope': 'user',
            'estimated_kib': size, **extra}


def test_sort_unknown_last_and_keep_same_name_versions():
    result = discover_apps(Event(), adapter=Adapter({'desktop:user:64': [
        entry('a', 10), entry('b', None), entry('c', 20), entry('a', 10)]}))
    assert result.complete
    assert [a.estimated_bytes for a in result.apps] == [20480, 10240, None]
    assert len({a.app_id for a in result.apps}) == 3
    assert all(a.name == 'Same name' for a in result.apps)


@pytest.mark.parametrize('size', [-1, True, '20', 2**64, 1.5])
def test_invalid_size_is_unknown(size):
    result = discover_apps(Event(), adapter=Adapter({'desktop:user:32': [entry(size=size)]}))
    assert result.apps[0].estimated_bytes is None


def test_scope_and_registry_view_are_distinct():
    sources = {f'desktop:{scope}:{view}': [entry(scope=scope)]
               for scope in ('user', 'machine') for view in ('32', '64')}
    result = discover_apps(Event(), adapter=Adapter(sources))
    assert len(result.apps) == 4


def test_partial_failure_and_resolve():
    adapter = Adapter({'desktop:user:64': [entry()], 'store': PermissionError()})
    result = discover_apps(Event(), adapter=adapter)
    assert not result.complete and result.issues
    assert resolve_app(result.apps[0].app_id, adapter=adapter) == result.apps[0]
    with pytest.raises(RuntimeError):
        resolve_app('absent', adapter=adapter)


def test_protected_package_and_missing_identity():
    result = discover_apps(Event(), adapter=Adapter({'store': [
        entry('package', None, protected=True), entry('', 2)]}))
    assert len(result.apps) == 1
    assert result.apps[0].action_kind == 'unavailable'
    assert not result.complete


def test_cancel_and_limit():
    cancel = Event()
    cancel.set()
    adapter = Adapter({'desktop:user:64': [entry('a'), entry('b')]})
    assert not discover_apps(cancel, adapter=adapter).complete
    result = discover_apps(Event(), adapter=adapter, max_records=1)
    assert len(result.apps) == 1 and not result.complete


def test_fingerprint_changes_when_registration_changes():
    first = discover_apps(Event(), adapter=Adapter({'desktop:user:64': [entry()]})).apps[0]
    second = discover_apps(Event(), adapter=Adapter({'desktop:user:64': [entry(version='2')]})).apps[0]
    assert first.app_id == second.app_id
    assert first.registration_fingerprint != second.registration_fingerprint


def test_command_output_limits_and_cancellation():
    import sys
    from dekko_tools.services.windows_apps import bounded_output
    assert bounded_output([sys.executable, '-c', 'print("ok")'], Event()).strip() == b'ok'
    with pytest.raises(ValueError, match='limit'):
        bounded_output([sys.executable, '-c', 'print("x" * 5000)'], Event(), max_bytes=100)
    cancel = Event()
    cancel.set()
    with pytest.raises(TimeoutError):
        bounded_output([sys.executable, '-c', 'import time; time.sleep(10)'], cancel)


@pytest.mark.skipif(__import__('os').name != 'nt', reason='Native Windows inventory')
def test_native_windows_sources():
    from dekko_tools.services.windows_apps import WindowsAppsAdapter
    adapter = WindowsAppsAdapter()
    assert 'store' in adapter.sources()
    result = discover_apps(Event(), max_records=20_000)
    assert result.generation
    assert len(result.apps) <= 20_000
    assert all(a.source in adapter.sources() for a in result.apps)


def test_version_and_native_identity_are_retained_for_confirmation():
    result = discover_apps(Event(), adapter=Adapter({'desktop:user:64': [
        entry('v1', version='1.0'), entry('v2', version='2.0')]}))
    assert {(app.native_identity, app.version) for app in result.apps} == {('v1', '1.0'), ('v2', '2.0')}
