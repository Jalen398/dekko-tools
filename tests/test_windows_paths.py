import os
import subprocess
from pathlib import Path
from threading import Event

import pytest

from dekko_tools.safety.windows_paths import windows_policy
from dekko_tools.safety.paths import PathPolicy
from dekko_tools.services.file_models import ScanQuery
from dekko_tools.services.large_files import scan_large_files


@pytest.mark.skipif(os.name != 'nt', reason='Real Windows known-folder APIs')
def test_real_windows_protected_folders():
    policy = windows_policy((), ())
    assert len(policy.protected) >= 4
    for path in policy.protected:
        assert policy.check(path, Path(path.anchor)) == 'protected'


def test_non_windows_unavailable():
    if os.name == 'nt':
        pytest.skip('Non-Windows capability')
    with pytest.raises(OSError):
        windows_policy((), ())


@pytest.mark.skipif(os.name != 'nt', reason='Real Windows NTFS junction')
def test_windows_junction_not_traversed(tmp_path):
    root, target = tmp_path / 'scope', tmp_path / 'outside'
    root.mkdir()
    target.mkdir()
    (target / 'private.txt').write_text('outside scan scope')
    link = root / 'junction'
    creation = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                              capture_output=True, text=True)
    if creation.returncode:
        pytest.skip('Junction creation not permitted on this runner filesystem')
    try:
        result = scan_large_files('junction', ScanQuery(root, minimum_bytes=0), PathPolicy(),
                                  Event(), lambda event: True)
        assert not result.entries
        assert dict(result.skip_counts).get('reparse') == 1
        with pytest.raises(ValueError):
            PathPolicy().validate_root(link)
    finally:
        link.rmdir()
