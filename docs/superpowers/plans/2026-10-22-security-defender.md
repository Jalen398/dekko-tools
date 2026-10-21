# Defender Security Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans for the preserved native execution method. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the approved native Security workspace with real Defender status, confirmed quick/full scan requests, truthful observations, and Windows Security access.

**Architecture:** Immutable records and a Windows adapter feed an independent service and persistent Qt bridge. Read-only queries use a separate bounded task manager; scan commands have detached process lifetime and are observed without blocking Qt. The existing controller owns the bridge across page changes.

**Tech Stack:** Existing Python >=3.12, PySide6/Qt Quick, Windows PowerShell Defender module and standard library; no new runtime dependency.

**Spec:** `docs/superpowers/specs/2026-10-22-security-defender-design.md`, approved October 22, 2026.

## Global Constraints

- Only local QuickScan and FullScan. Fixed scripts and literal arguments, trusted system PowerShell, NoProfile/NonInteractive, shell=False.
- No automatic elevation, execution-policy changes, security-setting changes, custom paths, automatic retries or startup scans.
- Defender owns remediation under existing policy. Confirm this before each requested scan; no direct threat deletion or restore actions.
- Read queries: 15-second timeout, 256 KiB output cap. Events: at most 128 records from the preceding 24 hours.
- Poll at five-second intervals while observing or while Security is visible; at most one active refresh. Telemetry has an independent queue.
- Unknown, stale, failed and unsupported are distinct from enabled/protected/finished. Never display invented progress percentages, ETA, file counts or a clean-computer verdict.
- All dates are timezone-aware UTC internally and local time for display. Missing/future/sentinel values stay unknown.
- Confirmation is single use; one outstanding scan per app instance. Never replay a scan after restart.
- Keep snapshots in memory. Logs contain only generic outcomes, not threat paths, usernames, command output or computer identifiers.
- Native controls must fit 680x360 and 150/200% scaling. Preserve the existing suite/sidebar layout.
- Never kill/wait for a submitted scan helper during close. Detached-process survival and native event mapping are validation gates.
- Work on feature/security-defender, targeting feature/messenger-sender; main stays stable. Artifact quota is an independent delivery blocker.

## Review Focus

1. Historical scan events from another scan arrive after submission: do not claim they completed this request (Task 2).
2. PowerShell exits with failure after Defender may have accepted a request: outcome unknown, no retry (Task 2).
3. A refresh finishes after hiding/reopening the page or shutting down: stale callbacks cannot resurrect controls (Task 3).
4. Windows denies queries or returns missing fields: retain explicit unknown/stale states, never green defaults (Task 1).
5. The packaged app closes while a helper is active under a Windows job object: establish survival or disable direct launching in that environment (Tasks 3 and 5).

## Task 1: Bounded read-only Defender snapshots

**Files:** Create `src/dekko_tools/services/security_models.py`, `src/dekko_tools/services/windows_defender.py`, `tests/test_security_status.py`.

**Interfaces:** Frozen dataclasses:
- `ProtectionSnapshot(service_enabled: bool | None, antivirus_enabled: bool | None, realtime_enabled: bool | None, mode: str | None, signatures_updated: datetime | None, quick_completed: datetime | None, full_completed: datetime | None, captured_at: datetime, issue: str)`.
- `ScanEvent(record_id: int, scan_id: str, kind: str, scan_type: str | None, occurred_at: datetime)`; kind is started/finished/stopped.
- `DefenderRead(protection: ProtectionSnapshot | None, events: tuple[ScanEvent, ...], events_complete: bool, issue: str)`.
- `WindowsDefenderAdapter.read(cancel: Event) -> DefenderRead`; `parse_status(payload: bytes, now: datetime) -> ProtectionSnapshot`; `parse_events(payload: bytes, now: datetime) -> tuple[ScanEvent, ...]`.

- [ ] Write `test_unknown_fields_never_become_enabled`, `test_status_rejects_invalid_dates_and_types`, `test_partial_event_failure_preserves_protection`, and `test_query_is_bounded`. Assert missing flags are None, string `"false"` is not True, future dates are None, 256 KiB+1 is rejected, and timeout/cancel only terminates the owned read helper.
- [ ] Run `python -m pytest tests/test_security_status.py -q`; confirm failures reflect missing behavior.
- [ ] Implement fixed projected JSON scripts with UTC dates. Reuse trusted `system_directory` and the existing read-only `bounded_output` helper with explicit timeout/max_bytes overrides. Query status/events independently so partial coverage remains useful. Use the exact Defender event XML field mapping only after inspecting native Windows records; unknown schemas yield incomplete coverage. No localized message parsing or raw event payload storage.
- [ ] Run the status tests to green and Ruff. Commit `feat: read bounded Defender protection status`.

## Task 2: Single-use scan requests and evidence reconciliation

**Files:** Create `src/dekko_tools/services/security_service.py`, `tests/test_security_service.py`; extend Windows adapter tests in `tests/test_security_process.py`.

**Interfaces:** Add frozen `ScanIntent(token: str, scan_type: str)` and `ScanObservation(state: str, scan_type: str | None, scan_id: str | None, started_at: datetime | None, ended_at: datetime | None, message: str)` to security_models. `SecurityService(adapter, clock)` exposes `prepare(scan_type: str) -> ScanIntent`, `invalidate()`, `launch(intent: ScanIntent, baseline: DefenderRead) -> None`, `observe(read: DefenderRead) -> ScanObservation`, `poll_command() -> int | None`, and `detach() -> None`. Adapter exposes `launch_scan(scan_type: str) -> subprocess.Popen` and `open_windows_security() -> bool`.

- [ ] Write `test_confirmation_is_consumed_once`, `test_invalid_scan_type_never_launches`, `test_duplicate_request_is_blocked`, `test_competing_scan_events_are_not_attributed`, `test_log_rollover_makes_outcome_unknown`, and `test_nonzero_exit_after_launch_is_not_retried`. Assert cancelled/forged/reused intent produces zero launches; positive process exit does not create a finished result; competing IDs/missing coverage remain unknown.
- [ ] Run `python -m pytest tests/test_security_service.py tests/test_security_process.py -q`; observe expected failures.
- [ ] Implement whitelist-only scan command construction. Launch `Start-MpScan` using Popen with DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP, shell=False, all streams DEVNULL and explicit error exit. Do not use bounded_output for scan commands. No unbounded output collection, service termination or kill-on-close.
- [ ] Implement intent invalidation, fresh baseline requirement and a pre-request record-ID watermark. Reconcile new events by scan ID/type, rejecting ambiguous candidates, log truncation and unsupported schemas. Without unique evidence, show observed Windows activity separately and retain outcome unknown. Keep subsequent launches disabled while an owned command is alive or fresh evidence shows an active scan; never infer activity forever from an old unmatched start. A returned command plus a new uniquely matched terminal event can produce finished/stopped, not a malware-free claim.
- [ ] Implement the fixed Windows Security handoff, checking the supported URI using official documentation/native validation; if unavailable, return False for the UI fallback instruction. No arbitrary input URI.
- [ ] Run targeted tests to green, Ruff, and commit `feat: enforce confirmed Defender scan lifecycle`.

## Task 3: Persistent Qt bridge and completion-safe close

**Files:** Create `src/dekko_tools/bridge/security.py`, `tests/test_security_bridge.py`; modify `src/dekko_tools/app.py`.

**Interfaces:** `SecurityBridge(parent=None, adapter=None, clock=None)` owns a SecurityService and its own TaskManager. Properties: `snapshot`, `observation`, `busy`, `stale`, `canScan`, `confirmation`, `notice`, `closeNeedsConfirmation`. Slots: `setVisible(bool)`, `refresh()`, `requestScan(str)`, `confirmScan(str)`, `cancelConfirmation()`, `openWindowsSecurity()`, `allowClose()`, `shutdown()`. Controller exposes constant QObject `securityTools`. Result maps contain presentation values only; exact record identifiers stay in Python.

- [ ] Write `test_refresh_coalesces_and_keeps_old_snapshot`, `test_stale_callback_cannot_enable_scan`, `test_tab_switch_preserves_scan`, `test_startup_and_refresh_never_launch`, and `test_close_detaches_without_killing_or_waiting`. Assert independent telemetry heartbeat progresses during blocked injected reads, duplicate confirms launch once, generation mismatch is ignored, and close never calls terminate/kill/wait on a scan child.
- [ ] Run `python -m pytest tests/test_security_bridge.py -q`; confirm failures.
- [ ] Implement one active read, generation tracking and five-second QTimer polling. Keep all QObject state changes on the Qt thread. Before confirmation launch, obtain a fresh capability/baseline read; invalidate confirmation on changed/unsupported state. Bound subprocess creation as a short worker operation; serialize it with close so it cannot launch after shutdown has been accepted.
- [ ] Integrate controller close admission with existing Recovery/Messenger close handling. Ask Keep open/Close when a scan command is outstanding; closing stops observation and detaches the process. A read task may be cancelled, but that path cannot terminate a scan child. Never block the Qt event loop on a thread/process wait.
- [ ] Run bridge and existing shutdown tests, Ruff; commit `feat: integrate persistent Security state and shutdown`.

## Task 4: Native Security page

**Files:** Create `src/dekko_tools/ui/pages/Security.qml`, `tests/test_security_ui.py`; modify `src/dekko_tools/ui/Main.qml`.

**Consumes:** Task 3 properties/slots. Use existing Panel, ActionButton, Copy and confirmation/layout conventions; no new visual framework.

- [ ] Write `test_security_page_loads_and_buttons_reflect_capability`, `test_scan_confirmation_cancel_does_not_launch`, and `test_security_small_window_has_reachable_actions`. Assert status is unknown on missing input, full-scan confirmation names its type and remediation behavior, disabled capability disables both scan buttons, and keyboard-accessible actions remain reachable at 680x360.
- [ ] Run `python -m pytest tests/test_security_ui.py -q`; confirm missing UI failures.
- [ ] Wire Security into Main.qml and change Dashboard's roadmap action to Open Security. Show status, freshness, last scan times, Refresh, Quick scan, Full scan, Windows Security, confirmation and observed result. Use an indeterminate progress indicator plus elapsed time; never display a percentage. Keep errors/status copy user-facing and concise. The Windows Security fallback instructs the user to open it from Start.
- [ ] Implement Keep open/Close through the existing window-close flow and Task 3 bridge. Closing is separate from cancelling observation or cancelling a confirmation.
- [ ] Run UI tests; render with injected normal, unavailable, running, stale and long-error states at normal size, 680x360, 150% and 200%. Inspect screenshots and fix clipping. Commit `feat: add native Defender Security workspace`.

## Task 5: Windows validation, packaged checks and delivery

**Files:** Create `src/dekko_tools/security_fixture_check.py`, `tests/test_security_windows.py`, `docs/security-validation.md`; modify `packaging/launch.py`, `.github/workflows/build-windows.yml`, `README.md`, `docs/progress.md`.

**Interfaces:** `security_fixture_check.run_check() -> int`, invoked by exact flag `--security-fixture-check`. Fixture owns temporary files and harmless helper commands; it cannot start Defender scans. Direct scan capability must remain unavailable when native event/process gates have not been established.

- [ ] Add Windows tests for system PowerShell path, module/status probing, bounded structured output and harmless detached-child survival. Add a packaged fixture that starts a temporary harmless child via the same launch flags, exits its temporary parent, and verifies a later completion marker with a bounded wait. Verify both ordinary and job-associated parent execution; no antivirus action or malware sample.
- [ ] Run targeted Windows CI tests; inspect actual results. Add controlled native quick-scan correlation/permission/close acceptance in a disposable Windows environment only when available and explicitly authorized for that fixture. Record unsupported or unverified conditions rather than claiming a synthetic test establishes live Defender behavior. If unavailable, ship read-only status/handoff with direct scan controls capability-gated and explain the remaining gate.
- [ ] Wire packaged fixture before the existing startup smoke step. Run `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software python -m pytest -q`, `python -m ruff check .`, and `git diff --check`; inspect every failure. Run Windows/Ubuntu CI and package validation on the published revision.
- [ ] Obtain one fresh independent whole-branch review, preserving the previously chosen native implementation plus final-review workflow. Focus on evidence attribution, command invocation, lifecycle, denied permissions and stale UI state; address material findings with regressions.
- [ ] Commit source and evidence to feature/security-defender with a draft PR targeting feature/messenger-sender. Record exact revisions, tests and remaining native limitations. Artifact upload failure due to quota is reported separately; do not repeatedly rerun an unchanged failed upload or merge automatically.

## Self-review and execution handoff

Coverage: status and partial results Task 1; confirmed scans, process ownership and evidence Task 2; responsive state/close Task 3; compact UI Task 4; Windows/native gates and packaging Task 5. All five Review Focus conditions have owning tests. No new dependency or unrelated refactor is planned.

Native execution with one final independent review is preserved from the project workflow. The written plan awaits user review before implementation, as required by writing-plans. The principal remaining validation risk is availability of a disposable Windows Defender environment; synthetic and hosted-runner evidence must not silently enable an unverified direct-scan contract.
