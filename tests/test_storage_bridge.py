from PySide6.QtCore import QUrl
from dekko_tools.bridge.storage import StorageBridge
from dekko_tools.safety.storage_policy import StoragePolicy


def test_scan_browse_and_exclude(qtbot, tmp_path):
    (tmp_path / 'a').write_text('a')
    (tmp_path / 'folder').mkdir()
    (tmp_path / 'folder' / 'b').write_text('bbbb')
    bridge = StorageBridge(policy_factory=lambda: StoragePolicy(), drive_provider=lambda: ())
    try:
        bridge.setFolderRoot(QUrl.fromLocalFile(str(tmp_path)))
        bridge.startScan()
        qtbot.waitUntil(lambda: not bridge.busy and not bridge.projectionBusy)
        root_id = bridge.model.rows[0]['nodeId']
        bridge.setChecked(root_id, True)
        qtbot.waitUntil(lambda: not bridge.projectionBusy)
        assert bridge.selectedBytesText == '5 bytes'
        bridge.openDirectory(root_id)
        qtbot.waitUntil(lambda: not bridge.projectionBusy)
        assert bridge.model.rows[0]['name'] == 'folder'
        file_id = bridge.model.rows[1]['nodeId']
        bridge.setChecked(file_id, False)
        qtbot.waitUntil(lambda: not bridge.projectionBusy)
        bridge.showReview()
        qtbot.waitUntil(lambda: not bridge.projectionBusy)
        assert bridge.reviewModel.rowCount() == 1
        assert bridge.selectedCount == 1
    finally:
        bridge.shutdown()


def test_large_projection_keeps_event_loop_alive(qtbot):
    from pathlib import Path
    from PySide6.QtCore import QTimer
    from dekko_tools.services.storage_models import StorageNode, StorageProgress, StorageSnapshot
    from dekko_tools.core.storage_selection import StorageSelection
    root = StorageNode('r', None, Path('/r'), 'directory', (1, 1), 99999, 0, True, '', True, 99999)
    leaves = tuple(StorageNode(str(i), 'r', Path('/r') / str(i), 'file', (1, i + 2), 1, 0, True, '', True, 1)
                   for i in range(99999))
    snapshot = StorageSnapshot('g', ('r',), (root, *leaves),
                               (('r', tuple(n.id for n in leaves)), *((n.id, ()) for n in leaves)),
                               StorageProgress('t'), 'COMPLETE')
    bridge = StorageBridge()
    timer = QTimer()
    beats = []
    timer.setInterval(1)
    timer.timeout.connect(lambda: beats.append(1))
    try:
        bridge._selection = StorageSelection(snapshot)
        timer.start()
        bridge.setChecked('r', True)
        qtbot.waitUntil(lambda: not bridge.projectionBusy, timeout=10000)
        assert bridge.selectedCount == 99999
        assert len(beats) > 0
    finally:
        timer.stop()
        bridge.shutdown()


def test_exact_review_updates_after_selection_change(qtbot, tmp_path):
    (tmp_path / 'a').write_text('a')
    bridge = StorageBridge(policy_factory=lambda: StoragePolicy())
    try:
        bridge.setFolderRoot(QUrl.fromLocalFile(str(tmp_path)))
        bridge.startScan()
        qtbot.waitUntil(lambda: not bridge.busy and not bridge.projectionBusy)
        root = bridge.model.rows[0]['nodeId']
        bridge.setChecked(root, True)
        qtbot.waitUntil(lambda: not bridge.projectionBusy)
        bridge.showReview()
        qtbot.waitUntil(lambda: not bridge.projectionBusy)
        assert bridge.reviewModel.rowCount() == 1
        bridge.setChecked(root, False)
        qtbot.waitUntil(lambda: not bridge.projectionBusy)
        assert bridge.selectedCount == 0 and bridge.reviewModel.rowCount() == 0
    finally:
        bridge.shutdown()


def test_recovery_export_is_frozen_and_stale_scan_is_unusable(qtbot, tmp_path):
    import pytest
    (tmp_path / 'a').write_text('a')
    bridge = StorageBridge(policy_factory=lambda: StoragePolicy())
    try:
        bridge.setFolderRoot(QUrl.fromLocalFile(str(tmp_path)))
        bridge.startScan()
        qtbot.waitUntil(lambda: not bridge.busy and not bridge.projectionBusy)
        bridge.setChecked(bridge.model.rows[0]['nodeId'], True)
        qtbot.waitUntil(lambda: not bridge.projectionBusy)
        snapshot, review, revision = bridge.exportRecoveryReview()
        assert len(review.file_ids) == 1
        bridge.invalidateAfterRecovery()
        with pytest.raises(ValueError):
            bridge.exportRecoveryReview()
        assert bridge.model.rowCount() == 1
        assert len(review.file_ids) == 1 and snapshot.generation == review.generation
    finally:
        bridge.shutdown()
