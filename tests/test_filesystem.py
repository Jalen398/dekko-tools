import os
from threading import Event

import pytest

from dekko_tools.safety.paths import PathPolicy
from dekko_tools.services.file_models import ScanQuery
from dekko_tools.services.large_files import scan_large_files


def scan(root, **kwargs):
    return scan_large_files(
        "test", ScanQuery(root, minimum_bytes=0), PathPolicy(), Event(), lambda e: True, **kwargs
    )


def test_hardlinks_count_once(tmp_path):
    a = tmp_path / "a"
    a.write_bytes(b"1234")
    os.link(a, tmp_path / "b")
    result = scan(tmp_path)
    assert len(result.entries) == 1
    assert result.logical_bytes == 4
    assert dict(result.skip_counts)["hard-link"] == 1


def test_link_not_followed(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "file").write_text("abc")
    root = tmp_path / "root"
    root.mkdir()
    try:
        (root / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Symlinks unavailable")
    assert scan(root).entries == ()


def test_permission_failure_preserves_other_results(tmp_path, monkeypatch):
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    (tmp_path / "good").write_text("yes")
    original = os.scandir

    def guarded(path):
        if path == blocked:
            raise PermissionError()
        return original(path)

    monkeypatch.setattr(os, "scandir", guarded)
    result = scan(tmp_path)
    assert len(result.entries) == 1
    assert result.outcome == "COMPLETED WITH SKIPS"


def test_changed_file_skipped(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace

    a = tmp_path / "a"
    a.write_text("abc")
    original = Path.lstat
    count = 0

    def changing(path):
        nonlocal count
        value = original(path)
        if path == a:
            count += 1
            if count > 1:
                return SimpleNamespace(
                    st_mode=value.st_mode,
                    st_dev=value.st_dev,
                    st_ino=value.st_ino,
                    st_size=value.st_size + 1,
                    st_mtime_ns=value.st_mtime_ns,
                )
        return value

    monkeypatch.setattr(Path, "lstat", changing)
    result = scan(tmp_path)
    assert not result.entries
    assert dict(result.skip_counts)["changed"] == 1


def test_missing_identity_is_explicit(tmp_path, monkeypatch):
    from dekko_tools.services import filesystem

    (tmp_path / "a").write_text("abc")
    monkeypatch.setattr(filesystem, "identity", lambda info: None)
    assert scan(tmp_path).entries[0].identity is None


def test_deep_tree_is_iterative(tmp_path):
    p = tmp_path
    for _ in range(60):
        p = p / "x"
        p.mkdir()
    (p / "file").write_text("data")
    assert len(scan(tmp_path).entries) == 1


def test_work_and_directory_limits(tmp_path):
    for i in range(4):
        (tmp_path / str(i)).mkdir()
    result = scan(tmp_path, max_pending=2)
    assert result.outcome == "RESULT LIMIT REACHED"
    assert result.progress.limit_reason == "pending-directories"
    assert scan(tmp_path, max_inspected=2).outcome == "RESULT LIMIT REACHED"


@pytest.mark.parametrize('replace_at', ['open', 'child_metadata'])
def test_directory_replacement_is_skipped(tmp_path, monkeypatch, replace_at):
    root = tmp_path / 'scope'
    replacement = tmp_path / 'replacement'
    root.mkdir()
    replacement.mkdir()
    (root / 'same.txt').write_text('original')
    (replacement / 'same.txt').write_text('different contents')
    original_scandir = os.scandir
    original_inspect = PathPolicy.inspect
    swapped = False

    def swap():
        nonlocal swapped
        if not swapped:
            root.rename(tmp_path / 'old-scope')
            replacement.rename(root)
            swapped = True

    def opening(path):
        if path == root and replace_at == 'open':
            swap()
        return original_scandir(path)

    def inspecting(self, path, scan_root):
        if path == root / 'same.txt' and replace_at == 'child_metadata':
            swap()
        return original_inspect(self, path, scan_root)

    monkeypatch.setattr(os, 'scandir', opening)
    monkeypatch.setattr(PathPolicy, 'inspect', inspecting)
    result = scan(root)
    assert not result.entries
    assert result.outcome == 'COMPLETED WITH SKIPS'
    assert dict(result.skip_counts)['changed'] >= 1
