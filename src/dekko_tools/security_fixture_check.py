"""Harmless Windows process-lifetime fixture. Never invokes Defender scans."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from .services.defender_process import launch_detached
from .services.windows_apps import system_directory

MARKER_ENV = 'DEKKO_SECURITY_FIXTURE_MARKER'


def run_parent() -> int:
    marker = Path(os.environ[MARKER_ENV])
    # Generated temporary path, quoted as a PowerShell literal (never user scan input).
    quoted = str(marker).replace("'", "''")
    script = "Start-Sleep -Seconds 2; [IO.File]::WriteAllText('" + quoted + "', 'completed')"
    executable = system_directory() / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    launch_detached([str(executable), '-NoProfile', '-NonInteractive', '-Command', script])
    return 0


def run_check() -> int:
    if os.name != 'nt':
        return 0
    with tempfile.TemporaryDirectory(prefix='dekko-security-fixture-') as folder:
        marker = Path(folder) / 'completed.txt'
        env = dict(os.environ, **{MARKER_ENV: str(marker)})
        command = ([sys.executable, '--security-fixture-parent'] if getattr(sys, 'frozen', False)
                   else [sys.executable, '-m', 'dekko_tools.security_fixture_check', '--parent'])
        result = subprocess.run(command, env=env, timeout=15, check=False)
        if result.returncode != 0:
            print('Security fixture: parent failed', result.returncode, flush=True)
            return 2
        if marker.exists():
            print('Security fixture: marker existed before parent exit was observed', flush=True)
            return 3
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if marker.exists():
                return 0 if marker.read_text() == 'completed' else 4
            time.sleep(.05)
        print('Security fixture: detached child did not produce marker within 15 seconds', flush=True)
        return 5


if __name__ == '__main__':
    raise SystemExit(run_parent() if sys.argv[1:] == ['--parent'] else run_check())
