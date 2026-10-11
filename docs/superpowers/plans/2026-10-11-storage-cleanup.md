# Recoverable Storage Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable confirmed recycling of exactly reviewed files, preserving exclusions and reporting reliable per-file outcomes.

**Architecture:** First validate the Windows identity-to-recycle contract in disposable fixtures. Only after that gate passes, connect a sequential cleanup service and owned non-daemon STA worker to the existing storage review and shared coordinator. Unsupported or unproven execution remains disabled.

**Tech Stack:** Existing Python/PySide6/QML application, Windows native APIs and COM, pytest/pytest-qt, Ruff, existing Windows CI and packaging.

**Spec:** `docs/superpowers/specs/2026-10-11-storage-cleanup-design.md` (user approved October 11, 2026).

**Execution:** Preserve the selected native method: implement inline, then one independent final review. Keep main stable; inspect AGENTS.md and the existing feature branch before execution, using the worktree skill to establish isolation. Commit focused changes and publish through the available authenticated GitHub connector when shell authentication is unavailable.

## Global Constraints
- “Move reviewed files to Recycle Bin”.
- No permanent deletion, global Bin emptying, directory removal, elevation, application termination or automatic retry.
- “Recycled files continue to occupy disk space until the user empties them through Windows.”
- “Initially restrict execution to validated local fixed NTFS volumes; removable, network, unsupported filesystems and multiple-hard-link files are skipped.”
- Preserve excluded, newly created and unobserved files; process frozen file IDs, never recursive directory targets.
- Any mismatch or uncertain identity skips the item. Actual mutation requires preventive identity and recycle-only guarantees.
- “Successful stress runs alone are insufficient proof.”
- Test only uniquely named disposable fixtures; no user-wide scans or real user data removal.
- No filenames in persisted markers, ordinary logs or preferences. No private staging in this version.
- The mutation worker is owned and non-daemon; keep the process alive until active native work settles.

## Review Focus
- Both uninstall and cleanup pending markers survive a crash: startup must show both without double-reserving the coordinator (Task 5).
- A selection projection finishes after confirmation preparation begins: a stale generation or revision must never change the approved set (Tasks 2 and 5).
- A file has Unicode or long-path aliases: the adapter must canonicalize or reject it without targeting another item (Task 1).
- An exception happens after native mutation but before a completion callback: stop, mark uncertain and retain the pending marker (Tasks 3 and 4).
- A close request occurs while confirmation or native work is pending: cancel unused intent; defer exit during native work without blocking Qt (Tasks 4 and 5).

## File and interface map
New files under `src/dekko_tools/`:
- `services/cleanup_models.py`: frozen item, intent, validation, outcome and progress records.
- `services/windows_recycle.py`: Windows capability, identity validation, STA-native recycling, fixed Bin opener.
- `services/storage_cleanup.py`: one-use intents and sequential result accounting.
- `services/cleanup_marker.py`: atomic path-free pending marker.
- `core/cleanup_worker.py`: non-daemon mutation lifetime and bounded Qt event delivery.
- `bridge/cleanup.py`: confirmation, progress, recovery and coordinator ownership.

Modify `bridge/storage.py` only for exporting the exact frozen review and invalidating stale snapshots; modify `app.py`, `bridge/apps.py`, `core/file_scan_coordinator.py` and the existing QML for admission, startup recovery and safe close integration. Avoid moving unrelated services.

Commands below use the project interpreter, `python`; activate the existing environment first. Linux Qt verification sets `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software`. Native recycling checks must run on Windows, with fixture restore verified there.

---

### Task 1: Establish the native capability gate
**Files:** Create `tests/native/test_recycle_contract.py`, `tests/native/recycle_contract_probe.py`, and `docs/windows-recycle-contract.md`. Inspect `safety/windows_reader.py`, `safety/windows_paths.py` and `safety/storage_policy.py`; do not treat their read contracts as mutation authorization.

**Interfaces:** Probe returns a JSON report with `supported: bool`, `reason: str`, `platform: str`, `cases: list` and `contract_references: list[str]`. It is fixture-only, not callable from product UI.

- [ ] Write a probe harness restricted to its own temporary directory and fixture IDs. An externally supplied directory, reparse fixture root or non-fixture target must raise before native mutation. Its initial capability report must be unsupported.
- [ ] Run `python -m pytest tests/native/test_recycle_contract.py -v`; assert fixtures outside the owned root cannot reach the native adapter and the unproven default cannot recycle.
- [ ] Read authoritative native contracts and document precisely how identity, ancestor stability and write exclusion remain effective through shell mutation. Evaluate explicit recycle-on-delete, no connected-item expansion, no recursive targets, no Yes-to-All and no elevation. Record actual flags, API signatures, OS assumptions and restore semantics. Do not infer identity stability from IShellItem binding.
- [ ] Implement only the disposable probe needed to test a contract supported by those references. If no such contract exists for the chosen shell approach, record a BLOCKED decision and stop this plan before Task 2. Do not quietly replace the design with path checks or staging.
- [ ] Add synchronized competing-process cases: replace file/ancestor/root at the mutation boundary, write through an existing handle, alias/Unicode/long path, protection lookup failure, reparse/offline entry, multiple links, unsupported volume, locked file, drive loss, disabled/full/unavailable Bin and changed shell settings. Assert replacement/unchecked files remain unchanged; each admitted original is recoverable at its original location or remains intact.
- [ ] Run native cases on Windows using only fixtures. Record per-item completion and restoration evidence; inaccessible scenarios are BLOCKED, not passing skips. Stress testing supplements the contract evidence.
- [ ] Commit the harness and report. PASS requires both documented preventive guarantees and native evidence for every required scenario. BLOCKED is a valid feasibility result, but does not complete the requested feature; present the limitation and a separately reviewed alternative.

### Task 2: Freeze and validate cleanup intents (requires Task 1 PASS)
**Files:** Create `services/cleanup_models.py`, `services/storage_cleanup.py`, `tests/test_storage_cleanup.py`. Modify `bridge/storage.py` and `tests/test_storage_bridge.py`.

**Interfaces:**
- `CleanupItem(node: StorageNode, ancestors: tuple[StorageNode, ...])`.
- `Validation(eligible: bool, reason: str)`.
- `CleanupIntent(token: str, generation: str, revision: int, items: tuple[CleanupItem, ...], skipped: tuple[CleanupOutcome, ...])`.
- `CleanupOutcome(node_id: str, status: str, reason: str, logical_bytes: int)`; statuses exactly `recycled/skipped/failed/not-started/uncertain`.
- `CleanupProgress(processed: int, total: int, recycled_bytes: int)`.
- `RecycleAdapter.validate(item: CleanupItem) -> Validation`; `recycle(item: CleanupItem) -> CleanupOutcome` revalidates within the proven native contract.
- `CleanupService.prepare(snapshot: StorageSnapshot, review: StorageReview, revision: int) -> CleanupIntent`, `invalidate() -> None`.
- `StorageBridge.exportCleanupReview() -> tuple[StorageSnapshot, StorageReview, int]` runs only after projection settles; frozen copies, no worker-owned mutable selection escape.

- [ ] Write failing tests: stale generation raises, IDs missing from snapshot raise, directories/protected nodes cannot become mutation items, duplicates are deduplicated, unchecked/new files are absent, ancestor records are retained, and a late projection cannot overwrite the exported review revision.
- [ ] Run `python -m pytest tests/test_storage_cleanup.py tests/test_storage_bridge.py -q`; confirm failures exercise missing behavior.
- [ ] Implement the records and preparation methods above. Assign an unpredictable one-use token, hold immutable items, collect validation skips, and invalidate intents on selection revision or successful scan replacement. Reject preparing while projection is pending. Empty eligible lists cannot be confirmed.
- [ ] Rerun those tests to PASS and commit `feat: freeze validated storage cleanup intents`.

### Task 3: Execute once and account for every file
**Files:** Extend `services/storage_cleanup.py`; create `services/windows_recycle.py`, `tests/test_windows_recycle.py`; extend `tests/test_storage_cleanup.py`.

**Interfaces:** `CleanupService.execute(token: str, generation: str, revision: int, cancel: threading.Event, emit: Callable[[CleanupProgress], None]) -> tuple[CleanupOutcome, ...]`. `WindowsRecycleAdapter` implements Task 2's adapter and `open_recycle_bin() -> None` with a fixed shell destination, no user-controlled command.

- [ ] Write failing tests: concurrent/double token consumption admits one batch; wrong generation/revision admits none; cancellation before first item yields all not-started; cancellation during first item admits no second item; a changed item is skipped; incomplete native evidence yields uncertain and stops subsequent work. Every frozen item has exactly one terminal outcome.
- [ ] Run `python -m pytest tests/test_storage_cleanup.py tests/test_windows_recycle.py -q` and verify expected failures.
- [ ] Implement atomic token consumption and sequential execution. Revalidate each item at use, preserve prep skips, and stop on uncertain outcomes. Never report queued success as recycling.
- [ ] Port only the proven Task 1 adapter contract to `WindowsRecycleAdapter`. Use actual per-item completion, cancellation and recycled identity evidence. Unsupported/non-Windows capability returns a reason without mutation. Do not add permanent-delete primitives.
- [ ] Run unit tests plus Task 1 Windows fixture tests against the production adapter; verify restored payload and original destination. Commit `feat: recycle confirmed storage items with per-file outcomes`.

### Task 4: Own operation lifetime and interrupted-operation state
**Files:** Create `services/cleanup_marker.py`, `core/cleanup_worker.py`, `tests/test_cleanup_marker.py`, `tests/test_cleanup_worker.py`.

**Interfaces:**
- `CleanupMarker(path: Path)`: `write(operation_id: str, count: int) -> None`, `pending() -> bool`, `acknowledge() -> None`.
- `CleanupWorker(service: CleanupService, marker: CleanupMarker, parent=None)`: `start(intent: CleanupIntent) -> None`, `cancel() -> None`, `request_close() -> bool` (true only when safe to quit), read-only `running: bool`; signals `progress(object)`, `finished(object)`, `failed(str)`, `idle()`.

- [ ] Write failing tests: marker contains only operation ID/count; atomic write failure prevents native calls; malformed marker means pending; callback exception after mutation leaves marker pending; a blocked fake native call keeps the non-daemon worker alive; cancel admits no next item; Qt remains responsive; double close requests are idempotent.
- [ ] Run `python -m pytest tests/test_cleanup_marker.py tests/test_cleanup_worker.py -q` and confirm failures.
- [ ] Implement atomic marker write/flush before first mutation, and owned non-daemon STA execution. Coalesce progress at 10 updates/sec with a bounded queue and a guaranteed terminal result. UI polls/drains on Qt; native worker never writes Qt models directly. Finish a current native call before releasing worker/COM resources.
- [ ] Keep marker until explicit terminal-result acknowledgment; uncertain results require acknowledgment plus rescan. Marker deletion errors remain visible/pending. Close during work requests cancellation and returns false immediately; never block Qt waiting on join.
- [ ] Rerun tests to PASS, including a subprocess fixture proving process lifetime, and commit `feat: preserve cleanup lifetime and interruption state`.

### Task 5: Wire confirmation, recovery and safe close
**Files:** Create `bridge/cleanup.py`, `tests/test_cleanup_bridge.py`, `tests/test_cleanup_ui.py`. Modify `bridge/storage.py`, `bridge/apps.py`, `core/file_scan_coordinator.py`, `app.py`, `ui/Main.qml`, `ui/pages/StorageCleaner.qml`.

**Interfaces:** `CleanupBridge(storage, coordinator, service, worker, marker, parent=None)`; Qt properties `state`, `notice`, `canPrepare`, `canConfirm`, `resultsModel`, `eligibleCount`, `eligibleBytesText`, `progressText`; slots `prepare()`, `confirm()`, `cancel()`, `acknowledge()`, `openBin()`. Controller exposes constant `cleanupTools` and `requestClose() -> bool`. `StorageBridge.invalidateAfterCleanup() -> None` disables further actions on the stale snapshot.

- [ ] Write failing tests for states READY/PREPARING/CONFIRMING/RUNNING/RESULTS/INTERRUPTED; confirmation cancel does not mutate; stale token cannot confirm; apps/scans cannot start while cleanup owns reservation; failed preparation releases only its token; telemetry/navigation remain usable.
- [ ] Add failing tests for simultaneous uninstall and cleanup markers: both notices appear, startup does not throw, scans stay blocked until both are acknowledged. Add a coordinator recovery-block API `set_recovery_block(owner: str, blocked: bool) -> None` independent of external reservation tokens; admission checks both and per-owner acknowledgment cannot clear the other block.
- [ ] Add failing QML tests for exact action text, eligible counts, skip reasons, the “disk space is not yet reclaimed” explanation, retained exclusions, cancel/results and fixed Bin opener. Assert no permanent-delete action exists.
- [ ] Add close tests: confirmation is cancelled and exit allowed; native work defers window close until `idle()`; the normal aboutToQuit path cannot discard pending mutation. Test late projection and worker signals after close.
- [ ] Run `python -m pytest tests/test_cleanup_bridge.py tests/test_cleanup_ui.py tests/test_file_scan_coordinator.py tests/test_apps_bridge.py tests/test_storage_bridge.py -q`; confirm failures.
- [ ] Implement bridge admission with `reserve_external('cleanup')` through preparation, confirmation and native settlement. Add recovery blocks to coordinator/apps startup without changing uninstall semantics. Keep raw paths session-only.
- [ ] Connect QML confirmation, per-file results, progress, cancel and acknowledgment. Replace preview-only copy only when runtime capability is proven. Invalidate storage after any mutation or uncertainty, requiring rescan; never call logical moved bytes “space freed”.
- [ ] Wire Main.qml closing to Controller.requestClose and retry close only once native work settles. Account for other application quit paths in Controller shutdown.
- [ ] Rerun targeted tests to PASS; inspect compact window and 150%/200% layouts. Commit `feat: connect recoverable cleanup review and results`.

### Task 6: Verify and deliver the feature branch
**Files:** Update `README.md`, `docs/windows-validation.md`, `docs/windows-recycle-contract.md` and execution progress ledger. Use existing tests/build workflows; add only the narrowly scoped fixture job if needed.

- [ ] Run `python -m ruff check .` and full `python -m pytest -q` on Linux and Windows. Separate platform skips from required native gate cases; no skipped mandatory capability case counts as release evidence.
- [ ] Build the Windows executable with the existing packaging workflow. Smoke-test startup, confirmation, cancellation and recycling/restoring owned fixtures in the packaged app. Record exact commit/run/artifact identifiers.
- [ ] Use the required independent final review, focusing on the native proof, per-item outcomes, races, markers and shutdown. Fix actionable findings and rerun only relevant checks plus required gates.
- [ ] Commit docs with actual evidence and precise remaining limits. Publish feature commits and update the draft PR; do not merge main. Provide the tested download, restore instructions and explicit reminder that Bin contents still occupy storage.
- [ ] If Task 1 or a later release gate is blocked, publish the findings and honest status without a working cleanup claim. Do not ship an enabled action behind unverified assumptions.

## Self-review
Coverage maps: preservation/intent → Task 2; native protection and recycling → Tasks 1/3; cancellation/results → Tasks 3/4; crash/close → Tasks 4/5; UI/admission → Task 5; release → Task 6. The native gate deliberately prevents production work when the approved contract cannot be proven; it is not permission to invent a weaker fallback. Existing native execution choice is preserved. Implementation starts after written-plan review.
