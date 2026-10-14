# Storage Explorer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a drive-wide, largest-first Storage Cleaner explorer with folder navigation, nested selection/exclusions and exact read-only cleanup previews.

**Architecture:** A Windows drive-discovery service feeds a bounded metadata tree scanner. An immutable snapshot drives a separate pure selection model and a persistent Qt bridge; expensive projections run off the UI thread. Reuse the existing global file-scan coordinator and compact QML shell without changing other tools' safety policies.

**Tech Stack:** Python 3.12, existing pinned PySide6/Qt Quick, standard-library dataclasses/threading/ctypes, pytest/pytest-qt and Ruff. No new runtime dependency.

**Spec:** `docs/superpowers/specs/2026-10-11-storage-explorer-design.md` (approved by the user October 11, 2026).

## Global Constraints

- The initial target is all ready fixed drives; list the actual targets before the user presses Scan. Removable drives are opt-in.
- Do not elevate privileges, take ownership, unlock files or disable protection.
- Do not follow junctions, symbolic links, mount-point reparses or offline/cloud placeholders.
- Results stay in memory for the session. File paths are not written to app logs or persisted with preferences.
- Global bounds across all targets: 100,000 retained nodes including directories, one million inspected entries, and 10,000 pending directories.
- Totals represent logical bytes, not physical reclaimable space. Incomplete ancestor totals are labeled “at least”.
- All cleanup selections start unchecked. Selecting an eligible folder includes its currently observed eligible descendants.
- A parent selection never authorizes recursive directory deletion. Excluded descendants, unobserved contents, empty directories and files created after scanning are retained.
- This milestone is **Preview only — cleanup is not enabled yet**. No delete/recycle service or working Delete button is included.
- Reuse FileScanCoordinator owner `cleaner`; maintain one application-wide file scan and independent telemetry.
- Figma synchronization remains deferred; use the current approved JARVIS visual direction.

## Review Focus

1. A drive vanishes after discovery: retain other targets, mark the failed target and ancestors incomplete (Task 2).
2. A selected folder is renamed or replaced before Open folder: do not open the replacement; preserve selection and show a notice (Task 4).
3. A previous projection finishes after a newer scan/navigation request: discard it using generation and request sequence, with no UI rollback (Task 4).
4. Non-ASCII/long paths and names equal under case folding: deterministic ordering and distinct stable selections (Tasks 2 and 3).
5. A 100,000-node subtree is selected while telemetry is active: queue bounded work, keep the event loop responsive, and prevent conflicting selection/review actions until its result arrives (Tasks 4 and 6).

## File map

| File | Responsibility |
| --- | --- |
| `services/storage_models.py` | Immutable query, drive, node, progress, snapshot and review records |
| `services/windows_drives.py` | Windows ready-drive and canonical volume identity discovery |
| `safety/storage_policy.py` | Inventory checks and separate cleanup-preview eligibility |
| `services/storage_inventory.py` | Bounded tree enumeration, coverage, totals and ordering |
| `core/storage_selection.py` | Pure snapshot-bound selection and review projection |
| `bridge/storage_model.py` | Virtualized visible-directory and review list models |
| `bridge/storage.py` | Persistent Qt state, worker ownership and generation routing |
| `ui/pages/StorageCleaner.qml` | Scan, browse, details and review UI |
| `app.py`, `ui/Main.qml` | Composition and existing cleaner route integration |
| `tests/test_storage_*.py` | Model, policy, scanner, selection and Qt regression suites |

## Task 1: Windows discovery and immutable contracts

**Files:** Create `src/dekko_tools/services/storage_models.py`, `src/dekko_tools/services/windows_drives.py`, `src/dekko_tools/safety/storage_policy.py`, `tests/test_storage_discovery.py`, `tests/test_storage_policy.py`.

**Interfaces:**
- `DriveTarget(id: str, root: Path, label: str, kind: str, ready: bool, reason: str, volume_id: str | None)`.
- `StorageQuery(roots: tuple[Path, ...], exclusions: tuple[Path, ...] = ())`.
- `StorageNode(id: str, parent_id: str | None, path: Path, kind: str, identity: tuple[int, int] | None, logical_bytes: int | None, modified_ns: int | None, eligible: bool, protection_reason: str, complete: bool, file_count: int)`.
- `StorageProgress(task_id: str, inspected: int, retained: int, skipped: int, elapsed_seconds: float, skip_counts: tuple[tuple[str, int], ...], limit_reason: str)`.
- `StorageSnapshot(generation: str, roots: tuple[str, ...], nodes: tuple[StorageNode, ...], children: tuple[tuple[str, tuple[str, ...]], ...], progress: StorageProgress, outcome: str)`.
- `SelectionProjection(generation: str, selected_ids: frozenset[str], checked_counts: tuple[tuple[str, int], ...], eligible_counts: tuple[tuple[str, int], ...], logical_bytes: int)` and `StorageReview(generation: str, file_ids: tuple[str, ...], logical_bytes: int, excluded_count: int, protected_count: int)`.
- `discover_drives() -> tuple[DriveTarget, ...]`; `coalesce_roots(roots: tuple[Path, ...], policy: StoragePolicy) -> tuple[Path, ...]`.
- `StoragePolicy.inspect(path: Path, root: Path) -> tuple[stat_result | None, str | None]`, `validate_root(root: Path) -> Path`, `canonical_root(root: Path) -> tuple[str, str]` (volume ID, relative canonical path), `eligibility(path: Path, kind: str) -> tuple[bool, str]`; `make_storage_policy(exclusions: tuple[Path, ...], app_paths: tuple[Path, ...]) -> StoragePolicy`.

- [ ] Write fixture-based failing tests: fixed drive defaults, removable opt-in classification, unavailable drive reason, overlapping roots, two aliases of the same volume, unsupported network/device roots, protected directory metadata readable but ineligible, failed known-folder discovery disables all eligibility, and unchanged existing general scanner protection.
- [ ] Run `python -m pytest tests/test_storage_discovery.py tests/test_storage_policy.py -q`; verify failures identify missing behavior.
- [ ] Implement immutable records and injected Windows API adapters. Validate absolute local roots. Discover fixed/removable types and canonical volume identities with Windows APIs; never trust environment strings alone. Inventory policy rejects reparses/offline/excluded ancestors but does not suppress ordinary protected metadata. Eligibility blocks protected locations, aliases, drive/profile roots, unavailable identities and Dekko's own data. Non-Windows production discovery reports unsupported; portable fixtures inject adapters.
- [ ] Run both test files, including native Windows API/junction/alias fixtures in CI; retain platform skips elsewhere. Run existing path-policy tests to prove no weakening.
- [ ] Commit/push `feat: add storage discovery and separate inventory policy`.

## Task 2: Bounded folder tree scanner

**Files:** Create `src/dekko_tools/services/storage_inventory.py`, `tests/test_storage_inventory.py`. Consume Task 1 contracts and existing `ScanEvent` from `services/file_models.py`.

**Produces:** `scan_storage(task_id: str, query: StorageQuery, policy: StoragePolicy, cancel: Event, emit: Callable, *, max_nodes=100_000, max_inspected=1_000_000, max_pending=10_000) -> StorageSnapshot`.

- [ ] Write a nested fixture with a 10-byte file, a subfolder containing 30 bytes, and an empty folder. Assert root total `40`, child order `[subfolder, file, empty]`, explicit empty node, correct parent IDs, and file count `2`. Add equal-casefold-name and Unicode-path fixtures with distinct stable IDs. Assert hard-link directory entries both contribute logical bytes.
- [ ] Add failing tests for one global bound across multiple roots; cancellation; unavailable/disconnected roots; metadata replacement during enumeration; protected/unselectable descendants; skipped reparse/offline entries; ancestor incomplete propagation; and overlap coalescing. For `max_nodes=3`, assert `len(snapshot.nodes) <= 3`, partial outcome, and no false completed ancestor.
- [ ] Run `python -m pytest tests/test_storage_inventory.py -q` and inspect expected failures.
- [ ] Implement iterative traversal with root/directory identity rechecks, explicit directory nodes, bounded queues and progress at most every 100 ms. Reuse safe metadata inspection ideas from `filesystem.py` without changing its flat generator contract. Store a single parent per node, build child maps once, aggregate bottom-up and sort each child list by descending logical bytes, normalized name, original name and stable ID; unknown sizes sort last. Return explicit partial/failed-target metadata. Use `ScanEvent(task_id, 'progress', progress)` for coordinator-compatible delivery.
- [ ] Run scanner tests and existing file-scanning regressions. A fixture emits no file content reads and records all expected skip reasons.
- [ ] Commit/push `feat: scan bounded storage trees with largest-first totals`.

## Task 3: Selection and exact preview semantics

**Files:** Create `src/dekko_tools/core/storage_selection.py`, `tests/test_storage_selection.py`.

**Consumes:** Task 1 snapshot/projection/review records.

**Produces:** `StorageSelection(snapshot: StorageSnapshot)` with `set_checked(node_id: str, checked: bool) -> SelectionProjection`, `projection() -> SelectionProjection`, `review() -> StorageReview`. The object is worker-owned, never called concurrently. Only file IDs are stored as selected; directory checkbox state is computed from eligible descendant counts.

- [ ] Write failing tests selecting a parent with files of `10` and `30` bytes: total `40`; uncheck the 10-byte child: total `30`, mixed parent, review contains only the 30-byte ID; reselect parent: total `40`; uncheck parent: empty. Extend to nested folder exclusions, protected children, no eligible children, overlapping ancestor toggles and stable selection across sort/navigation.
- [ ] Add tests that unknown/generation-mismatched IDs are rejected, new files outside the snapshot never enter review, review lists are deduplicated and size-descending, empty directories never become file operations, and drive/profile root selection is rejected.
- [ ] Run `python -m pytest tests/test_storage_selection.py -q` and confirm RED.
- [ ] Implement selection as a file-ID set with precomputed tree indices. Build ancestor eligible/selected counts without scanning the entire tree for each visible row. Excluded count means eligible snapshot files not selected, avoiding counting protected files twice. These functions remain pure in effect outside their in-memory object: no filesystem changes and no rescan.
- [ ] Run selection tests and verify source contains no unlink/rmdir/recycle operation.
- [ ] Commit/push `feat: add nested storage selections and exact review projections`.

## Task 4: Persistent Qt bridge and bounded projection worker

**Files:** Create `src/dekko_tools/bridge/storage_model.py`, `src/dekko_tools/bridge/storage.py`, `tests/test_storage_bridge.py`. Modify `src/dekko_tools/app.py` for persistent `storageTools` ownership.

**Produces:** `StorageBridge(parent=None, coordinator=None, policy_factory=None, drive_provider=None, opener=None)`; properties `model`, `reviewModel`, `drives`, `breadcrumbs`, `selectedDetails`, `busy`, `projectionBusy`, `state`, `notice`, `summary`, `selectedBytesText`, `selectedCount`, `activeScanOwner`.

**Slots:** `refreshDrives()`, `setDriveSelected(drive_id: str, selected: bool)`, `setFolderRoot(url: QUrl)`, `startScan()`, `cancelScan()`, `openDirectory(node_id: str)`, `goBack()`, `inspectNode(node_id: str)`, `setChecked(node_id: str, checked: bool)`, `showReview()`, `closeReview()`, `openSelectedFolder()`, `shutdown()`.

**Model roles:** `nodeId`, `name`, `kind`, `sizeText`, `exactBytesText`, `modifiedText`, `fileCountText`, `coverageText`, `eligible`, `protectionReason`, `checkState`. Exact byte counts cross QML as strings.

- [ ] Write failing Qt tests for initial empty state, no automatic scan, rejected-start preservation, accepted-scan selection reset, global owner conflict, cancellation acknowledgement, suite persistence and large integer string preservation.
- [ ] Add generation/request-sequence tests that deliver an old directory/selection projection after a newer request and assert no rollback. Add the renamed/replaced-folder Open folder fixture: opener is never called for replacement.
- [ ] Run `python -m pytest tests/test_storage_bridge.py -q` and verify RED.
- [ ] Implement persistent bridge using shared FileScanCoordinator and `scan_storage`. Use one worker-owned StorageSelection and a bounded projection executor with at most one running and one latest pending request. Disable selection/review actions while their projection is pending; never drop an accepted selection mutation. Coalesce navigation only. Route immutable results by generation plus sequence. Replace visible list models on the Qt thread; avoid building per-row ancestor state there. Open folder performs background snapshot identity/protection validation before invoking the injected opener on the Qt thread.
- [ ] Use existing read-only task shutdown conventions; do not introduce mutation workers. Run the full Qt bridge tests, including repeated close/cancel without worker/QObject lifetime warnings.
- [ ] Commit/push `feat: connect storage tree and preview state to Qt`.

## Task 5: Storage Cleaner workspace and review screen

**Files:** Create `src/dekko_tools/ui/pages/StorageCleaner.qml`, `tests/test_storage_ui.py`. Modify `src/dekko_tools/ui/Main.qml` cleaner route; extend `tests/test_ui.py` navigation coverage.

**Consumes:** Task 4 bridge only. No filesystem calls from QML.

- [ ] Write failing UI tests for drive-selection controls, initial largest-first rows, double-click and Enter directory navigation, Space toggles, breadcrumbs/Back, mixed parent after child exclusion, protected disabled checkboxes, and exact review rows/counts. Assert no enabled Delete/Recycle action exists.
- [ ] Add narrow-window (680×360) scrolling/navigation tests and selection persistence across suites. Double-click must not toggle checkbox state. Use fixture snapshots with real backend selections rather than a separate UI-only selection implementation.
- [ ] Run `python -m pytest tests/test_storage_ui.py tests/test_ui.py -q` and verify RED.
- [ ] Implement scan toolbar, native folder picker, drive choices, active-scan banner, virtualized rows, full-path details and review pane. Display **Preview only — cleanup is not enabled yet**, **Logical size**, partial coverage and skip reasons. Use established components/colors and compact breakpoints. Disable conflicting controls during scan/projection while retaining cancel/navigation where valid. Point the existing `cleaner` navigation entry to this page.
- [ ] Run UI tests and inspect desktop/compact native renders: empty, scanning, nested selection, incomplete results and review. Run UI suite at `QT_SCALE_FACTOR=1.5` and `2`, with offscreen/software Qt backends.
- [ ] Commit/push `feat: add largest-first Storage Cleaner browsing and review`.

## Task 6: Scale, regression, Windows preview and handoff

**Files:** Extend `tests/test_storage_bridge.py` and `tests/test_storage_inventory.py`; update `README.md`, `docs/progress.md`, `docs/windows-validation.md`. Existing packaging workflow already collects QML pages and triggers on source changes.

- [ ] Add a synthetic 100,000-node snapshot responsiveness test with a Qt heartbeat during parent selection/review. Assert heartbeat advances while projection runs, worker admission stays bounded, and final selected count/bytes match. Use generous CI timeout rather than claiming a hardware-independent latency SLA; report measured time and environment in docs.
- [ ] Add cancellation at the boundary and backpressure tests; assert terminal snapshot wins over queued progress and no stale result changes the visible tree. Keep all filesystem fixtures in temporary directories.
- [ ] Run `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software python -m pytest -q`, `ruff check .`, and `git diff --check`. Fix discovered failures at their source. Run all tests on Windows and Ubuntu CI and inspect actual job logs.
- [ ] Perform an independent whole-branch code review through the selected execution workflow; resolve safety/selection/lifetime findings with regressions. Review scope explicitly excludes enabling mutation in this milestone.
- [ ] Build the Windows preview, confirm packaged startup and QML/assets, then record verified commit/run/artifact identifiers. Document remaining real-machine checks without marking them complete.
- [ ] Publish meaningful commits and a draft PR based on `feature/window-polish`; main stays stable. README explains scope, partial scan limits, parent exclusions and disabled cleanup. No source or scan data is saved outside the canonical GitHub project.
- [ ] Commit/push `docs: record storage explorer verification and preview instructions`.

## Self-review and execution handoff

Spec coverage: discovery/broad metadata Task 1; tree/limits/coverage Task 2; selection/preservation Task 3; workers/state/error routing Task 4; user interaction Task 5; scale/packaging/review Task 6. Recoverable deletion remains a separately designed follow-on as the approved spec requires. All five Review Focus cases have tests in their owning tasks. Types, owner ID and signatures are shared consistently; no new dependency or Figma quota workaround is introduced.

Recommended execution: native implementation in this session, then one independent whole-branch review. The six tasks share snapshot and selection interfaces tightly; implementing them sequentially avoids handoff drift. User plan review and execution-method confirmation are required before implementation under the requested Superpowers workflow.
