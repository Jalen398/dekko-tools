# Storage Cleaner Apps Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans for the preserved native execution method. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an Apps view with largest-first installed-app sizes, evidence-backed last-opened information, and confirmed uninstall workflows.

**Architecture:** Separate immutable app inventory records, Windows adapters, usage evidence and uninstall services from the folder scanner. A persistent Qt bridge owns bounded background discovery and confirmation state. Extend the existing scan coordinator with an exclusive external-operation reservation so uninstalling and file scans cannot overlap.

**Tech Stack:** Existing Python >=3.12, pinned PySide6/Qt Quick, standard library, Windows APIs, pytest/pytest-qt and Ruff; no new runtime dependency.

**Spec:** `docs/superpowers/specs/2026-10-11-storage-apps-design.md`, approved October 11, 2026.

## Global Constraints

- Retain the approved folder explorer, nested exclusions, largest-first ordering and preview semantics.
- The folder explorer's preview-only restriction remains unchanged: an Apps uninstall action never authorizes raw folder deletion.
- Registered app sizes are estimates, not guaranteed recoverable space.
- Missing size remains unknown; never guess a folder from the app name or recursively attribute shared program folders.
- Never infer usage from installation dates, file-access times, update times or the absence of evidence.
- Unsupported or unavailable history is not "never opened".
- No new continuous activity tracking is included.
- No bulk uninstall, forced removal or leftover-folder cleanup.
- Never execute an arbitrary registry command through a shell.
- Do not request silent removal or suppress prompts.
- Do not kill running applications, take ownership, disable security or manually remove program directories.
- Do not launch or resume uninstalling automatically after restart.
- Store no app usage history or installed-app list in settings or logs.
- Figma updates remain deferred; use the approved compact JARVIS shell.
- Keep GitHub as the source of truth and main stable.

## Review Focus

1. One registry view fails while another succeeds: show partial coverage without claiming a complete inventory (Task 1).
2. Two versions share a display name: keep their identities, selection and uninstall confirmations distinct (Tasks 1, 4).
3. Windows clock changes or a timestamp lies in the future: show Unknown instead of negative elapsed time (Task 2).
4. An uninstall launcher exits while its child installer is still active: retain the reservation until user completion and verification (Task 3).
5. The user closes Dekko during an external uninstall and restarts it: do not relaunch; check active installer state where supported and otherwise require user acknowledgement before file scans (Tasks 3, 5).

## File map and sequencing

Create:
- `services/app_models.py`: immutable records and result types.
- `services/windows_apps.py`: installed-app discovery and current-identity lookup.
- `services/app_usage.py`: evidence matching and display formatting.
- `services/windows_app_usage.py`: capability-gated Windows usage adapters.
- `services/app_uninstall.py`: validated preparation, launch and verification.
- `bridge/apps.py`, `bridge/app_list.py`: persistent state and list model.
- `ui/pages/InstalledApps.qml`: inventory, details and confirmation.
- `tests/test_apps_inventory.py`, `tests/test_apps_usage.py`, `tests/test_apps_uninstall.py`, `tests/test_apps_bridge.py`, `tests/test_apps_ui.py`.

Modify:
- `core/file_scan_coordinator.py`: exclusive reservation.
- `app.py`: persistent Apps bridge composition.
- `ui/pages/StorageCleaner.qml`: Files & Folders | Apps switcher once created by the approved folder plan.
- `README.md`, `docs/progress.md`, `docs/windows-validation.md`: evidence and limitations.

Tasks 1–3 can proceed before the folder screen is finished. Task 4 must integrate with the real StorageCleaner page from the existing plan; do not substitute a placeholder or remove unfinished folder work.

## Task 1: Installed-app inventory and sizes

**Interfaces:** Frozen records in app_models.py:
- AppRecord(app_id: str, name: str, publisher: str, scope: str, source: str, estimated_bytes: int | None, icon_reference: str | None, executable_paths: tuple[str, ...], protected: bool, registration_fingerprint: str, action_kind: str).
- AppInventory(generation: str, apps: tuple[AppRecord, ...], complete: bool, issues: tuple[str, ...]).
- `discover_apps(cancel: Event, *, adapter=None, max_records: int = 20_000) -> AppInventory`.
- `resolve_app(app_id: str, *, adapter=None) -> AppRecord | None`.
Action kinds: msi, windows_settings, unavailable.

- [ ] Write tests for current-user/machine desktop registrations in both registry views, Store packages, same-name versions, deterministic deduplication by identity/scope, malformed/negative/overflow sizes, missing metadata, cancelled discovery and per-source failure. Assert sizes 20, 10, None sort in that order; Unknown is never zero.
- [ ] Run `python -m pytest tests/test_apps_inventory.py -q`; confirm missing behavior causes failure.
- [ ] Implement desktop discovery using winreg and explicit registry views. Convert valid EstimatedSize KiB to bytes. Enumerate current-user packages through a fixed non-interpolated Windows command/API adapter with a 30-second timeout and 8 MiB output bound; parse structured output only. Before implementing that adapter, verify its supported Windows interface in Microsoft documentation and record the source. Package size is Unknown unless a supported bounded source supplies it. Exclude framework/dependency/system packages from actions. Mark partial coverage on source failure or bounds.
- [ ] Implement stable IDs from source, scope and registration/package identity. Do not merge by name. Missing identity means no action. Non-Windows production returns unsupported; fixtures inject the adapter.
- [ ] Run inventory tests; commit/push `feat: discover installed apps with estimated sizes`.

## Task 2: Last-recorded-open evidence

**Interfaces:**
- UsageEvidence(executable_path: str, opened_at_utc: datetime, source: str, confidence: str).
- AppUsage(app_id: str, opened_at_utc: datetime | None, source: str, reason: str).
- `collect_usage(cancel: Event, *, adapter=None) -> tuple[UsageEvidence, ...]`.
- `match_usage(apps: tuple[AppRecord, ...], evidence: tuple[UsageEvidence, ...], now_utc: datetime) -> tuple[AppUsage, ...]`.
- `format_usage(usage: AppUsage, now_utc: datetime) -> tuple[str, str]` returns row/detail strings.

- [ ] Write tests for a verified open 12 days ago, no evidence, conflicting/ambiguous app matches, shared executables, invalid/future dates, timezone conversion and clock changes. Assert unsupported evidence yields Unknown, never never-opened. Installation/update/access timestamps are not accepted input.
- [ ] Run `python -m pytest tests/test_apps_usage.py -q` and confirm failures.
- [ ] Investigate available Windows history sources with primary documentation and controlled Windows fixtures. Record exact source limitations in windows-validation.md. Enable only source formats whose timestamp and executable identity can be validated against a known launch. Unsupported sources return empty evidence with an explanatory capability status. Do not reverse-engineer undocumented formats into production without validation or silently substitute a different timestamp.
- [ ] Implement confidence-gated matching to unique canonical executable paths, without basename guessing or reparse traversal. Render "Last recorded open: 12 days ago", exact local timestamp and source; unknown evidence renders Unknown with reason. Keep data in memory.
- [ ] Run usage tests; commit/push `feat: add evidence-backed app usage display`. If native coverage is unavailable, document that limitation and retain Unknown rather than claiming historical usage coverage.

## Task 3: Confirmed uninstall and scan coordination

**Interfaces:**
- `FileScanCoordinator.reserve_external(owner: str) -> str` and `release_external(owner: str, token: str) -> bool`. busy includes reservations; scan cancellation cannot release them.
- UninstallIntent(app_id: str, registration_fingerprint: str, action_kind: str, confirmation_token: str).
- UninstallResult(state: str, observed_free_delta: int | None, reason: str).
- `prepare_uninstall(app_id: str, *, adapter=None) -> UninstallIntent`.
- `launch_uninstall(intent: UninstallIntent, confirmation_token: str, *, adapter=None) -> str` returns a launch ID.
- `verify_uninstall(intent: UninstallIntent, *, adapter=None) -> UninstallResult`.
States: removed, still_installed, unable_to_verify. Launch success is never a removal result.

- [ ] Write tests for confirmation cancellation (zero launches), changed registration, protected entries, forged tokens, reused tokens, command injection, untrusted MSI identity, installer cancellation, launcher-only exit, partial refresh, disappearing app and disk-measurement failure. Add coordinator race tests: reservation and scan admission are mutually exclusive; wrong owner/token cannot release; telemetry continues.
- [ ] Run `python -m pytest tests/test_apps_uninstall.py tests/test_file_scan_coordinator.py -q`.
- [ ] Implement reservation on the Qt thread and validate admission again at confirmation. For direct launch, support only MSI product GUIDs verified through Windows Installer registration APIs for the selected scope; use the trusted system msiexec executable and literal argv `/x {GUID}`, no quiet flags or shell. Do not execute registry UninstallString or QuietUninstallString.
- [ ] Route other removable apps to the fixed Windows installed-apps URI after confirmation. Explain that the user selects the named app there. This handoff remains an active flow until the user clicks Finished/Cancel flow. Re-resolve identity before launch and consume confirmation once.
- [ ] After Finished, verify inventory using source coverage: absence means removed only when its source was successfully refreshed. Label disk delta "Observed free-space change", not attributed savings. Do not sum estimates as reclaimed storage.
- [ ] On close during an external flow, explain that the external installer continues. Persist only a generic unfinished-operation boolean, never app identity/history/commands, to warn on next startup without relaunching; block new scans until acknowledgement. Supported native installer-busy checks also block admission. Clear the flag only after flow completion/acknowledgement. This is a safety marker, not an installed-app inventory.
- [ ] Run tests and native Windows MSI validation using a disposable fixture app; commit/push `feat: coordinate confirmed app uninstall workflows`.

## Task 4: Persistent Apps view

**Interfaces:** `AppsBridge(parent=None, coordinator=None, discovery=None, usage=None, uninstaller=None)`.
Properties: model, busy, stale, coverageText, selectedDetails, confirmationDetails, uninstallActive, notice.
Slots: refresh(), cancelRefresh(), setSearch(text), selectApp(app_id), requestUninstall(), confirmUninstall(token), cancelConfirmation(), finishUninstall(), acknowledgeInterruptedFlow(), shutdown().
Model roles: appId, name, publisher, sizeText, exactBytesText, sizeKnown, lastOpenedText, iconUrl, actionAvailable.

- [ ] Write Qt tests for stale generation rejection, preserved previous results after failed refresh, identity-based selection through search/sort, duplicate display names, cancellation, confirmation state and suite switching. Assert no launch until confirmUninstall and no scan while uninstallActive.
- [ ] Run `python -m pytest tests/test_apps_bridge.py tests/test_apps_ui.py -q`; confirm failures.
- [ ] Implement one background discovery job at a time, cancellable bounded results and generation routing using existing daemon/read-only worker conventions. Keep uninstall launch on a dedicated path; shutdown must never kill an external installer. Apply models only on the Qt thread.
- [ ] Implement InstalledApps.qml and the StorageCleaner suite-local switcher. Add search, largest-first virtualized rows, size/source labels, exact details, confirmation and completion verification. Keep unknown sizes last. Do not persist inventories or usage.
- [ ] Load icons only from validated local app resources through a bounded adapter; reject remote paths and invalid references, use the built-in fallback. No arbitrary URL fetching. Keep large byte counts as strings across QML.
- [ ] Run Qt tests plus existing navigation tests. Render at desktop and 680×360, including 150% and 200% scale, long app names, unknown/partial inventory and open confirmation. Commit/push `feat: add Storage Cleaner Apps workspace`.

## Task 5: Windows verification and release preview

- [ ] Add native Windows smoke checks for installed-app enumeration and unsupported-history behavior. Controlled usage tests must compare against a known manual launch before claiming the source is supported.
- [ ] Test an interactive disposable-app uninstall, cancel, external installer still running, close/restart marker and verification. Never uninstall user software for testing.
- [ ] Run `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software python -m pytest -q`, `python -m ruff check .` and `git diff --check`. Run Windows and Ubuntu CI, inspect current-commit results and fix failures.
- [ ] Obtain the previously selected independent whole-branch review. Resolve identity, invocation, scan coordination and stale-state findings with regression tests.
- [ ] Build the Windows preview and verify packaged startup and QML assets. Record actual commit, CI run, artifact link and remaining clean-PC checks in README/progress/windows-validation docs. Clearly distinguish estimated sizes, usage coverage and Windows Settings handoff from direct uninstall.
- [ ] Commit/push verification notes on the feature branch; keep main unchanged.

## Self-review and handoff

Spec coverage: discovery/size Task 1; usage and provenance Task 2; confirmation/security/coordination Task 3; integration/responsiveness/icons Task 4; Windows and packaging Task 5. Review Focus cases are assigned above. Folder preview semantics remain unchanged, and the existing folder implementation plan remains active.

Execution method already chosen: native implementation with an independent final review. The user must review this written plan under Superpowers before Apps implementation begins. No additional execution-method choice is needed.

