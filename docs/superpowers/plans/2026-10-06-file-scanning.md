# Shared File Scanning and Large Files Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Deliver safe, cancellable local-file enumeration and a working Large Files preview inside PC Tools.

**Architecture:** Pure path policy and filesystem services produce immutable records. A dedicated scan worker streams bounded batches to a Qt bridge and virtualized list model, independently of telemetry. QML page destruction does not own the worker or scan state.

**Tech Stack:** Python 3.12+, PySide6/Qt Quick Basic controls, standard-library filesystem/concurrency utilities, pytest, pytest-qt, Ruff. No new runtime dependency in this slice.

**Spec:** `docs/superpowers/specs/2026-10-06-file-scanning-design.md`, approved by the user on 2026-10-06.

## Global Constraints

- Read-only slice: no deletion, no automatic scans, no elevation or security changes.
- Default minimum size 100 MiB; local folders only; one active scan; 100,000 matching-entry limit; session-only results.
- Preserve suite navigation and dashboard. Do not rebuild Messenger Sender.
- Exact paths appear only in local UI. Logs contain aggregate counts/classified errors, never filenames, paths or file contents.
- Skip protected/excluded locations, all reparse points, symlinks, offline/cloud placeholders and non-regular files.
- GitHub branch `feature/file-scanning`, stacked on `feature/core-dashboard`; main unchanged.
- Figma screen must be editable and inspected before UI implementation. Sample results are illustrative only.

## Review Focus

- Windows alternate path spelling: case, separators, dot segments and namespace forms must not bypass protected roots (Task 1).
- Renames or link replacement during traversal must become skips rather than trusted results (Task 2).
- A stalled scan must not stop telemetry or allow unbounded replacement workers (Task 3).
- A deep/wide folder tree must not exhaust recursion, descriptors or memory (Tasks 2–3).
- Filters edited while results are visible must not relabel old results as a new complete scan (Task 4).

## File map

Create `safety/paths.py`, `safety/windows_paths.py`, `services/file_models.py`, `services/filesystem.py`, `services/large_files.py`, `core/scan_tasks.py`, `bridge/file_tools.py`, `bridge/file_list.py`, and `ui/pages/LargeFiles.qml`. Add package initializers where required. Modify `app.py` only for composition/lifecycle, `ui/Main.qml` only for page routing, and package-data configuration to include `ui/pages/*.qml`.

Tests: `tests/test_paths.py`, `tests/test_filesystem.py`, `tests/test_large_files.py`, `tests/test_scan_tasks.py`, `tests/test_file_tools_ui.py`, and `tests/test_windows_paths.py`. Existing tests must continue passing.

## Task 1: Path policy and query records

**Produces:** frozen `ScanQuery`, `FileEntry`, `ScanProgress`, `ScanResult` records in `services/file_models.py`; `PathPolicy.check(path: Path, root: Path) -> str | None` and `validate_root(root: Path) -> Path` in `safety/paths.py`; `windows_policy(exclusions: tuple[Path, ...], app_paths: tuple[Path, ...]) -> PathPolicy` in `safety/windows_paths.py`. `None` means permitted; strings are stable classified skip reasons. Query validation raises `ValueError` with UI-safe messages.

`ScanQuery` follows the approved spec fields, with byte counts as integers, optional aware datetime bounds, tuple extensions/exclusions and optional subfolder. `FileEntry.identity` is `tuple[int, int] | None`; all records are frozen. `ScanResult` includes `entries: tuple[FileEntry, ...]`, `logical_bytes: int`, `skip_counts: dict[str, int]`, explicit outcome and aware start/end timestamps.

- [x] Write failing tests: `test_containment_is_component_aware` rejects `C:/Windows.old` only if separately excluded, while protecting `c:/WINDOWS/System32`; `test_namespace_and_unc_rejected`; `test_protected_root_and_descendant`; `test_link_in_root_ancestry`; `test_exclusion_cannot_be_overridden`; `test_invalid_query_bounds` rejects negative sizes, max below min, naive/inverted date bounds and escaped subfolder.
- [x] Run `python -m pytest tests/test_paths.py tests/test_windows_paths.py -q`; verify expected missing-interface failures.
- [x] Implement component-aware policy using the correct platform path flavour. Discover Windows known folders through supported Windows APIs; required discovery failure blocks scanning. Reject namespaces before normalization. Classify link/reparse/offline attributes without resolving through the link. Production non-Windows scanning stays unavailable; pure traversal tests use injected policies.
- [x] Run the targeted tests and `ruff check .`; verify success. Mark real Windows-only tests separately from attribute simulations.
- [x] Commit and push `feat: define validated scan records and protected path policy`.

## Task 2: Enumeration, filtering and result accounting

**Consumes:** Task 1 records/policy.

**Produces:** `walk_files(task_id: str, query: ScanQuery, policy: PathPolicy, cancel: Event, report: Callable[[ScanProgress], None]) -> Iterator[FileEntry]` in `services/filesystem.py`; `scan_large_files(task_id: str, query: ScanQuery, policy: PathPolicy, cancel: Event, emit: Callable[[ScanEvent], bool]) -> ScanResult` in `services/large_files.py`. Define `ScanEvent` in `file_models.py` as a frozen record with task ID, kind (`progress` or `batch`), progress or tuple-entry payload. `emit` returns false when cancelled/closed.

The scanner sets scan outcome, totals, skip counts and timestamps. Emit accepted batches of at most 200 entries; final entries sort by `(-logical_bytes, normalized_path)`. Scan events carry a task ID before crossing the worker boundary. Progress counts every inspected entry, matches and classified skips. The iterator receives a task-local progress accumulator; no global state.

- [x] Write failing temporary-directory tests: `test_numeric_order_and_filters` creates 2-, 20-, 200-byte files and checks descending order and inclusive size bounds; `test_extensionless_and_casefolded_filters`; `test_date_boundaries`; `test_hardlinks_count_once`; `test_missing_identity_is_explicit`; `test_changed_file_skipped`; `test_permission_failure_preserves_other_results`; `test_link_not_followed`; `test_cancel_preserves_partial_results`; `test_limit_is_explicit` uses an injected test limit of three; `test_deep_tree_is_iterative`.
- [x] Run `python -m pytest tests/test_filesystem.py tests/test_large_files.py -q`; confirm meaningful failures before implementation.
- [x] Implement iterative traversal with `os.scandir` context managers, no recursion and a bounded in-memory pending-directory queue (10,000 entries). Recheck policy and metadata before accepting entries. Skip changed identities/size/mtime, closed paths and excluded children. Use a task-local set of reliable identities for accounting, bounded by the entry/work limits; enforce a separate traversal-work limit of 1,000,000 inspected entries with explicit incomplete outcome to bound bookkeeping.
- [x] Implement query filtering and progress reporting with monotonic elapsed time. A cancelled or limited result is always partial. Zero matches is valid completion. Logical sizes never claim reclaimable space.
- [x] Run targeted tests plus existing suite; commit and push `feat: scan and filter local files with explicit partial outcomes`.

**Resource refinement for review:** stop with an explicit incomplete outcome at 1,000,000 inspected entries or 10,000 pending directories. These additional limits bound traversal bookkeeping while preserving session-only, in-memory paths. No spill files or silent truncation.

## Task 3: Independent scan worker and result model

**Consumes:** `scan_large_files` and `ScanEvent`.

**Produces:** `ScanTaskManager.start(query: ScanQuery, policy: PathPolicy) -> str`, `.cancel() -> None`, `.shutdown() -> None`; signals `event(str, object)`, `finished(str, object)`, `failed(str, str)`; `busy` property. `FileListModel.replace(entries: tuple[FileEntry, ...]) -> None`, `.append(entries) -> None`, `.entry_at(index: int) -> FileEntry | None`. Roles: path, relativePath, logicalBytes, modifiedText, extension.

- [x] Write failing Qt tests: `test_blocked_scan_does_not_block_telemetry`; `test_one_scan_admitted`; `test_cancel_waits_for_acknowledgement`; `test_stale_event_ignored`; `test_full_queue_cancellation_exits`; `test_close_during_blocked_read` (subprocess exits within three seconds); `test_model_roles_and_numeric_bytes`.
- [x] Run `python -m pytest tests/test_scan_tasks.py -q`; verify red.
- [x] Implement one dedicated daemon read worker with `Queue(maxsize=8)`, cancellation-aware put timeouts of 50 ms, and a Qt timer draining at 100 ms. Terminal results use a separate Future so cancellation cannot lose the completion event behind a full queue. Admit no replacement until acknowledgement; UI reports CANCELLING meanwhile. Closed managers drop late events. Preserve the telemetry manager unchanged.
- [x] Implement the list model with correct begin/end insert/reset calls only on the Qt thread. Final replacement uses the sorted snapshot; progressive rows are labelled unsorted while scanning.
- [x] Run tests and Ruff; commit and push `feat: isolate file scan lifecycle from live telemetry`.

## Figma design reference

Main frame: https://www.figma.com/design/flOR3IUImnB9uQyMWTslIl?node-id=9-23

State examples: https://www.figma.com/design/flOR3IUImnB9uQyMWTslIl?node-id=11-144

The main frame contains editable controls, file-row instances and Roboto text bound to the existing Dekko foundations. It has 34 frames, 69 text nodes and 15 instances, with no image-filled UI nodes. The original dashboard is preserved. Main-screen render inspected on 2026-10-06.

Figma Starter MCP quota blocked the final polish call. Pending: give the state-example board a dark background for heading contrast; add the Choose folder / Cancel scan / Scan again action examples. The active Large Files sidebar label also needs the cyan/bright text treatment. These are design follow-ups, not implemented app behavior. Do not describe the state board as fully validated.

## Task 4: Figma-aligned Large Files page and bridge

**Consumes:** Tasks 1–3; existing `Controller`, `Navigation` and Settings exclusions.

**Produces:** `FileToolsBridge` owned by the application, exposing `model`, `state`, `progressText`, `querySummary`, `notice`, `selectedDetails`, `busy`; slots `startScan(root_url: QUrl, minimum_mib: str, maximum_mib: str, extensions: str, subfolder: str, modified_after: str, modified_before: str)`, `cancelScan()`, `selectRow(index: int)`, `openSelectedFolder()`. Reject non-file URLs and unsafe roots. QML controls keep draft fields separate from the immutable active query summary.

- [x] Read and inspect the editable main Figma Large Files frame before QML. State-board polish remains quota-blocked, as recorded above; specified states are implemented in the app.
- [x] Write failing UI tests: `test_idle_has_no_fake_results`; `test_invalid_input_prevents_scan`; `test_navigation_preserves_scan`; `test_filter_draft_does_not_relabel_results`; `test_completed_cancelled_and_limit_copy`; `test_selection_shows_full_path`; `test_open_folder_revalidates_and_uses_structured_arguments`; `test_no_delete_action`; `test_narrow_layout_scrolls`.
- [x] Run `python -m pytest tests/test_file_tools_ui.py -q`; confirm expected failures.
- [x] Implement the bridge, using the native folder picker and Windows shell directory opening through a structured API (no shell string). Revalidate selected parent immediately before opening; do not execute the file. Handle missing/changed/protected locations with UI-safe errors.
- [x] Implement `LargeFiles.qml`: root/filter controls, explicit state/progress, Cancel, virtualized `ListView`, selected-file details and Open folder. Size defaults use MiB; blank max/date fields are unbounded. Dates use documented YYYY-MM-DD format converted once from local boundaries to aware timestamps. Keep filtering drafts when navigating away. Read-only notice: `Preview only. File removal is not available in this build.`
- [x] Wire composition and lifecycle in `app.py`; route `large_files` in Main.qml; include pages in package data. Keep new logic out of the existing dashboard controller.
- [x] Run UI and full test suite; inspect 1400×940 and 680×360 renders for clipping/focus/scroll issues. Commit and push `feat: add Large Files scan and preview workspace`.

## Task 5: Windows validation and review

**Files:** `README.md`, `docs/progress.md`, `docs/windows-validation.md`, current CI workflow only if required by actual test failures.

- [x] Run `python -m pytest -q`, `ruff check .`, `git diff --check`. Verify every failure is resolved; inspect tracked files for accidental scan data/secrets.
- [x] Push the current tested milestone and open a draft PR against `feature/core-dashboard`. Verify Windows and Ubuntu CI at the exact head SHA; inspect and fix failures rather than treating local green as sufficient.
- [x] Request one independent branch review with the spec and this plan; fix important findings and add regression coverage for the failure modes found.
- [x] Record actual Windows CI evidence separately from interactive desktop checks. Verify junction tests on Windows when privileges permit; disclose skipped platform cases. No claim of clean-PC executable validation without that test.
- [x] Document working controls, resource limits and intentionally unavailable removal. Update plan checkboxes only for verified steps. Keep main stable and preserve the work branch for review.

## Review and execution handoff

Recommended method: native execution in the current session, followed by one independent whole-branch review. The five tasks share a small set of records and worker interfaces; one implementer can keep them consistent with less repeated context. Subagent-driven execution is the alternative if the user prefers per-task independent review.

Tasks 1–5 implemented and verified. User approved native execution on 2026-10-06. Independent review corrections have regression coverage. Windows and Ubuntu CI passed at commit 2157f491f7d0a48a88786d48408bbe763a115a0f, run 37944896574. Interactive Windows and the documented Figma polish remain follow-ups; no executable release is claimed.
