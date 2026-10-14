from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from dekko_tools.safety.recovery_root import validate_known_roots


class FakeApi:
    def __init__(self, profile, blocked=None, separate=False):
        self.profile, self.blocked, self.separate = profile, blocked, separate
        self.opened_paths = []
    @contextmanager
    def opened(self, path, directory=False):
        self.opened_paths.append(path)
        if path == self.blocked:
            raise ValueError('Reparse ancestor')
        yield path
    def stamp(self, handle):
        return SimpleNamespace(volume_id='other' if self.separate and handle == self.profile else 'volume')


def test_profile_ancestors_are_validated_before_storage_creation(tmp_path):
    profile = tmp_path / 'alias' / 'profile'
    local = tmp_path / 'separate-local'
    api = FakeApi(profile, blocked=profile.parent)
    with pytest.raises(ValueError, match='Reparse'):
        with validate_known_roots(api, local, profile):
            pass
    assert profile.parent in api.opened_paths
    assert not (local / 'DekkoTools').exists()


def test_redirected_localappdata_volume_is_rejected(tmp_path):
    profile, local = tmp_path / 'profile', tmp_path / 'local'
    with pytest.raises(ValueError, match='profile volume'):
        with validate_known_roots(FakeApi(profile, separate=True), local, profile):
            pass
