from datetime import datetime, timezone
from threading import Event

from dekko_tools.safety.paths import PathPolicy
from dekko_tools.services.file_models import ScanQuery
from dekko_tools.services.large_files import scan_large_files


def run(root, **kwargs):
    return scan_large_files("id", ScanQuery(root, **kwargs), PathPolicy(), Event(), lambda e: True)


def test_numeric_order_and_filters(tmp_path):
    for name, size in [("a", 2), ("b", 20), ("c", 200)]:
        (tmp_path / name).write_bytes(b"x" * size)
    r = run(tmp_path, minimum_bytes=20, maximum_bytes=200)
    assert [e.logical_bytes for e in r.entries] == [200, 20]
    assert r.outcome == "SCAN COMPLETE"


def test_extensionless_and_casefolded_filters(tmp_path):
    (tmp_path / "x.MP4").write_text("x")
    (tmp_path / "bare").write_text("x")
    assert len(run(tmp_path, minimum_bytes=0).entries) == 2
    assert len(run(tmp_path, minimum_bytes=0, extensions=(".mp4",)).entries) == 1


def test_date_boundaries(tmp_path):
    import os

    p = tmp_path / "file"
    p.write_text("x")
    timestamp = 1700000000
    os.utime(p, (timestamp, timestamp))
    date = datetime.fromtimestamp(timestamp, timezone.utc)
    assert len(run(tmp_path, minimum_bytes=0, modified_after=date, modified_before=date).entries) == 1


def test_cancel_preserves_partial_results(tmp_path):
    for i in range(4):
        (tmp_path / str(i)).write_text("x")
    cancel = Event()

    def emit(e):
        if e.kind == "batch":
            cancel.set()
        return True

    r = scan_large_files("id", ScanQuery(tmp_path, minimum_bytes=0), PathPolicy(), cancel, emit, batch_size=1)
    assert r.outcome == "CANCELLED"
    assert len(r.entries) == 1


def test_limit_is_explicit(tmp_path):
    for i in range(5):
        (tmp_path / str(i)).write_text("x")
    r = scan_large_files(
        "id", ScanQuery(tmp_path, minimum_bytes=0), PathPolicy(), Event(), lambda e: True, max_entries=3
    )
    assert len(r.entries) == 3
    assert r.outcome == "RESULT LIMIT REACHED"
