"""Shared read-only file policy and containing-folder validation."""
import sys
from pathlib import Path

from platformdirs import user_config_path, user_log_path

from ..safety.windows_paths import windows_policy
from ..services.filesystem import fingerprint


def policy_factory(settings):
    exclusions = tuple(Path(p) for p in settings.exclusions)
    app_paths = (Path(__file__).parents[1], user_config_path('DekkoTools', appauthor=False),
                 user_log_path('DekkoTools', appauthor=False))
    if getattr(sys, 'frozen', False):
        app_paths = (*app_paths, Path(sys.executable).parent)
    return lambda: windows_policy(exclusions, app_paths)


def validated_parent(entry, root, policy):
    policy.validate_root(root)
    info, reason = policy.inspect(entry.path, root)
    if reason or info is None or fingerprint(info) != (entry.identity, entry.logical_bytes, entry.modified_ns):
        raise ValueError('File changed or unavailable.')
    policy.validate_root(entry.path.parent)
    return entry.path.parent
