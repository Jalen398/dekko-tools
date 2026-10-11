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
