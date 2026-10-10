from pathlib import Path
from threading import Event

from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QQmlApplicationEngine

from dekko_tools.app import Controller, qml_path
from dekko_tools.bridge.file_tools import FileToolsBridge
from dekko_tools.safety.paths import PathPolicy
from dekko_tools.services.file_models import ScanQuery
from dekko_tools.services.large_files import scan_large_files


def bridge():
    return FileToolsBridge(policy_factory=lambda: PathPolicy())


def start(b, root, minimum='0'):
    b.startScan(QUrl.fromLocalFile(str(root)), minimum, '', '', '', '', '')


def test_idle_has_no_fake_results(qtbot):
    b = bridge()
    assert b.model.rowCount() == 0
    assert b.state == 'READY TO SCAN'
    b.shutdown()


def test_invalid_input_prevents_scan(qtbot, tmp_path):
    b = bridge()
    start(b, tmp_path, '-1')
    assert not b.busy
    assert b.notice
    b.startScan(QUrl('https://example.com'), '0', '', '', '', '', '')
    assert not b.busy
    b.shutdown()


def test_filter_draft_does_not_relabel_results(qtbot, tmp_path):
    (tmp_path / 'a').write_text('abc')
    b = bridge()
    start(b, tmp_path)
    qtbot.waitUntil(lambda: not b.busy)
    summary = b.querySummary
    b.updateDraft('minimum', '100')
    assert b.querySummary == summary
    assert b.draft['minimum'] == '100'
    assert b.model.rowCount() == 1
    b.shutdown()


def test_completed_cancelled_and_limit_copy(qtbot, tmp_path):
    (tmp_path / 'a').write_text('abc')
    b = bridge()
    for cancel, limit, state in [(False, 10, 'SCAN COMPLETE'), (True, 10, 'CANCELLED'), (False, 1, 'RESULT LIMIT REACHED')]:
        event = Event()
        if cancel:
            event.set()
        result = scan_large_files('id', ScanQuery(tmp_path, minimum_bytes=0), PathPolicy(), event,
                                  lambda e: True, max_entries=limit)
        b._task_id = 'id'
        b._finished('id', result)
        assert b.state == state
    b.shutdown()


def test_selection_shows_full_path_and_open_folder_revalidates(qtbot, tmp_path):
    file = tmp_path / 'a'
    file.write_text('abc')
    opened = []
    b = FileToolsBridge(policy_factory=lambda: PathPolicy(), opener=lambda url: opened.append(url) or True)
    start(b, tmp_path)
    qtbot.waitUntil(lambda: not b.busy)
    b.selectRow(0)
    assert b.selectedDetails['path'] == str(file)
    b.openSelectedFolder()
    qtbot.waitUntil(lambda: len(opened) == 1)
    assert isinstance(opened[0], QUrl)
    assert Path(opened[0].toLocalFile()) == tmp_path
    file.unlink()
    b.openSelectedFolder()
    qtbot.waitUntil(lambda: b._open_task is None)
    assert len(opened) == 1
    assert b.notice
    b.shutdown()


def test_navigation_preserves_scan_and_narrow_layout_scrolls(qtbot, tmp_path):
    c = Controller(tmp_path / 'settings.json', start=False)
    (tmp_path / 'sample.zip').write_bytes(b'abc')
    c.fileTools._injected_policy = lambda: PathPolicy()
    c.fileTools.updateDraft('minimum', '250')
    c.selectModule('large_files')
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('backend', c)
    errors = []
    engine.warnings.connect(lambda ws: errors.extend(str(w) for w in ws))
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    assert engine.rootObjects(), errors
    window = engine.rootObjects()[0]
    window.resize(680, 360)
    start(c.fileTools, tmp_path)
    c.selectSuite('messenger')
    qtbot.waitUntil(lambda: not c.fileTools.busy)
    c.selectSuite('pc_tools')
    qtbot.wait(50)
    assert c.moduleId == 'large_files'
    assert c.fileTools.draft['minimum'] == '250'
    assert c.fileTools.model.rowCount() == 1
    assert c.fileTools.state == 'SCAN COMPLETE'
    scroll = window.findChild(QObject, 'mainContentScroll')
    assert scroll.property('contentHeight') > scroll.property('height')
    results = window.findChild(QObject, 'largeFileResults')
    assert results.property('count') == 1
    assert not errors
    assert window.width() == 680
    window.close()
    c.shutdown()


def test_no_delete_action():
    page = Path(qml_path()).parent / 'pages' / 'LargeFiles.qml'
    source = page.read_text()
    assert 'File removal is not available' in source
    assert 'onClicked: files.delete' not in source


def test_frozen_installation_root_is_protected(qtbot, tmp_path, monkeypatch):
    import sys
    from dekko_tools.bridge import file_actions

    install = tmp_path / 'DekkoTools'
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(install / 'DekkoTools.exe'))
    monkeypatch.setattr(file_actions, '__file__', str(install / '_internal' / 'dekko_tools' / 'bridge' / 'file_tools.py'))
    monkeypatch.setattr(file_actions, 'windows_policy', lambda exclusions, app_paths: PathPolicy(protected=app_paths))
    b = FileToolsBridge()
    policy = b._policy_factory()()
    assert policy.check(install / 'DekkoTools.exe', tmp_path) == 'protected'
    assert policy.check(install / '_internal' / 'Qt6Core.dll', tmp_path) == 'protected'
    b.shutdown()
