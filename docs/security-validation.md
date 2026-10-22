# Security validation

The Security page reads Microsoft Defender's service, antivirus, real-time protection, operating mode, signature update time and latest quick/full scan completion times. Read failures retain the previous snapshot marked stale. Missing data is Unknown. Other antivirus products are not assessed.

## Current capability

Direct quick/full scans are **disabled in this preview**, both at the UI and production adapter. Use Open Windows Security to start a scan and review protection history. The approved fallback applies because native Defender event-schema/correlation and live scan lifecycle acceptance are not established. No setting, environment variable or UI confirmation enables this gate.

Single-use confirmation, evidence reconciliation and detached command construction exist behind this boundary and have injected tests. They do not establish live compatibility and must not be described as a working direct scanner. Native event parsing is deliberately not guessed or implemented from localized text.

Status calls are fixed local Get-MpComputerStatus scripts using system PowerShell, NoProfile/NonInteractive and JSON projection. Each read is bounded to 15 seconds / 256 KiB. Scan invocation does not reuse the read helper's timeout/kill behavior. The future scan command accepts only literal QuickScan/FullScan and does not change protection policy or elevate.

## Checks

- Unit fixtures: unknown flags, dates, output cap, fixed command arguments, partial coverage, consumed confirmation, stale baseline, competing scan IDs, rollover and uncertain command failure.
- Qt fixtures: independent reads/heartbeat, stale results, page state, double confirm, cancellation, close admission and no scan on startup/navigation/refresh.
- Windows: read-only status/module probe plus harmless detached-child lifetime test. Unavailable Defender on a CI runner is reported explicitly; it is not a successful live Defender test.
- Packaged `--security-fixture-check`: temporary parent starts a harmless PowerShell child which writes a completion marker after its parent exits. It never invokes a Defender command. This verifies process lifetime in the runner's current job environment, not every possible job policy.
- Live quick/full scan, permission denial, native scan-ID mapping and scan completion attribution remain unverified. A disposable Windows environment is required before removing the launch gate.

No live scan, threat-removal action or user-file change was performed during development. Full-machine scans and malware samples are not used in CI. Artifact upload quota can block downloadable delivery separately from source tests and packaging.

The Windows Security handoff uses the documented `ms-settings:windowsdefender` route. Choose Open Windows Security on that Windows settings page. Handler failure falls back to an instruction to use Start; interactive handler behavior remains a user-machine acceptance check.

Independent review found one Important latent-contract issue: a failed subsequent scan request could reuse an old command exit result. Two regressions reproduced it; submission ownership is now reset and launch uncertainty cannot be resolved by stale process evidence. A Minor deferred issue remains in the gated scan UI: elapsed time continues advancing after a terminal observation instead of freezing at the end time. It does not affect the shipped status/handoff capability.

## Sources

- https://learn.microsoft.com/en-us/powershell/module/defender/get-mpcomputerstatus
- https://learn.microsoft.com/en-us/powershell/module/defender/start-mpscan
- https://learn.microsoft.com/en-us/defender-endpoint/troubleshoot-microsoft-defender-antivirus
- https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-settings
