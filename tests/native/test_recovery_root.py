import os
import subprocess
import sys

import pytest

from dekko_tools.safety.recovery_root import register_recovery_root, RecoveryMutex

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows recovery permissions')


def test_private_root_registration_is_stable(tmp_path):
    root = register_recovery_root(tmp_path / 'private')
    assert root.path.name == 'objects'
    assert register_recovery_root(tmp_path / 'private') == root


def test_existing_unregistered_root_is_not_adopted(tmp_path):
    location = tmp_path / 'existing'
    location.mkdir()
    (location / 'unrelated.txt').write_text('keep')
    with pytest.raises(ValueError):
        register_recovery_root(location)
    assert (location / 'unrelated.txt').read_text() == 'keep'


def test_another_process_cannot_acquire_recovery_mutex(tmp_path):
    root = register_recovery_root(tmp_path / 'private')
    code = '''
from pathlib import Path
import sys
from dekko_tools.services.recovery_models import RecoveryRoot
from dekko_tools.safety.recovery_root import RecoveryMutex
root=RecoveryRoot(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]))
try:
    with RecoveryMutex(root):
        raise SystemExit(7)
except RuntimeError:
    pass
'''
    with RecoveryMutex(root):
        result = subprocess.run([sys.executable, '-c', code, str(root.path), root.volume_id, str(root.file_id)],
                                timeout=15, capture_output=True)
    assert result.returncode == 0, result.stderr


def test_explicit_private_permissions_diagnostic(tmp_path):
    from dekko_tools.safety.recovery_root import SecurityApi
    security = SecurityApi()
    path = tmp_path / 'descriptor-fixture'
    security.create_directory(path)
    try:
        security.verify(path)
    except ValueError:
        pytest.fail(security.last_descriptor)


def test_replaced_root_is_not_adopted(tmp_path):
    from dekko_tools.safety.recovery_root import SecurityApi
    root = register_recovery_root(tmp_path / 'private')
    root.path.rename(root.path.with_name('old-objects'))
    SecurityApi().create_directory(root.path)
    with pytest.raises(ValueError):
        register_recovery_root(root.path.parent)


def test_reparse_ancestor_is_rejected(tmp_path):
    target = tmp_path / 'real'
    target.mkdir()
    link = tmp_path / 'alias'
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip('Host cannot create symlinks')
    with pytest.raises(ValueError):
        register_recovery_root(link / 'private')
    assert list(target.iterdir()) == []


def test_profile_reparse_ancestor_rejected_with_separate_localappdata(tmp_path):
    from dekko_tools.safety.recovery_root import validate_known_roots
    from dekko_tools.safety.windows_recovery import NativeRecoveryApi
    parent = tmp_path / 'profiles'
    parent.mkdir()
    (parent / 'profile').mkdir()
    local = tmp_path / 'separate-local'
    local.mkdir()
    alias = tmp_path / 'alias'
    try:
        alias.symlink_to(parent, target_is_directory=True)
    except OSError:
        pytest.skip('Host cannot create symlinks')
    with pytest.raises(ValueError):
        with validate_known_roots(NativeRecoveryApi(), local, alias / 'profile'):
            pytest.fail('Reparse profile must not reach registration')
    assert list(local.iterdir()) == []
