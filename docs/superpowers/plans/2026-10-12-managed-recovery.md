# Managed Recovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move exact reviewed files into persistent Recovery, restore them safely, and permanently delete only separately confirmed Recovery selections.

**Architecture:** A Windows adapter keeps the validated file handle through same-volume rename or deletion. A transactional recovery journal records intent before each mutation and supports read-only reconciliation after interruption. A dedicated worker and Qt bridge own confirmations, shared admission, progress and safe shutdown.

**Tech Stack:** Existing Python 3.12+, PySide6/QML, ctypes Windows APIs, standard-library SQLite, pytest/pytest-qt, Ruff and the existing Windows CI/package workflows. No new runtime dependency is planned.

**Spec:** `docs/superpowers/specs/2026-10-12-managed-recovery-design.md`, approved October 12, 2026. Supersedes the blocked October 11 cleanup plan; do not resume its product tasks.

**Execution method:** Preserve native execution with one independent final review. Reuse the isolated `feature/storage-cleanup` worktree after inspecting status and applicable AGENTS.md. Publish focused commits into the established feature/draft-PR workflow; keep main unchanged.

## Global Constraints
- “Initial execution supports the user's profile volume only, and only when it is a ready local fixed NTFS volume.”
- “No cross-volume copy-and-delete fallback.”
- “Moving to Recovery does not reclaim space.”
- “Restore to the original location only.”
- “No automatic recursive directory cleanup.”
- “The main review cannot directly purge original files.”
- “Do not auto-empty, expire, purge on exit or automatically select all Recovery contents.”
- Runtime actions require separate one-use app confirmations; test only generated fixtures.
- No elevation, ownership takeover, follow-reparse fallback, pathname unlink fallback or overwrite-on-restore.
- Persist original paths only in the protected local recovery journal; never logs, telemetry or preferences.
- Purge and move/restore have independent release gates; do not enable an action whose native checks have not passed.

## Review Focus
- A profile path is redirected to a different volume or a reparse point: reject unsupported execution without relocating/deleting data (Task 2).
- A stale stored-entry selection survives refresh or acknowledgment: never act on a newer/replaced payload (Tasks 3 and 5).
- Disk fills between a successful move and its result commit: retain the intent and reconcile the payload after restart (Task 2).
- Another Dekko instance or an uninstall interruption exists: keep admission ownership correct, without startup reservation collisions (Tasks 2 and 4).
- The user closes during confirmation, or after purge disposition but before result delivery: cancel unused tokens; finish active work and retain unresolved records (Tasks 4 and 5).

## File map and shared records

New files under `src/dekko_tools/`:
- `services/recovery_models.py`: immutable records and state literals.
- `safety/windows_recovery.py`: held-handle validation, rename and terminal disposition.
- `safety/recovery_root.py`: known-folder discovery, ACL/root registration and named mutex.
- `services/recovery_journal.py`: SQLite records and transactional state changes.
- `services/recovery_service.py`: exact intent preparation, execution and reconciliation.
- `core/recovery_worker.py`: non-daemon lifetime and bounded Qt delivery.
- `bridge/recovery.py` and `ui/pages/Recovery.qml`: Recovery workflow and list.

Modify existing `bridge/storage.py`, `safety/storage_policy.py`, `bridge/apps.py`, `core/file_scan_coordinator.py`, `app.py`, `ui/Main.qml`, `ui/pages/StorageCleaner.qml` only for integration.

All records are frozen dataclasses:
- `FileStamp(volume_id: str, file_id: int, size: int, modified_ns: int, created_ns: int, links: int)`.
- `RecoveryRoot(path: Path, volume_id: str, file_id: int)`.
- `RecoveryCandidate(node: StorageNode, ancestors: tuple[StorageNode, ...])`.
- `RecoveryEntry(entry_id: str, original: Path, ancestors: tuple[tuple[str, str, int], ...], payload_name: str, stamp: FileStamp, root: RecoveryRoot, moved_at: str, state: str, revision: int, acknowledged: bool)`. Ancestor tuples contain canonical path, volume ID and file ID.
- `RecoveryOutcome(entry_id: str, status: str, reason: str, logical_bytes: int)`; status is moved/restored/deleted/skipped/failed/not-started/uncertain.
- `RecoveryIntent(token: str, action: str, revision: int, generation: str | None, entries: tuple[RecoveryEntry, ...], skipped: tuple[RecoveryOutcome, ...])`; action is move/restore/purge.
- `RecoveryProgress(processed: int, total: int, logical_bytes: int)`.

States match the spec exactly: preparing-move, stored, preparing-restore, preparing-purge, restored, deleted, conflict, uncertain. Journal state and UI outcome are distinct; e.g. a restore conflict preserves the stored payload.

Use the active project interpreter for commands below. Set `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software` for Linux tests. Windows-only tests must run on Windows; skips do not prove native behavior.

---

### Task 1: Prove held-handle move and restore
**Files:** Create `services/recovery_models.py`, `safety/windows_recovery.py`, `tests/native/test_recovery_handles.py`, `tests/test_recovery_models.py`; create `docs/windows-managed-recovery-validation.md`. Retain the earlier recycle probe as evidence, not a production adapter.

**Interfaces:** `WindowsRecoveryAdapter(root: RecoveryRoot, policy_factory)`; `hold_original(candidate: RecoveryCandidate)` and `hold_stored(entry: RecoveryEntry)` are context managers yielding `GuardedRecoveryFile`. The guard exposes `entry: RecoveryEntry`, `move_to_recovery() -> RecoveryOutcome`, `restore() -> RecoveryOutcome`, and releases handles at context exit. Task 5 adds purge. Preparation may acquire/release a guard to capture a stamp; execution must reacquire/revalidate it.

- [ ] Write failing fixture tests `test_move_restore_preserves_identity_and_payload`, `test_collision_never_overwrites`, `test_competing_rename_and_write_are_blocked`, `test_ancestor_replacement_is_blocked`, and `test_modified_or_unregistered_payload_is_rejected`. Assert source and restored file IDs/content match; destination occupants and unchecked sibling content remain unchanged. Each test owns a generated temporary root and files.
- [ ] Run `python -m pytest tests/native/test_recovery_handles.py tests/test_recovery_models.py -q` on Windows and record failures caused by absent behavior.
- [ ] Implement validated records and the adapter. Open regular source with GENERIC_READ|DELETE and FILE_SHARE_READ only; reject unsupported attributes, link counts, volume, identity and metadata. Open ancestors/destination directories with share-accounted directory access and deny-delete sharing, retaining them through mutation. Compare against frozen ancestry, canonical exclusions and protected locations. Directory-lock behavior must be demonstrated; metadata-only handles do not qualify.
- [ ] Implement rename through SetFileInformationByHandle/FileRenameInfo with a pinned destination directory, a validated single basename and ReplaceIfExists=false. Never close/reopen by path to perform the mutation. Capture the post-move stamp through the same handle; original creation/modification metadata must not be silently replaced with scan guesses.
- [ ] Add mapped/locked-file, reparse, hard-link, Unicode/long-path and unsupported-volume cases. A supported case must pass; an unsupported path form must return a precise skip with files intact. Prove Windows behavior for the exact access/structure layouts used.
- [ ] Rerun Windows tests to PASS, record OS/API details and failures in the validation document, then commit `feat: add guarded native recovery moves and restore`. If the candidate mechanism fails, keep it isolated and report the failing case; no UI capability may be enabled.

### Task 2: Register secure storage and reconcile journal interruptions
**Files:** Create `safety/recovery_root.py`, `services/recovery_journal.py`, `tests/test_recovery_journal.py`, `tests/native/test_recovery_root.py`; extend native fixture tests.

**Interfaces:** `open_recovery_root() -> RecoveryRoot` discovers LOCALAPPDATA via Windows and registers `DekkoTools/Recovery`; fixture tests inject only generated roots through a test fixture, not a user-facing path option. `RecoveryMutex(root: RecoveryRoot)` context manager excludes a second process. `RecoveryJournal(root: RecoveryRoot)`: `begin(entry: RecoveryEntry, action: str) -> RecoveryEntry`, `finish(entry_id: str, expected_revision: int, state: str, stamp: FileStamp | None = None) -> RecoveryEntry`, `entries() -> tuple[RecoveryEntry, ...]`, `acknowledge(entry_id: str, expected_revision: int) -> None`, `close() -> None`. Invalid action/state transitions raise.

- [ ] Write failing journal tests for committed intent surviving reopen, rollback on write failure, expected-revision rejection, all valid/invalid transitions, malformed payload basenames, corrupt database preservation and unresolved-entry retention. Assert a failed begin never permits mutation.
- [ ] Run `python -m pytest tests/test_recovery_journal.py tests/native/test_recovery_root.py -q`; confirm expected failures (Windows for native cases).
- [ ] Implement SQLite schema version 1, explicit transactions and synchronous=FULL. Store only the spec fields and operation ID/action; validate paths, UUID basenames, enum values and scalar ranges on read. Reject unsupported schema versions without modifying them. Do not silently create a replacement DB when an existing one fails integrity checks. Acknowledging a stored result sets acknowledged=true and increments revision; acknowledging terminal restored/deleted rows may remove them. Preserve uncertain/conflict mappings and never grant them purge eligibility.
- [ ] Establish and verify current-user/SYSTEM access, no inherited broad write grants, canonical root/volume IDs and no reparses before opening journal/payloads. Pin root guards across each batch. Use a named Windows mutex derived from user SID and root identity; abandoned ownership triggers reconciliation, not replay. Do not trust unregistered existing payloads.
- [ ] Write deterministic crash-point tests at before/after intent commit, native rename and result commit using a subprocess and real fixture journal. Reopen read-only for reconciliation: matching payload becomes stored; matching original only is classified from recorded action; both/neither/changed/missing volume becomes uncertain. An interrupted purge with missing payload remains uncertain. No automatic native call occurs on reopen.
- [ ] Add full-disk/result-commit failure, redirected profile volume, replaced root, DB corruption and competing-process tests. Verify generated files and unresolved records remain accessible and app reset code never removes Recovery.
- [ ] Rerun tests to PASS, including Task 1 native tests; commit `feat: persist and reconcile recovery operations`.

### Task 3: Bind frozen selections to one-use recovery operations
**Files:** Create `services/recovery_service.py`, `tests/test_recovery_service.py`. Modify `bridge/storage.py`, `safety/storage_policy.py`, `tests/test_storage_bridge.py`, `tests/test_storage_policy.py`.

**Interfaces:** `RecoveryService(adapter, journal)`: `prepare_move(snapshot: StorageSnapshot, review: StorageReview, revision: int) -> RecoveryIntent`, `prepare_entries(action: str, entry_ids: tuple[str, ...], revision: int) -> RecoveryIntent`, `invalidate() -> None`, `execute(intent: RecoveryIntent, cancel: threading.Event, emit: Callable[[RecoveryProgress], None]) -> tuple[RecoveryOutcome, ...]`, `reconcile() -> tuple[RecoveryEntry, ...]`. Task 3 permits only move/restore; purge raises until Task 5. `StorageBridge.exportRecoveryReview() -> tuple[StorageSnapshot, StorageReview, int]` exports after projection settles; `invalidateAfterRecovery() -> None` requires a rescan.

- [ ] Write failing tests: selected parent with excluded child/new file produces exactly the reviewed eligible set; stale generation/revision and duplicate token consumption cannot mutate; unknown IDs/directories/protected files reject; other volumes skip; a selection projection cannot change a frozen intent; refreshed stored entries invalidate old selections.
- [ ] Run `python -m pytest tests/test_recovery_service.py tests/test_storage_bridge.py tests/test_storage_policy.py -q`; confirm expected failures.
- [ ] Implement immutable intents with unpredictable tokens and atomic one-use consumption. Journal begin precedes every native call; reacquire a guard and revalidate at execution even after preparation. Serialize the batch under the process mutex and the later bridge reservation. Keep the original file mapping before movement, and update stored stamp only from the guarded result.
- [ ] Implement read-only reconciliation from Task 2's cases and preserve uncertainty. Reject mutation while root/journal integrity is unresolved. Per-item failures are explicit; uncertain native outcome or journal failure stops the batch. Cancellation marks remaining items not-started and never retries completed items.
- [ ] Add result accounting, missing/changed restore parent, collision, mid-batch cancel, post-mutation journal failure and replay tests. Assert one outcome per frozen item and no purge invocation from move/restore.
- [ ] Exclude Recovery from ordinary inventory traversals and selection; retain protected AppData policy except the native service's registered payload exception. Clear stale scan action state after changes while retaining readable results labeled stale.
- [ ] Rerun targeted tests to PASS and commit `feat: execute confirmed recovery selections`.

### Task 4: Add worker, move/restore UI and safe admission
**Files:** Create `core/recovery_worker.py`, `bridge/recovery.py`, `ui/pages/Recovery.qml`, `tests/test_recovery_worker.py`, `tests/test_recovery_bridge.py`, `tests/test_recovery_ui.py`. Modify `app.py`, `bridge/apps.py`, `core/file_scan_coordinator.py`, `ui/Main.qml`, `ui/pages/StorageCleaner.qml` and relevant existing tests.

**Interfaces:** `RecoveryWorker(service, parent=None)`: `submit(operation: Callable) -> str`, `cancel() -> None`, `request_close() -> bool`, signals `progress(str, object)`, `finished(str, object)`, `failed(str, str)`, `idle()`. All service/journal access stays on its owned non-daemon thread, with one operation at a time. `RecoveryBridge(storage, coordinator, worker, parent=None)`: slots `prepareMove()`, `prepareRestore()`, `confirm()`, `cancel()`, `refresh()`, `setChecked(str, bool)`, `setSearch(str)`, `acknowledge()`; properties `state`, `notice`, `model`, `confirmationModel`, `selectedCount`, `selectedBytesText`, `progressText`, `canMove`, `canRestore`. Controller exposes `recoveryTools` and `requestClose() -> bool`.

- [ ] Write failing tests for reservation ownership during preparation/confirmation/work, confirmation cancellation, second instance, stale worker results, retained selection by entry ID, all checkboxes initially unchecked, search/sort stability and simultaneous uninstall/recovery startup notices.
- [ ] Add `FileScanCoordinator.set_recovery_block(owner: str, blocked: bool) -> None` for mutation blockers independent of active reservations. Read-only scans remain possible when no operation runs; scans/apps/recovery all respect an active reservation. Unresolved recovery prevents new mutation, and one owner's acknowledgment cannot clear another owner's blocker. Adapt AppsBridge startup without double-reserving.
- [ ] Run `python -m pytest tests/test_recovery_worker.py tests/test_recovery_bridge.py tests/test_recovery_ui.py tests/test_apps_bridge.py tests/test_file_scan_coordinator.py -q`; verify expected missing-behavior failures.
- [ ] Implement one owned non-daemon worker, latest-progress coalescing at 10 Hz and guaranteed terminal delivery. Open/close SQLite on that thread. Keep telemetry/navigation responsive, guard Qt updates by task IDs and never discard active native work.
- [ ] Implement the Recovery list with original name/location, size, moved time and status, descending-size sort and search. Wire exact Move/Restore confirmations with “Files remain on this drive and still use storage. You can restore them from Recovery.” Show collision/uncertainty reasons without overwriting files. Purge stays unavailable here.
- [ ] Connect window close: unused confirmations are invalidated; active work gets cancellation and exit is deferred until idle after journal settlement. Handle direct application quit paths consistently. Add blocked-worker heartbeat, close-during-confirmation/work and late-signal tests; assert the process does not exit with a running mutation.
- [ ] Rerun targeted/full tests to PASS, render compact and 150%/200% layouts, then commit `feat: expose persistent recovery and restore workflow`.

### Task 5: Add separately confirmed permanent purge
**Files:** Extend `safety/windows_recovery.py`, `services/recovery_service.py`, `bridge/recovery.py`, `ui/pages/Recovery.qml`; create `tests/native/test_recovery_purge.py` and extend service/worker/UI tests.

**Interfaces:** `GuardedRecoveryFile.purge() -> RecoveryOutcome`; `RecoveryBridge.preparePurge()`, `setPurgeAcknowledged(bool)`, property `purgeAcknowledged`. Task 3 `prepare_entries('purge', ...)` becomes available only for validated, acknowledged stored entries. Reset acknowledgment on every dialog, selection revision and cancellation; backend confirm enforces it as well as QML.

- [ ] Write failing tests for purge invoked without acknowledgment, wrong action token, stale revision, replaced/modified payload, original-path input, unknown files in Recovery, extra hard link, invalid recovery root and double confirmation. Assert zero disposition calls and unchanged fixture data in each rejection.
- [ ] Run `python -m pytest tests/native/test_recovery_purge.py tests/test_recovery_service.py tests/test_recovery_ui.py -q` on Windows and confirm expected failures.
- [ ] Implement guarded FileDispositionInfo on the same validated stored-file handle only. Commit preparing-purge first, request disposition, close/release safely and verify completion. Failure/ambiguous completion preserves a record; no raw-path delete, force flags or automatic retry. Do not change move/restore into purge on error.
- [ ] Add explicit confirmation list/count/size, acknowledgment checkbox and “Permanently delete N files” button with “These files will not go to the Recycle Bin and cannot be restored by Dekko.” Require prior acknowledgment of moved results before purge eligibility. Restored/deleted entries cannot reappear as purge candidates.
- [ ] Test fixture removal, unchecked payload survival, cancellation, failure before/after disposition, process interruption and result-delivery loss. Verify missing data after interrupted purge is uncertain, and acknowledgment cannot make it eligible again. Test legitimate filesystem delays without prematurely reporting deleted.
- [ ] Show logical bytes deleted, not guaranteed space savings; omit the optional free-space-delta feature in this first version. State that deletion is not secure erasure.
- [ ] Rerun the whole Windows suite and lint to PASS, record independent native purge evidence, and commit `feat: add explicit permanent purge for recovery selections`.

### Task 6: Review and deliver a verified Windows build
**Files:** Update `README.md`, `docs/windows-validation.md`, `docs/windows-managed-recovery-validation.md` and the execution ledger. Use existing `.github/workflows/ci.yml` and `build-windows.yml`, adding only required fixture coverage if necessary.

- [ ] Run full `python -m pytest -q` and `python -m ruff check .` on Windows and Linux. Record counts/skips and exact code commit. No missing native safety case may be represented as passing.
- [ ] Run packaged Windows fixture tests for move, app restart, restore, occupied destination, permanent purge, partial cancellation and shutdown. Verify original paths/content survive restore and excluded files remain. Test only generated fixtures.
- [ ] Perform the required independent whole-branch review using the spec, plan, Review Focus and ledger decisions. Fix Important/Critical findings with reproduced failing tests, then pass the relevant/full required checks.
- [ ] Publish focused code/evidence commits and update draft PR #5. Deliver the tested Windows artifact with clear Recovery/Restore/Permanently delete instructions, supported-volume limit and remaining limitations. Do not merge main or imply unsupported drives are cleanable.
- [ ] Keep any disabled/unvalidated actions explicit. If a native release gate fails, retain the diagnostic evidence and report the actual blocker rather than claiming the whole feature complete.

## Self-review

Spec coverage: exact selection/protection → Tasks 1/3; same-handle mutation → Tasks 1/5; root/journal/reconciliation/privacy → Task 2; admissions, second process and close → Tasks 2/4; confirmations/UI → Tasks 4/5; native/package evidence → Task 6. Interfaces above are shared definitions; later tasks extend rather than replace them. Persistent journal and same-volume limitation are intentional approved trade-offs. There is no automatic purge or direct original-file deletion. Written-plan review precedes implementation; the previously selected native execution method remains in effect.
