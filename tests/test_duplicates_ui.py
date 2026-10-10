from dataclasses import replace
from datetime import datetime, timezone
from threading import Event
from pathlib import Path

from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QQmlApplicationEngine

from dekko_tools.app import Controller, qml_path
from dekko_tools.bridge.duplicate_list import DuplicateListModel
from dekko_tools.bridge.duplicates import DuplicatesBridge
from dekko_tools.core.file_scan_coordinator import FileScanCoordinator
from dekko_tools.safety.paths import PathPolicy
from dekko_tools.services.duplicate_models import DuplicateGroup, DuplicateProgress, DuplicateResult
from dekko_tools.services.file_models import FileEntry, ScanQuery
from dekko_tools.services.filesystem import identity


def groups(root, size=3):
    result = []
    for g in range(2):
        members = []
        for i in range(2):
            path = root / f'copy-{g}-{i}.zip'
            path.write_bytes(b'abc')
            st = path.stat()
            members.append(FileEntry(path, path.name, size, st.st_mtime_ns, identity(st)))
        result.append(DuplicateGroup(f'g{g}', tuple(members), 'fixture'))
    return tuple(result)


def populated(root, coordinator=None, opener=None, size=3):
    b = DuplicatesBridge(coordinator=coordinator, policy_factory=lambda: PathPolicy(), opener=opener)
    b._task_id = 'fixture'
    b._query = ScanQuery(root)
    now = datetime.now(timezone.utc)
    b._finished('duplicates', 'fixture', DuplicateResult('fixture', groups(root, size), 'SCAN COMPLETE', now, now, DuplicateProgress('fixture')))
    return b


def test_idle_has_no_fake_duplicates(qtbot):
    b = DuplicatesBridge()
    assert b.model.rowCount() == 0
    assert b.state == 'READY TO SCAN'
    assert not b.selectedDetails
    assert b.draft['minimum'] == '1' and b.draft['readBudgetGiB'] == '100'
    b.shutdown()


def test_query_validation_and_defaults(qtbot, tmp_path):
    b = populated(tmp_path)
    b.updateDraft('root', QUrl.fromLocalFile(str(tmp_path)).toString())
    for invalid in ('0', '1.5', '1025', 'abc'):
        b.updateDraft('readBudgetGiB', invalid)
        b.startScan()
        assert not b.busy
        assert b.model.rowCount() == 2
        assert b.notice
    b.shutdown()


def test_group_expand_uses_stable_keys(qtbot, tmp_path):
    model = DuplicateListModel()
    gs = groups(tmp_path)
    model.replace(gs)
    assert model.rowCount() == 2
    model.toggle_group('g1')
    key = model.key_at(2)
    assert model.entry_for_key(key) == gs[1].members[0]
    model.toggle_group('g0')
    assert model.entry_for_key(key) == gs[1].members[0]
    assert model.key_at(4) == key


def test_collapse_selected_group_clears_selection(qtbot, tmp_path):
    b = populated(tmp_path)
    b.toggleGroup('g0')
    b.selectKey(b.model.key_at(1))
    assert b.selectedDetails
    b.toggleGroup('g0')
    assert not b.selectedDetails
    b.shutdown()


def test_other_group_toggle_preserves_selected_entry(qtbot, tmp_path):
    b = populated(tmp_path)
    b.toggleGroup('g1')
    b.selectKey(b.model.key_at(2))
    selected = dict(b.selectedDetails)
    b.toggleGroup('g0')
    assert b.selectedDetails == selected
    b.updateDraft('minimum', '250')
    assert b.selectedDetails == selected
    b.shutdown()


def test_exact_bytes_in_details(qtbot, tmp_path):
    b = populated(tmp_path, size=2**53 + 1)
    b.toggleGroup('g0')
    b.selectKey(b.model.key_at(1))
    assert b.selectedDetails['exactBytes'] == str(2**53 + 1)
    b.shutdown()


def test_shared_owner_banner_and_cancel_scope(qtbot, tmp_path):
    c = FileScanCoordinator()
    b = populated(tmp_path, coordinator=c)
    gate = Event()
    try:
        task = c.start('large_files', lambda *args: gate.wait(2), None, PathPolicy)
        b.updateDraft('root', QUrl.fromLocalFile(str(tmp_path)).toString())
        b.startScan()
        b.cancelScan()
        assert b.scanBlocked and b.activeScanOwner == 'large_files'
        assert not b.busy and b.model.rowCount() == 2
        assert not c.manager._cancel.is_set()
        c.cancel('large_files', task)
    finally:
        gate.set()
        b.shutdown()
        c.shutdown()


def test_open_revalidates_original_selected_copy(qtbot, tmp_path):
    opened = []
    b = populated(tmp_path, opener=lambda url: opened.append(url) or True)
    b.toggleGroup('g1')
    b.selectKey(b.model.key_at(2))
    b.toggleGroup('g0')
    b.openSelectedFolder()
    qtbot.waitUntil(lambda: len(opened) == 1)
    assert Path(opened[0].toLocalFile()) == tmp_path
    (tmp_path / 'copy-1-0.zip').unlink()
    b.openSelectedFolder()
    qtbot.waitUntil(lambda: b._open_task is None)
    assert len(opened) == 1 and b.notice
    b.shutdown()


def test_partial_states_do_not_claim_full_completion(qtbot, tmp_path):
    b = populated(tmp_path)
    now = datetime.now(timezone.utc)
    for outcome in ('CANCELLED', 'RESULT LIMIT REACHED'):
        b._task_id = 'fixture'
        b._finished('duplicates', 'fixture', DuplicateResult('fixture', (), outcome, now, now,
                    replace(DuplicateProgress('fixture'), limit_reason='read-budget')))
        assert b.state == outcome
        assert 'incomplete' in b.notice.lower()
    b.shutdown()


def test_navigation_preserves_draft_results_and_selection(qtbot, tmp_path):
    c = Controller(tmp_path / 'settings.json', start=False)
    b = c.duplicateTools
    b._task_id = 'fixture'
    now = datetime.now(timezone.utc)
    b._finished('duplicates', 'fixture', DuplicateResult('fixture', groups(tmp_path), 'SCAN COMPLETE', now, now, DuplicateProgress('fixture')))
    b.toggleGroup('g1')
    b.selectKey(b.model.key_at(2))
    b.updateDraft('minimum', '250')
    selected = dict(b.selectedDetails)
    c.selectModule('duplicates')
    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda ws: errors.extend(str(w) for w in ws))
    engine.rootContext().setContextProperty('backend', c)
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    assert engine.rootObjects(), errors
    window = engine.rootObjects()[0]
    window.resize(680, 360)
    qtbot.wait(50)
    results = window.findChild(QObject, 'duplicateResults')
    assert results and results.property('count') == 4
    c.selectSuite('messenger')
    c.selectSuite('pc_tools')
    qtbot.wait(50)
    assert b.selectedDetails == selected and b.draft['minimum'] == '250'
    scroll = window.findChild(QObject, 'mainContentScroll')
    assert scroll.property('contentHeight') > scroll.property('height')
    assert not errors
    window.close()
    c.shutdown()


def test_no_remove_action():
    source = (qml_path().parent / 'pages' / 'Duplicates.qml').read_text()
    assert 'File removal is not available' in source
    assert 'files.delete' not in source


def test_filter_draft_does_not_relabel_snapshot(qtbot, tmp_path, monkeypatch):
    from functools import partial
    from test_duplicates import Reader
    from dekko_tools.bridge import duplicates
    from dekko_tools.services.duplicates import scan_duplicates
    monkeypatch.setattr(duplicates, 'scan_duplicates', partial(scan_duplicates, reader=Reader()))
    groups(tmp_path)
    b = DuplicatesBridge(policy_factory=lambda: PathPolicy())
    b.updateDraft('root', QUrl.fromLocalFile(str(tmp_path)).toString())
    b.updateDraft('minimum', '0')
    b.startScan()
    qtbot.waitUntil(lambda: not b.busy)
    assert b.state == 'SCAN COMPLETE' and b.model.rowCount() == 1
    summary = b.querySummary
    b.updateDraft('minimum', '50')
    assert b.querySummary == summary
    b.shutdown()


def test_keyboard_selection_survives_unrelated_group_expansion(qtbot, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    c = Controller(tmp_path / 'settings.json', start=False)
    b = c.duplicateTools
    b.model.replace(groups(tmp_path))
    b.toggleGroup('g1')
    key = b.model.key_at(2)
    b.selectKey(key)
    c.selectModule('duplicates')
    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda ws: errors.extend(str(w) for w in ws))
    engine.rootContext().setContextProperty('backend', c)
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    window = engine.rootObjects()[0]
    results = window.findChild(QObject, 'duplicateResults')
    results.setProperty('currentIndex', 2)
    results.forceActiveFocus()
    b.toggleGroup('g0')
    qtbot.wait(30)
    assert results.property('currentIndex') == 4
    QTest.keyClick(window, Qt.Key_Down)
    assert b.selectedDetails['path'].endswith('copy-1-1.zip')
    assert not errors
    window.close()
    c.shutdown()


def test_selected_details_include_date_and_readable_size(qtbot, tmp_path):
    b = populated(tmp_path, size=256 * 1024**2)
    b.toggleGroup('g0')
    b.selectKey(b.model.key_at(1))
    assert b.selectedDetails['sizeText'] == '256.00 MiB'
    assert b.selectedDetails['modifiedText']
    assert b.selectedDetails['exactBytes'] == str(256 * 1024**2)
    b.shutdown()


def test_elapsed_time_visible_during_and_after_scan(qtbot, tmp_path):
    from dekko_tools.services.duplicate_models import DuplicateEvent
    b = populated(tmp_path)
    b._task_id = 'elapsed'
    progress = DuplicateProgress('elapsed', phase='HASHING', elapsed_seconds=65)
    b._event('duplicates', 'elapsed', DuplicateEvent('elapsed', 'progress', progress))
    assert '65s elapsed' in b.progressText
    now = datetime.now(timezone.utc)
    b._finished('duplicates', 'elapsed', DuplicateResult('elapsed', (), 'SCAN COMPLETE', now, now, progress))
    assert '65s elapsed' in b.progressText
    b.shutdown()
