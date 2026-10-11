import os

import pytest

from dekko_tools.services.windows_drives import discover_drives
from dekko_tools.safety.storage_policy import StoragePolicy, coalesce_roots, make_storage_policy


def test_alias_coalescing(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    p = StoragePolicy(canonical=lambda path: '/volume/root')
    assert coalesce_roots((a, b), p) == (a,)


def test_platform_discovery():
    if os.name != 'nt':
        with pytest.raises(OSError):
            discover_drives()
    else:
        drives = discover_drives()
        assert drives and all(d.kind in ('fixed', 'removable') for d in drives)
        assert any(d.ready for d in drives)


@pytest.mark.skipif(os.name != 'nt', reason='Windows known folders')
def test_native_protection():
    p = make_storage_policy()
    assert p.protection_ready
    assert p.protected
    assert all(not p.eligibility(root, 'directory')[0] for root in p.protected)
