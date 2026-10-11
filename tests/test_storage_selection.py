import pytest
from dekko_tools.core.storage_selection import StorageSelection
from test_storage_inventory import scan


def test_nested_exclusion_and_review(tmp_path):
    (tmp_path / 'a').write_bytes(b'a' * 10)
    (tmp_path / 'folder').mkdir()
    (tmp_path / 'folder' / 'b').write_bytes(b'b' * 30)
    snapshot = scan(tmp_path)
    model = StorageSelection(snapshot)
    root = snapshot.roots[0]
    file_a = next(n.id for n in snapshot.nodes if n.path.name == 'a')
    assert model.set_checked(root, True).logical_bytes == 40
    assert model.set_checked(file_a, False).logical_bytes == 30
    assert model.review().file_ids == (next(n.id for n in snapshot.nodes if n.path.name == 'b'),)
    (tmp_path / 'new').write_text('do not select')
    assert model.review().logical_bytes == 30
    assert model.set_checked(root, False).logical_bytes == 0
    with pytest.raises(ValueError):
        model.set_checked('stale', True)
