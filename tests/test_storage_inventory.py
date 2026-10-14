from threading import Event

from dekko_tools.services.storage_models import StorageQuery
from dekko_tools.services.storage_inventory import scan_storage
from dekko_tools.safety.storage_policy import StoragePolicy


def scan(root, **kw):
    return scan_storage('test', StorageQuery((root,)), StoragePolicy(), Event(), lambda e: True, **kw)


def test_tree_totals_and_largest_first(tmp_path):
    (tmp_path / 'small').write_bytes(b'a' * 10)
    (tmp_path / 'big').mkdir()
    (tmp_path / 'big' / 'large').write_bytes(b'b' * 30)
    (tmp_path / 'empty').mkdir()
    result = scan(tmp_path)
    nodes = {n.id: n for n in result.nodes}
    root = nodes[result.roots[0]]
    assert root.logical_bytes == 40 and root.file_count == 2 and root.complete
    assert [nodes[i].path.name for i in dict(result.children)[root.id]] == ['big', 'small', 'empty']


def test_limit_and_cancel_are_partial(tmp_path):
    for i in range(8):
        (tmp_path / str(i)).write_text('x')
    r = scan(tmp_path, max_nodes=3)
    assert len(r.nodes) == 3
    assert not r.nodes[0].complete
    assert r.progress.limit_reason
    cancel = Event()
    cancel.set()
    r = scan_storage('cancel', StorageQuery((tmp_path,)), StoragePolicy(), cancel, lambda e: True)
    assert r.outcome == 'CANCELLED'
    assert not r.nodes[0].complete


def test_unavailable_target_does_not_discard_others(tmp_path):
    (tmp_path / 'a').write_text('123')
    r = scan_storage('id', StorageQuery((tmp_path, tmp_path.parent / 'missing-target')),
                     StoragePolicy(), Event(), lambda e: True)
    assert r.progress.skipped
    assert any(n.path.name == 'a' for n in r.nodes)
    assert any(not n.complete for n in r.nodes)


def test_hardlinks_count_logical_entries(tmp_path):
    import os
    (tmp_path / 'a').write_bytes(b'abc')
    os.link(tmp_path / 'a', tmp_path / 'b')
    assert scan(tmp_path).nodes[0].logical_bytes == 6


def test_overlapping_roots_and_global_bound(tmp_path):
    (tmp_path / 'sub').mkdir()
    (tmp_path / 'sub' / 'a').write_text('abc')
    r = scan_storage('id', StorageQuery((tmp_path, tmp_path / 'sub')), StoragePolicy(), Event(), lambda e: True)
    assert len(r.roots) == 1 and r.nodes[0].logical_bytes == 3
    r = scan(tmp_path, max_inspected=1)
    assert r.outcome == 'PARTIAL' and r.progress.inspected == 1
    assert not r.nodes[0].complete


def test_protected_files_visible_but_not_eligible(tmp_path):
    secret = tmp_path / 'protected'
    secret.mkdir()
    (secret / 'a').write_text('abc')
    r = scan_storage('id', StorageQuery((tmp_path,)), StoragePolicy(protected=(secret,)), Event(), lambda e: True)
    leaf = next(n for n in r.nodes if n.path.name == 'a')
    assert leaf.logical_bytes == 3 and not leaf.eligible


def test_symlink_is_skipped_and_coverage_partial(tmp_path):
    import pytest
    target = tmp_path / 'target'
    target.write_text('abc')
    try:
        (tmp_path / 'link').symlink_to(target)
    except OSError:
        pytest.skip('Links unavailable')
    r = scan(tmp_path)
    assert r.outcome == 'PARTIAL' and not r.nodes[0].complete
    assert all(n.path.name != 'link' for n in r.nodes)


def test_replaced_directory_is_not_enumerated(tmp_path):
    import os
    from unittest.mock import patch
    (tmp_path / 'folder').mkdir()
    (tmp_path / 'folder' / 'before').write_text('old')
    real_scandir = os.scandir
    def replace_after_root(path):
        result = real_scandir(path)
        if path == tmp_path / 'folder':
            path.rename(tmp_path / 'original')
            path.mkdir()
            (path / 'after').write_text('new')
        return result
    with patch('dekko_tools.services.storage_inventory.os.scandir', replace_after_root):
        r = scan(tmp_path)
    assert not r.nodes[0].complete
    assert not any(n.path.name == 'after' for n in r.nodes)


def test_roots_are_largest_first(tmp_path):
    small, large = tmp_path / 'small', tmp_path / 'large'
    small.mkdir()
    large.mkdir()
    (small / 'a').write_text('x')
    (large / 'b').write_text('x' * 100)
    r = scan_storage('id', StorageQuery((small, large)), StoragePolicy(), Event(), lambda e: True)
    nodes = {n.id: n for n in r.nodes}
    assert [nodes[i].path for i in r.roots] == [large, small]


def test_default_queue_does_not_stop_wide_folder_scan(tmp_path):
    # A wide directory must fit within the existing 100,000-node budget,
    # even when it exceeds the former independent 10,000-pending limit.
    for i in range(10_001):
        (tmp_path / str(i)).mkdir()
    (tmp_path / '0' / 'payload').write_bytes(b'abc')
    result = scan(tmp_path)
    assert result.outcome == 'COMPLETE'
    assert result.nodes[0].logical_bytes == 3
    assert result.nodes[0].file_count == 1
    assert result.nodes[0].complete
