import os
from pathlib import Path

import pytest

from dekko_tools.safety.windows_paths import windows_policy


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
