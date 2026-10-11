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
