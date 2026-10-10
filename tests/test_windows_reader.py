import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from dekko_tools.safety.paths import PathPolicy
from dekko_tools.safety.windows_reader import WindowsContentReader
from dekko_tools.services.content_reader import ReadRejected
from dekko_tools.services.file_models import FileEntry
from dekko_tools.services.filesystem import identity


class FakeApi:
    def __init__(self):
        self.handles = {}
        self.locations = {}
        self.mutations = {}
        self.reads = 0
        self.serial = 0
        self.on_open = None

    def open(self, path, *, content=False):
        path.stat()
        self.serial += 1
        self.handles[self.serial] = path
        if self.on_open:
            self.on_open(path, content)
        return self.serial

    def close(self, handle):
        del self.handles[handle]

    def stat(self, handle):
        path = self.handles[handle]
        st = path.stat()
        fields = {name: getattr(st, name) for name in ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_mode')}
        fields['st_file_attributes'] = 0
        fields.update(self.mutations.get(path, {}))
        return SimpleNamespace(**fields)

    def final_path(self, handle):
        path = self.handles[handle]
        return self.locations.get(path, '\\\\?\\Volume{fixture}' + '\\' + str(path.relative_to(path.anchor)).replace('/', '\\'))

    def read(self, handle, amount):
        self.reads += 1
        return self.handles[handle].read_bytes()[:amount]


@pytest.fixture
def fixture(tmp_path):
    root = tmp_path / 'root'
    root.mkdir()
    path = root / 'file'
    path.write_bytes(b'abc')
    st = path.stat()
    entry = FileEntry(path, 'file', st.st_size, st.st_mtime_ns, identity(st))
    api = FakeApi()
    return root, entry, api


def prepared_reader(policy, root, api=None):
    reader = WindowsContentReader(policy, api=api)
    reader.prepare(root, identity(root.stat()))
    return reader


def rejected(root, entry, api, policy=None):
    with pytest.raises(ReadRejected):
        with prepared_reader(policy or PathPolicy(), root, api=api).open(entry, root) as stream:
            stream.read(1)
    assert api.reads == 0
    assert not api.handles


def test_rejected_candidate_has_zero_content_reads(fixture):
    root, entry, api = fixture
    rejected(root, entry, api, PathPolicy(exclusions=(entry.path,)))


def test_open_identity_matches_snapshot(fixture):
    root, entry, api = fixture
    rejected(root, replace(entry, identity=(0, 1)), api)


def test_final_path_must_stay_in_root(fixture):
    root, entry, api = fixture
    api.locations[entry.path] = r'\\?\Volume{fixture}\elsewhere\file'
    rejected(root, entry, api)


def test_alias_cannot_enter_protected_root(fixture, tmp_path):
    root, entry, api = fixture
    protected = tmp_path / 'protected'
    protected.mkdir()
    location = r'\\?\Volume{fixture}\protected'
    api.locations.update({protected: location, root: location, entry.path: location + r'\file'})
    rejected(root, entry, api, PathPolicy(protected=(protected,)))


def test_replaced_ancestor_denied(fixture):
    root, entry, api = fixture
    def mutate(path, content):
        if content:
            api.mutations[root] = {'st_ino': 12345}
    api.on_open = mutate
    rejected(root, entry, api)


@pytest.mark.parametrize('attributes', [0x400, 0x1000, 0x40000, 0x400000])
def test_cloud_or_reparse_handle_rejected(fixture, attributes):
    root, entry, api = fixture
    api.mutations[entry.path] = {'st_file_attributes': attributes}
    rejected(root, entry, api)


def test_missing_required_canonical_root_fails_closed(fixture):
    root, entry, api = fixture
    api.final_path = lambda handle: (_ for _ in ()).throw(PermissionError())
    rejected(root, entry, api)


def test_missing_exclusion_uses_existing_ancestor(fixture, tmp_path):
    root, entry, api = fixture
    reader = prepared_reader(PathPolicy(exclusions=(tmp_path / 'future' / 'logs',)), root, api=api)
    with reader.open(entry, root) as stream:
        assert stream.read(3) == b'abc'
    assert not api.handles


def test_verify_detects_same_size_modification(fixture):
    root, entry, api = fixture
    with prepared_reader(PathPolicy(), root, api=api).open(entry, root) as stream:
        api.mutations[entry.path] = {'st_mtime_ns': entry.modified_ns + 1}
        with pytest.raises(ReadRejected):
            stream.verify()
    assert not api.handles


@pytest.mark.parametrize('method', ['stat', 'final_path', 'read'])
def test_handles_close_on_every_failure(fixture, method):
    root, entry, api = fixture
    setattr(api, method, lambda *args: (_ for _ in ()).throw(OSError()))
    rejected(root, entry, api)


def test_non_windows_has_no_unguarded_fallback():
    if os.name == 'nt':
        pytest.skip('Non-Windows capability check')
    with pytest.raises(ReadRejected, match='capability_unavailable'):
        WindowsContentReader(PathPolicy())


@pytest.mark.skipif(os.name != 'nt', reason='Requires native Windows file handles')
def test_native_read_and_identity(fixture):
    root, entry, _ = fixture
    with prepared_reader(PathPolicy(), root).open(entry, root) as stream:
        assert stream.read(3) == b'abc'
        stream.verify()


@pytest.mark.skipif(os.name != 'nt', reason='Requires Windows sharing semantics')
def test_native_writer_conflict(fixture):
    root, entry, _ = fixture
    with entry.path.open('r+b'):
        with pytest.raises(ReadRejected):
            with prepared_reader(PathPolicy(), root).open(entry, root):
                pytest.fail('Writable file must be rejected')


@pytest.mark.skipif(os.name != 'nt', reason='Requires native Windows handle accounting')
def test_native_reader_closes_handles(fixture):
    import psutil
    root, entry, _ = fixture
    process = psutil.Process()
    reader = prepared_reader(PathPolicy(), root)
    before = process.num_handles()
    for _ in range(20):
        with reader.open(entry, root) as stream:
            stream.read(1)
    assert process.num_handles() <= before


def test_alias_cannot_enter_reserved_folder(fixture):
    root, entry, api = fixture
    location = r'\\?\Volume{fixture}\Recovery'
    api.locations.update({root: location, entry.path: location + r'\file'})
    rejected(root, entry, api)


@pytest.mark.skipif(os.name != 'nt', reason='Requires Windows junction fixtures')
def test_native_junction_rejected(fixture, tmp_path):
    import subprocess
    root, entry, _ = fixture
    link = root / 'junction'
    created = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(root)], capture_output=True)
    if created.returncode:
        pytest.skip('Windows fixture cannot create a junction')
    try:
        linked = replace(entry, path=link / entry.path.name)
        with pytest.raises(ReadRejected):
            with prepared_reader(PathPolicy(), root).open(linked, root):
                pytest.fail('Junction content must be rejected')
    finally:
        link.rmdir()


@pytest.mark.skipif(os.name != 'nt', reason='Requires Windows SUBST drive aliases')
def test_native_subst_protection(fixture):
    import ctypes
    import subprocess
    root, entry, _ = fixture
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    if not mask:
        pytest.skip('Cannot verify unused Windows drive letters')
    letter = next((chr(i + 65) for i in range(25, 3, -1) if not mask & (1 << i)), None)
    if letter is None:
        pytest.skip('No unused drive letter for isolated SUBST fixture')
    drive = letter + ':'
    result = subprocess.run(['subst', drive, str(root)], capture_output=True)
    if result.returncode:
        pytest.skip('SUBST fixture permission unavailable')
    try:
        alias_root = Path(drive + '\\')
        alias = replace(entry, path=alias_root / entry.path.name)
        with pytest.raises(ReadRejected):
            with prepared_reader(PathPolicy(protected=(root,)), alias_root).open(alias, alias_root):
                pytest.fail('Protected content through SUBST must be rejected')
    finally:
        subprocess.run(['subst', drive, '/D'], check=True, capture_output=True)


def test_fake_canonical_paths_are_valid_for_windows_drives():
    from pathlib import PureWindowsPath
    from dekko_tools.safety.windows_reader import _location
    api = FakeApi()
    api.handles[1] = PureWindowsPath('C:/fixture/file')
    assert _location(api.final_path(1)).endswith(r'\fixture\file')


def test_root_replaced_after_scan_snapshot_has_zero_reads(fixture):
    root, entry, api = fixture
    reader = WindowsContentReader(PathPolicy(), api=api)
    root_id = identity(root.stat())
    reader.prepare(root, root_id)
    old = root.with_name('old')
    root.rename(old)
    root.mkdir()
    (old / entry.path.name).rename(entry.path)
    with pytest.raises(ReadRejected):
        with reader.open(entry, root) as stream:
            stream.read(1)
    assert api.reads == 0
    assert not api.handles


@pytest.mark.skipif(os.name != 'nt', reason='Requires native Windows root replacement')
def test_native_root_replaced_after_snapshot(fixture):
    root, entry, _ = fixture
    reader = prepared_reader(PathPolicy(), root)
    old = root.with_name('old')
    root.rename(old)
    root.mkdir()
    (old / entry.path.name).rename(entry.path)
    with pytest.raises(ReadRejected):
        with reader.open(entry, root) as stream:
            stream.read(1)
