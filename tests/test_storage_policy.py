from pathlib import Path

import pytest

from dekko_tools.safety.storage_policy import StoragePolicy, coalesce_roots


def test_inventory_can_read_protected_but_cannot_select(tmp_path):
    protected = tmp_path / 'protected'
    protected.mkdir()
    p = StoragePolicy(protected=(protected,))
    assert p.inspect(protected, tmp_path)[1] is None
    assert p.eligibility(protected, 'directory') == (False, 'protected')
    assert p.eligibility(tmp_path / 'ordinary', 'file')[0]


def test_unknown_protection_disables_selection(tmp_path):
    p = StoragePolicy(protection_ready=False)
    assert not p.eligibility(tmp_path, 'file')[0]


def test_root_and_profile_not_selectable(tmp_path):
    p = StoragePolicy(profiles=(tmp_path,))
    assert not p.eligibility(tmp_path, 'directory')[0]
    assert not p.eligibility(Path(tmp_path.anchor), 'directory')[0]


def test_overlaps_coalesced(tmp_path):
    child = tmp_path / 'child'
    child.mkdir()
    assert coalesce_roots((child, tmp_path, child), StoragePolicy()) == (tmp_path,)


def test_excluded_and_links_are_not_traversed(tmp_path):
    excluded = tmp_path / 'exclude'
    excluded.mkdir()
    p = StoragePolicy(exclusions=(excluded,))
    assert p.inspect(excluded, tmp_path)[1] == 'excluded'
    link = tmp_path / 'link'
    try:
        link.symlink_to(excluded, target_is_directory=True)
    except OSError:
        pytest.skip('Symlink unavailable')
    assert p.inspect(link, tmp_path)[1] in ('link', 'reparse')
