from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from dekko_tools.services.recovery_models import FileStamp, RecoveryRoot


def test_stamp_is_immutable_and_rejects_invalid_size():
    stamp = FileStamp('1', 2, 3, 4, 5, 1)
    with pytest.raises(FrozenInstanceError):
        stamp.size = 4
    with pytest.raises(ValueError):
        FileStamp('1', 2, -1, 4, 5, 1)


def test_root_requires_absolute_location():
    with pytest.raises(ValueError):
        RecoveryRoot(Path('relative'), '1', 2)
