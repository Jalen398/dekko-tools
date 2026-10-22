import subprocess
from pathlib import Path
import pytest


def test_scan_command_only_accepts_literal_types(monkeypatch):
    from dekko_tools.services import defender_process as module
    monkeypatch.setattr(module, 'system_directory', lambda: Path('C:/Windows/System32'))
    for kind in ('QuickScan', 'FullScan'):
        argv = module.scan_command(kind)
        assert argv[0].endswith('powershell.exe')
        assert '-NoProfile' in argv and '-NonInteractive' in argv
        assert f'-ScanType {kind}' in argv[-1]
        assert '-ExecutionPolicy' not in argv
    with pytest.raises(ValueError):
        module.scan_command('QuickScan; anything')


def test_detached_child_has_no_app_streams(monkeypatch):
    from dekko_tools.services import defender_process as module
    calls = []
    monkeypatch.setattr(module, 'WINDOWS', True)
    monkeypatch.setattr(module.subprocess, 'Popen', lambda argv, **kwargs: calls.append((argv, kwargs)))
    module.launch_detached(['fixture'])
    _, options = calls[0]
    assert options['shell'] is False
    assert options['creationflags'] == 0x8 | 0x200
    assert all(options[key] == subprocess.DEVNULL for key in ('stdin', 'stdout', 'stderr'))
