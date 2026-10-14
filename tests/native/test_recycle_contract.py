"""Fixture containment and the prerequisite Windows sharing experiment."""
import os

import pytest

from recycle_contract_probe import FixtureScope, capability_report, probe_share_modes


def test_scope_does_not_accept_external_root(tmp_path):
    with pytest.raises(TypeError):
        FixtureScope(tmp_path)


def test_only_registered_unchanged_regular_files_are_accepted():
    with FixtureScope() as scope:
        key = scope.create()
        original = scope.checked_path(key)
        assert original.read_bytes() == b'dekko-cleanup-fixture'
        with pytest.raises(ValueError):
            scope.checked_path('../outside')
        moved = original.with_suffix('.moved')
        original.rename(moved)
        original.write_bytes(b'replacement')
        with pytest.raises(ValueError, match='changed'):
            scope.checked_path(key)


def test_link_is_rejected():
    with FixtureScope() as scope:
        key = scope.create()
        original = scope.checked_path(key)
        moved = original.with_suffix('.moved')
        original.rename(moved)
        try:
            original.symlink_to(moved)
        except OSError:
            pytest.skip('Host cannot create symlinks')
        with pytest.raises(ValueError, match='reparse'):
            scope.checked_path(key)


def test_root_replacement_is_rejected():
    with FixtureScope() as scope:
        key = scope.create()
        root = scope.checked_path(key).parent
        moved = root.with_name(root.name + '-moved')
        root.rename(moved)
        try:
            root.mkdir()
            with pytest.raises(ValueError, match='root'):
                scope.checked_path(key)
        finally:
            root.rmdir()
            moved.rename(root)


def test_capability_never_claims_supported_from_primitive_checks():
    report = capability_report([])
    assert report['supported'] is False
    assert report['reason'] == 'identity_to_shell_mutation_contract_unproven'
    assert report['contract_references']
    assert report['cases'] == []


@pytest.mark.skipif(os.name != 'nt', reason='Native Windows sharing semantics')
def test_native_share_mode_tradeoff():
    results = probe_share_modes()
    assert results['deny_delete']['rename_error'] == 32
    assert results['deny_delete']['delete_open_error'] == 32
    assert results['allow_delete']['rename_error'] == 0
    assert results['allow_delete']['delete_open_error'] == 0
    assert results['allow_delete']['replacement_differs'] is True
    assert results['allow_delete']['original_preserved'] is True
    assert capability_report([results])['supported'] is False
