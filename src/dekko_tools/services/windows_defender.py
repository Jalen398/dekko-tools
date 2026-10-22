"""Read-only Defender status; native scan capability remains fail-closed.

Event schema/correlation and detached scan lifetime require native acceptance.
Do not enable scans based on synthetic tests or OS name alone.
"""
import json
import os
from datetime import datetime, timezone

from .security_models import DefenderRead, ProtectionSnapshot
from .windows_apps import bounded_output, system_directory

MAX_OUTPUT = 256 * 1024
STATUS_SCRIPT = r"""$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new();
function Stamp($value) { if ($null -ne $value) { $value.ToUniversalTime().ToString('o') } else { $null } }
try {
    $s=Get-MpComputerStatus;
    [ordered]@{
        AMServiceEnabled=$s.AMServiceEnabled; AntivirusEnabled=$s.AntivirusEnabled;
        RealTimeProtectionEnabled=$s.RealTimeProtectionEnabled; AMRunningMode=$s.AMRunningMode;
        AntivirusSignatureLastUpdated=(Stamp $s.AntivirusSignatureLastUpdated);
        QuickScanEndTime=(Stamp $s.QuickScanEndTime); FullScanEndTime=(Stamp $s.FullScanEndTime)
    } | ConvertTo-Json -Compress
} catch {
    $reason='unavailable';
    if ($_.Exception -is [System.UnauthorizedAccessException] -or $_.Exception.HResult -eq -2147024891) { $reason='denied' }
    elseif ($_.Exception -is [System.Management.Automation.CommandNotFoundException]) { $reason='unsupported' }
    @{error=$reason} | ConvertTo-Json -Compress
}"""


def _stamp(value, now):
    if not isinstance(value, str):
        return None
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if date.tzinfo is None or date.year < 2000 or date > now:
            return None
        return date.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def parse_status(payload: bytes, now: datetime) -> ProtectionSnapshot:
    if len(payload) > MAX_OUTPUT or now.tzinfo is None:
        raise ValueError('Invalid status bounds')
    data = json.loads(payload.decode('utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('Invalid status response')
    if 'error' in data:
        reasons = {'denied': 'Windows denied access to Defender status.',
                   'unsupported': 'The Defender module is unavailable on this Windows installation.'}
        raise ValueError(reasons.get(data['error'], 'Defender status is unavailable.'))
    def flag(key):
        return data.get(key) if type(data.get(key)) is bool else None
    mode = data.get('AMRunningMode')
    if not isinstance(mode, str) or len(mode) > 80:
        mode = None
    return ProtectionSnapshot(flag('AMServiceEnabled'), flag('AntivirusEnabled'),
                              flag('RealTimeProtectionEnabled'), mode,
                              _stamp(data.get('AntivirusSignatureLastUpdated'), now),
                              _stamp(data.get('QuickScanEndTime'), now),
                              _stamp(data.get('FullScanEndTime'), now), now)


class WindowsDefenderAdapter:
    scan_capable = False
    capability_reason = 'Direct scans are not available in this preview. Use Windows Security to scan.'

    def _read_status(self, cancel):
        executable = system_directory() / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
        return bounded_output([str(executable), '-NoProfile', '-NonInteractive', '-Command', STATUS_SCRIPT],
                              cancel, timeout=15, max_bytes=MAX_OUTPUT)

    def read(self, cancel) -> DefenderRead:
        try:
            snapshot = parse_status(self._read_status(cancel), datetime.now(timezone.utc))
        except TimeoutError:
            return DefenderRead(None, issue='Defender status timed out. Try Refresh or open Windows Security.')
        except (OSError, ValueError, UnicodeError) as error:
            # Never expose arbitrary process/parse errors, which may include local paths.
            safe = ('Windows denied access to Defender status.',
                    'The Defender module is unavailable on this Windows installation.')
            message = str(error) if str(error) in safe else 'Defender status is unavailable.'
            if os.name != 'nt':
                message = 'Microsoft Defender status requires Windows.'
            return DefenderRead(None, issue=message)
        return DefenderRead(snapshot, issue='Scan history monitoring is not available in this preview.')

    def launch_scan(self, scan_type):
        # Deliberately unavailable until native validation; no configuration/UI bypass.
        raise RuntimeError(self.capability_reason)

    def open_windows_security(self) -> bool:
        if os.name != 'nt':
            return False
        try:
            os.startfile('ms-settings:windowsdefender')
            return True
        except OSError:
            return False
