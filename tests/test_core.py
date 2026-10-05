import json
from pathlib import Path

import pytest

from dekko_tools.core.config import Settings, load_settings, save_settings
from dekko_tools.core.navigation import Navigation, Suite, Module
from dekko_tools.services.telemetry import RateTracker


def test_config_roundtrip(tmp_path):
    path = tmp_path / 'settings.json'
    assert load_settings(path)[0].reduced_motion is False
    settings = Settings(reduced_motion=True, exclusions=['C:/private'])
    save_settings(path, settings)
    assert load_settings(path) == (settings, '')


def test_invalid_config_preserved(tmp_path):
    path = tmp_path / 'settings.json'
    path.write_text('{broken')
    settings, warning = load_settings(path)
    assert settings == Settings()
    assert warning
    assert path.with_suffix('.json.invalid').read_text() == '{broken'


def test_wrong_types_rejected(tmp_path):
    path = tmp_path / 'settings.json'
    path.write_text(json.dumps({'reduced_motion': 'false'}))
    assert load_settings(path)[1]


def test_navigation_remembers_each_suite():
    nav = Navigation()
    nav.select_module('network')
    nav.select_suite('messenger')
    assert nav.module_id == 'overview'
    nav.select_suite('pc_tools')
    assert nav.module_id == 'network'
    with pytest.raises(ValueError):
        nav.select_module('imaginary')
    with pytest.raises(ValueError):
        nav.select_suite('imaginary')


def test_new_suite_without_changing_navigation():
    nav = Navigation()
    nav.register(Suite('school', 'School Tools', (Module('notes', 'Notes'),)))
    nav.select_suite('school')
    assert nav.module_id == 'notes'
    with pytest.raises(ValueError):
        nav.register(Suite('school', 'Duplicate', (Module('notes', 'Notes'),)))


def test_network_rate_first_reset_and_zero_time():
    tracker = RateTracker()
    assert tracker.sample(1000, 2000, 1) == (None, None)
    assert tracker.sample(2000, 4000, 3) == (500, 1000)
    assert tracker.sample(10, 20, 4) == (None, None)
    assert tracker.sample(20, 30, 4) == (None, None)
