from dekko_tools.bridge.apps import AppsBridge
from dekko_tools.core.file_scan_coordinator import FileScanCoordinator
from dekko_tools.services.app_models import AppInventory
from test_apps_uninstall import APP, Adapter
from dekko_tools.services.app_uninstall import UninstallService


def test_inventory_selection_and_confirmation(qtbot, tmp_path):
    coordinator = FileScanCoordinator()
    adapter = Adapter()
    bridge = AppsBridge(coordinator=coordinator,
                        discovery=lambda cancel: AppInventory('g', (APP,), True, ()),
                        uninstaller=UninstallService(adapter), marker_path=tmp_path / 'marker')
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: not bridge.busy)
        assert bridge.model.rowCount() == 1
        bridge.selectApp(APP.app_id)
        assert bridge.selectedDetails['name'] == APP.name
        bridge.requestUninstall()
        qtbot.waitUntil(lambda: not bridge.busy)
        assert bridge.confirmationDetails and not adapter.launches
        bridge.confirmUninstall(bridge.confirmationDetails['token'])
        qtbot.waitUntil(lambda: not bridge.busy)
        assert bridge.uninstallActive and coordinator.busy
        assert len(adapter.launches) == 1
        bridge.finishUninstall()
        qtbot.waitUntil(lambda: not bridge.busy)
        assert not bridge.uninstallActive and not coordinator.busy
        assert 'still_installed' in bridge.notice
    finally:
        bridge.shutdown()
        coordinator.shutdown()


def test_failed_refresh_keeps_inventory_and_cancel_confirmation(qtbot, tmp_path):
    bridge = AppsBridge(discovery=lambda c: AppInventory('g', (APP,), True, ()),
                        uninstaller=UninstallService(Adapter()), marker_path=tmp_path / 'marker')
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: not bridge.busy)
        bridge.selectApp('id')
        def fail(cancel):
            raise OSError()
        bridge.discovery = fail
        bridge.refresh()
        qtbot.waitUntil(lambda: not bridge.busy)
        assert bridge.stale and bridge.model.rowCount() == 1
        bridge.requestUninstall()
        qtbot.waitUntil(lambda: not bridge.busy)
        bridge.cancelConfirmation()
        assert not bridge.confirmationDetails
    finally:
        bridge.shutdown()


def test_restart_marker_blocks_mutations_until_acknowledged(qtbot, tmp_path):
    marker = tmp_path / 'marker'
    marker.write_text('unfinished')
    coordinator = FileScanCoordinator()
    bridge = AppsBridge(coordinator=coordinator, marker_path=marker)
    try:
        assert coordinator.mutations_blocked
        assert not coordinator.busy
        bridge.acknowledgeInterruptedFlow()
        assert not coordinator.busy and not marker.exists()
    finally:
        bridge.shutdown()
        coordinator.shutdown()


def test_confirmation_uses_distinguishing_fresh_installation_metadata(qtbot, tmp_path):
    from dataclasses import replace
    first = replace(APP, native_identity='registration-v1', version='1.0')
    refreshed = replace(first, version='2.0', registration_fingerprint='version2')
    adapter = Adapter()
    adapter.app = refreshed
    bridge = AppsBridge(discovery=lambda c: AppInventory('g', (first,), True, ()),
                        uninstaller=UninstallService(adapter), marker_path=tmp_path / 'marker')
    try:
        bridge.refresh()
        qtbot.waitUntil(lambda: not bridge.busy)
        bridge.selectApp('id')
        bridge.requestUninstall()
        qtbot.waitUntil(lambda: not bridge.busy)
        assert bridge.selectedDetails['version'] == '1.0'
        assert bridge.confirmationDetails['version'] == '2.0'
        assert bridge.confirmationDetails['nativeIdentity'] == 'registration-v1'
        assert bridge.confirmationDetails['source'] == 'desktop:user:64'
        assert bridge.confirmationDetails['scope'] == 'user'
    finally:
        bridge.shutdown()
