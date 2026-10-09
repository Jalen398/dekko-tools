from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from dekko_tools.safety.paths import PathPolicy, contains, unsafe_attributes
from dekko_tools.services.file_models import ScanQuery


def test_containment_is_component_aware():
    assert contains('c:/WINDOWS/System32', 'C:/Windows', windows=True)
    assert not contains('C:/Windows.old', 'C:/Windows', windows=True)
    assert not contains('C:/Windows/../Users', 'C:/Windows', windows=True)


@pytest.mark.parametrize('path', ['\\\\server\\share', '\\\\?\\C:\\data', '\\\\.\\C:', 'C:relative', 'C:/data:stream', 'C:/data/../Windows', 'C:/PROGRA~1', 'C:/Windows.'])
def test_namespace_and_unc_rejected(path):
    with pytest.raises(ValueError):
        PathPolicy(windows=True).normalize(path)


def test_protected_root_and_descendant(tmp_path):
    protected = tmp_path / 'protected'
    protected.mkdir()
    p = PathPolicy(protected=(protected,))
    assert p.check(protected / 'x', tmp_path) == 'protected'
    with pytest.raises(ValueError):
        p.validate_root(protected)
    assert p.validate_root(tmp_path) == tmp_path


def test_exclusion_cannot_be_overridden(tmp_path):
    p = PathPolicy(exclusions=(tmp_path,))
    with pytest.raises(ValueError):
        p.validate_root(tmp_path)


def test_link_in_root_ancestry(tmp_path):
    target = tmp_path / 'target'
    target.mkdir()
    link = tmp_path / 'alias'
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip('Link creation unavailable')
    with pytest.raises(ValueError):
        PathPolicy().validate_root(link)


@pytest.mark.parametrize('attrs', [0x400, 0x1000, 0x40000, 0x400000])
def test_unsafe_windows_attributes(attrs):
    assert unsafe_attributes(SimpleNamespace(st_mode=0, st_file_attributes=attrs))


@pytest.mark.parametrize('kwargs', [dict(minimum_bytes=-1), dict(minimum_bytes=20, maximum_bytes=2), dict(modified_after=datetime(2020, 1, 1)), dict(modified_after=datetime(2024, 1, 1, tzinfo=timezone.utc), modified_before=datetime(2020, 1, 1, tzinfo=timezone.utc)), dict(subfolder='../escape')])
def test_invalid_query_bounds(tmp_path, kwargs):
    with pytest.raises(ValueError):
        ScanQuery(root=tmp_path, **kwargs)


def test_query_defaults(tmp_path):
    q = ScanQuery(root=tmp_path)
    assert q.minimum_bytes == 100 * 1024**2
    assert q.extensions == ()
    assert isinstance(q.root, Path)
