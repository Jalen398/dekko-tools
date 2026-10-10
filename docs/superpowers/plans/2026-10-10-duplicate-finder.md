# Duplicate Finder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add cancellable, exact duplicate detection and grouped inspection to PC Tools without enabling removal.

**Architecture:** Existing metadata traversal supplies candidates to a pure duplicate service. A guarded Windows reader validates opened files before content reads. An application-owned coordinator admits one Large Files or Duplicate Finder scan while telemetry remains independent; persistent Qt bridges feed virtualized QML rows.

**Tech Stack:** Python 3.12+, PySide6/Qt Quick Basic, hashlib, ctypes/msvcrt on Windows, existing pytest/pytest-qt/Ruff tooling. No new runtime dependency.

**Spec:** `docs/superpowers/specs/2026-10-10-duplicate-finder-design.md`, approved 2026-10-10.

## Global Constraints

- Read-only: no deletion, automatic scans, file execution, archive extraction, elevation, security changes, or preferred-copy selection. Messenger Sender remains untouched.
- One explicit local folder. Minimum defaults to 1 MiB; maximum blank is unbounded; optional extensions and relative subfolder. Zero minimum permits empty files.
- Read budget: default 100 GiB, whole values 1–1,024 GiB inclusive. Count hashing and both sides of every comparison; no read after exhaustion.
- Maximum 100,000 eligible candidates, 1,000,000 inspected entries and 10,000 pending directories. Every limit has an explicit incomplete outcome.
- Content chunks at most 1 MiB; at most two content handles open. Identity-less files are skipped. Hard links count as one physical file.
- One admitted file scan globally, including cancellation acknowledgement; eight queued events and at most ten UI updates per second. Telemetry remains independent.
- Paths/digests/content/results stay in memory. Logs contain aggregate/classified data only. No scan data or credentials in GitHub.
- UI notice: `Preview only. File removal is not available in this build.` Exact integer bytes appear in selected-copy details.
- Branch `feature/duplicate-finder`, based on canonical `991d26a3c128722e1dfa2e167002ed13d1b61ebd`; leave main and earlier draft PRs unchanged.
- Complete and inspect the editable Figma screen before QML implementation. Quota currently blocks creation; Tasks 1–4 can proceed after plan approval, Task 5 cannot pass its design gate until access allows it.

## Review Focus

1. A protected folder reached through a drive alias or replaced ancestor must never receive a content read (Task 2).
2. Replacement, same-size edits or a disappearing representative between hashing and comparison must not create a verified group (Task 3).
3. Cancellation behind a full event queue or a blocked read must not admit another scan or stall telemetry (Task 4).
4. A group containing many hard links, empty files or forced hash collisions must have correct members and redundant-byte totals within the budget (Task 3).
5. Collapsing groups or switching suites during delivery must not redirect a selected-copy action to another row (Task 5).

## File map and test conventions

Create `services/duplicate_models.py`, `services/content_reader.py`, `safety/windows_reader.py`, `services/duplicates.py`, `core/file_scan_coordinator.py`, `bridge/file_actions.py`, `bridge/duplicates.py`, `bridge/duplicate_list.py`, and `ui/pages/Duplicates.qml` only in their owning tasks. Modify `core/scan_tasks.py`, `bridge/file_tools.py`, `app.py` and `ui/Main.qml` for composition/dispatch only. Existing package data already includes `ui/pages/*.qml`.

New tests: `test_duplicate_models.py`, `test_windows_reader.py`, `test_duplicates.py`, `test_file_scan_coordinator.py`, `test_duplicates_ui.py`. Keep existing tests green. All fixtures own their paths; injected readers are test-only and never a production fallback.

Use `python -m pytest <files> -q` and `ruff check .` within the configured development environment. Qt runs set `QT_QPA_PLATFORM=offscreen` and `QT_QUICK_BACKEND=software`. Observe a meaningful RED run before implementation, then GREEN before each milestone commit. Windows-only cases must say why they skip elsewhere.

## Task 1: Immutable contracts and budget accounting

**Files:** create `services/duplicate_models.py`, `services/content_reader.py`, `tests/test_duplicate_models.py`.

**Interfaces:**

- `DuplicateQuery(scan: ScanQuery, read_budget_bytes: int = 100 * 1024**3)` frozen; its default scan is constructed with minimum 1 MiB by the bridge. Validate a positive whole-GiB budget within 1–1,024 GiB and reject duplicate-query date filters (this page does not expose dates).
- `DuplicateGroup(group_id: str, members: tuple[FileEntry, ...], digest: str)` frozen. Require at least two distinct non-null physical identities with equal logical sizes. Properties `size_bytes`, `redundant_bytes` use integers. Digest remains internal/session-only.
- `DuplicateProgress(task_id, phase, inspected, candidates, hashed, bytes_read, groups, skipped, elapsed_seconds, skip_counts, limit_reason)` frozen; counts default zero, skip_counts is a tuple of `(reason, count)`, limit_reason defaults empty.
- `DuplicateEvent(task_id: str, kind: str, payload: DuplicateProgress | tuple[DuplicateGroup, ...])`; kinds `progress` and `groups`.
- `DuplicateResult(task_id, groups: tuple[DuplicateGroup,...], outcome, started_at, finished_at, progress)` frozen; aware timestamps; redundant total is computed from groups.
- `ReadRejected(reason: str)`, `ReadLimitReached`, `ReadCancelled` exceptions with path-free reasons.
- `ReadBudget(limit: int)` mutable/task-local: `used`, `remaining`, `read(stream: GuardedStream, amount: int, cancel: Event) -> bytes`. Check cancellation, require amount in 1..1 MiB, reduce to remaining budget, count returned bytes. At zero remaining raise before calling stream. Reject a stream returning more than requested.
- `GuardedStream` protocol: `read(amount: int) -> bytes`, `verify() -> None`; reader protocol `prepare(root: Path, root_identity: tuple[int, int]) -> None` before enumeration, then `open(entry: FileEntry, root: Path) -> ContextManager[GuardedStream]`. Preparation failure is a fatal `ReadProtectionUnavailable`, not a candidate skip (independent review correction). Context manager owns closure. `verify` checks unchanged metadata/location; failures raise `ReadRejected`.

- [x] Write `test_query_defaults_and_budget_bounds`, `test_group_distinct_identity_and_totals`, `test_records_are_frozen`, `test_budget_counts_actual_reads`, `test_budget_never_reads_after_limit`, `test_cancel_prevents_next_read`, `test_chunk_bound`. Representative assertions:

```python
assert DuplicateQuery(ScanQuery(root, minimum_bytes=1024**2)).read_budget_bytes == 100 * 1024**3
assert group_of_three_256_mib_copies.redundant_bytes == 512 * 1024**2
assert budget.used == len(data_returned)
assert counting_stream.max_request <= 1024**2
```

- [x] Run `python -m pytest tests/test_duplicate_models.py -q`. Expected: missing contracts fail before implementation.
- [x] Implement the interfaces above; accept an injected small `ReadBudget` in service tests independently of production query validation.
- [x] Run the targeted tests and Ruff. Expected: all pass, no findings.
- [x] Commit/push `feat: define duplicate scan contracts and bounded read accounting`.

## Task 2: Guarded Windows content reader

**Files:** create `safety/windows_reader.py`, `tests/test_windows_reader.py`; consume existing `safety/paths.py` and `services/filesystem.py` fingerprints.

**Interfaces:** `WindowsContentReader(policy: PathPolicy, *, api=None)` implements Task 1's reader protocol. `open(entry, root)` yields a guarded stream. `canonical_location(path: Path, *, allow_missing: bool = False) -> str` is an internal adapter operation returning a normalized volume-GUID path. `api=None` selects real Windows APIs; non-Windows production use raises capability-unavailable. The injected API seam supplies open/close, final-path, attributes/stat and read operations for deterministic tests.

- [x] Write tests proving `test_rejected_candidate_has_zero_content_reads`, `test_open_identity_matches_snapshot`, `test_final_path_must_stay_in_root`, `test_alias_cannot_enter_protected_root`, `test_replaced_ancestor_denied`, `test_cloud_or_reparse_handle_rejected`, `test_missing_required_canonical_root_fails_closed`, `test_missing_exclusion_uses_existing_ancestor`, `test_verify_detects_same_size_modification`, `test_handles_close_on_every_failure`.
- [x] Assert fake API content-read count is zero for all rejected candidates and live handles return to zero after each exit. Test unavailable canonicalization never falls back to lexical-only checks.
- [x] Run `python -m pytest tests/test_windows_reader.py -q`. Expected: missing-reader failures; native cases skip explicitly on non-Windows.
- [x] Implement `WindowsContentReader` using declared ctypes argument/return types. Open existing files with `GENERIC_READ`, `FILE_SHARE_READ`, `OPEN_EXISTING`, `FILE_FLAG_OPEN_REPARSE_POINT` and `FILE_FLAG_OPEN_NO_RECALL`; never add write/delete privileges or enable backup privileges. Reject unsafe handle attributes before data reads. Capture normal-user sharing failures as classified skips.
- [x] Derive normalized volume-GUID locations using `GetFinalPathNameByHandleW`; validate against canonical root/protection/exclusions and recheck ancestry. For non-existent configured protection/exclusion paths, canonicalize their nearest existing safe ancestor and append validated missing components; fail closed on inaccessible/ambiguous ancestry. Reject drive aliases that resolve into protected locations. Do not accept arbitrary user device-namespace input.
- [x] Compare snapshot identity/size/mtime with `os.fstat` on a descriptor created from the handle via `msvcrt.open_osfhandle`; use one ownership transfer and one close. Do not compare incompatible Python/native identity formats. Recheck handle metadata and final location in `verify`. Failed conversion must still close the original handle. Directory metadata handles use the directory flag, no privilege changes, and close promptly.
- [x] Add real Windows fixtures: `test_native_read_and_identity`, `test_native_writer_conflict`, `test_native_junction_rejected`, `test_native_subst_protection`, `test_native_reader_closes_handles`. Create SUBST only on a verified unused test drive letter, map a temporary fixture directory, and always remove that mapping in `finally`; skip with an explicit reason if no unused letter or permission exists. No personal drives/files are touched.
- [x] Run targeted tests and Ruff locally, then Windows CI on the pushed milestone (open the stacked draft PR now if needed to inspect native test runs). Expected: portable tests green; native cases run on Windows or report specific fixture skips. Provider-backed hydration is still an interactive gate.
- [x] Commit/push `feat: guard duplicate content reads with Windows handle validation`.

## Task 3: Size, SHA-256 and byte-verified grouping

**Files:** create `services/duplicates.py`, `tests/test_duplicates.py`.

**Interfaces:** `scan_duplicates(task_id: str, query: DuplicateQuery, policy: PathPolicy, cancel: Event, emit: Callable[[DuplicateEvent], bool], *, reader=None, budget=None, hash_factory=hashlib.sha256, max_candidates=100_000, max_pending=10_000, max_inspected=1_000_000) -> DuplicateResult`. The service captures the validated root identity and prepares canonical protection before enumeration; preparation failure propagates to the coordinator error signal. A null reader creates `WindowsContentReader(policy)`; null budget creates `ReadBudget(query.read_budget_bytes)`. Test injection never changes production defaults.

- [x] Write `test_identical_bytes_different_names_group`, `test_same_name_or_size_is_not_equality`, `test_forced_hash_collision_byte_partitions`, `test_hardlinks_count_once`, `test_empty_files_zero_redundancy`, `test_unknown_identity_skipped`, `test_unique_sizes_never_opened`, `test_filters_apply_before_hashing`, `test_groups_sort_by_numeric_redundancy`.
- [x] Add `test_changed_or_missing_representative_discards_pending_group`, `test_same_size_edit_between_hash_and_compare`, `test_short_read_and_growth_skip_candidate`, `test_permission_failure_preserves_other_groups`, and `test_group_members_revalidated_before_publish`.
- [x] Add `test_cancel_during_each_phase`, `test_budget_counts_both_comparison_sides`, `test_limit_never_accepts_partial_digest`, `test_partial_enumeration_stays_incomplete`, `test_at_most_two_handles`, `test_result_paths_and_digests_not_logged`. Assertions include:

```python
assert all(len(g.members) >= 2 for g in result.groups)
assert result.progress.bytes_read == recording_reader.bytes_returned
assert recording_reader.max_open_handles <= 2
assert forced_collision_result.groups == expected_byte_equal_groups
assert incomplete_result.outcome in ('CANCELLED', 'RESULT LIMIT REACHED')
```

- [x] Run `python -m pytest tests/test_duplicates.py -q`. Expected: service missing/failing contracts.
- [x] Implement iterative candidate collection using `walk_files` and existing filter matching, deduplicating reliable identities before size bucketing. Stop at resource limits, recording the reason. Process size buckets in ascending size then stable path order; hash only buckets with at least two members. Close each hash stream before the next.
- [x] Hash and compare through `ReadBudget.read`, checking known-size EOF without accepting unexpected short/growing data. At most 1 MiB per buffer; cancellation between reads. Verify before/after each read operation's logical unit and before group publication. Hash buckets partition into byte-equal subgroups via representative comparisons; a representative failure invalidates its pending subgroup. Discard the current incomplete digest bucket on cancellation/limit; retain previously finalized digest buckets, including those of the same size.
- [x] Emit progress at most every 100 ms and batches of at most 50 finalized groups; a false emit return requests cancellation. Final results sort by `(-redundant_bytes, stable_member_path)` and use explicit outcome/limit/skip counts. Do not expose digest prefixes as identity guarantees in UI.
- [x] Run Task 1–3 tests and the existing suite, then Ruff. Expected: green. Commit/push `feat: detect exact duplicates with bounded hashing and byte verification`.

## Task 4: Shared file-scan admission and routing

**Files:** create `core/file_scan_coordinator.py`, `bridge/file_actions.py`, `tests/test_file_scan_coordinator.py`; modify `core/scan_tasks.py`, `bridge/file_tools.py`, `app.py`.

**Interfaces:** extend `ScanTaskManager.start(query, policy, *, operation=None) -> str`, preserving the constructor/default operation for existing callers. `FileScanCoordinator(QObject)` owns one manager and exposes `busy: bool`, `owner: str`, `changed`, `event(owner, task_id, object)`, `finished(owner, task_id, object)`, `failed(owner, task_id, reason)`. Methods `start(owner: str, operation: Callable, query: object, policy_factory: Callable) -> str`, `cancel(owner: str, task_id: str) -> bool`, `shutdown() -> None`.

Shared helpers in `bridge/file_actions.py`: `policy_factory(settings: Settings) -> Callable[[], PathPolicy]` captures exclusions and protected install/config/log paths; `validated_parent(entry: FileEntry, root: Path, policy: PathPolicy) -> Path` rechecks current identity/size/mtime/policy and returns only the containing folder. These preserve existing Large Files behavior, including frozen-install protection; they are not mutation authority.

- [x] Write `test_second_tool_scan_rejected_without_clearing_results`, `test_only_owner_can_cancel`, `test_blocked_cancel_keeps_owner_until_ack`, `test_full_queue_cancel_and_terminal_routing`, `test_stale_task_ignored_across_owners`, `test_telemetry_runs_during_duplicate_scan`, `test_close_during_blocked_duplicate_read`. Assert only one scan worker exists and subprocess exit remains within three seconds.
- [x] Run `python -m pytest tests/test_file_scan_coordinator.py tests/test_scan_tasks.py -q`. Expected: new coordinator/interface failures with existing tests still meaningful.
- [x] Implement operation dispatch without passing QObjects to workers. Owner is retained until terminal acknowledgement; rejected starts leave existing snapshots intact. Clear owner only on acknowledged finish/failure. Preserve queue size eight, 50 ms cancellation-aware puts and 100 ms UI drain.
- [x] Inject one coordinator from Controller into Large Files and later Duplicate Finder. Add `scanBlocked`/`activeScanOwner` properties to Large Files while retaining `busy` for its own scan state. Move only duplicated policy/open-parent logic into helpers. Rejected submissions report a path-free message and do not reset results.
- [x] Run coordinator tests plus `test_file_tools_ui.py`, `test_scan_tasks.py`, `test_tasks.py`, and full suite/Ruff. Expected: green and unchanged Large Files behavior. Commit/push `feat: coordinate file scans across PC tools`.

## Task 5: Editable Figma design and grouped Duplicate Finder UI

**Files:** create `bridge/duplicates.py`, `bridge/duplicate_list.py`, `ui/pages/Duplicates.qml`, `tests/test_duplicates_ui.py`; modify `app.py`, `ui/Main.qml`, `ui/pages/LargeFiles.qml`; update design reference in this plan after successful Figma work.

**Interfaces:** `DuplicateListModel.replace(groups)`, `append(groups)`, `toggle_group(group_id)`, `entry_for_key(key) -> FileEntry | None`; roles `rowKind`, `rowKey`, `groupId`, `expanded`, `copyCount`, `redundantBytes`, `path`, `relativePath`, `logicalBytes`, `modifiedText`, `extension`. Keys are generation-local stable IDs, never current row indices. Groups start collapsed and nothing is selected.

`DuplicatesBridge(QObject, coordinator, settings_provider, ...)` owns model/drafts/results outside QML lifetimes. Properties `model`, `state`, `progressText`, `querySummary`, `notice`, `selectedDetails`, `draft`, `displayRoot`, `busy`, `scanBlocked`, `activeScanOwner`; slots `updateDraft(key,value)`, `startScan()`, `cancelScan()`, `toggleGroup(group_id)`, `selectKey(row_key)`, `openSelectedFolder()`. Draft keys: root URL, minimum `1`, maximum empty, extensions empty, subfolder empty, readBudgetGiB `100`. Controller exposes constant `duplicateTools` and routes module ID `duplicates`.

- [ ] Before QML implementation, use Figma skills to create an editable Duplicate Finder frame in existing file `flOR3IUImnB9uQyMWTslIl`. Reuse observed suite/navigation/field/action/row components and token bindings; preserve Dashboard. Add collapsible group-header component plus empty/finding/hashing/verifying/cancelled/limited examples. Inspect semantic node counts, fonts and a composition screenshot. Record actual frame IDs and illustrative-data labels.
- [ ] If the same Starter quota remains, stop UI implementation and report the exact gate; do not invent a frame or bypass limits. Backend milestones may already be committed. The user may explicitly change the Figma requirement, but this plan does not assume that permission.
- [ ] Write `test_idle_has_no_fake_duplicates`, `test_query_validation_and_defaults`, `test_filter_draft_does_not_relabel_snapshot`, `test_group_expand_uses_stable_keys`, `test_collapse_selected_group_clears_selection`, `test_other_group_toggle_preserves_selected_entry`, `test_navigation_preserves_draft_results_and_selection`, `test_exact_bytes_in_details`, `test_shared_owner_banner_and_cancel_scope`, `test_open_revalidates_original_selected_copy`, `test_partial_states_do_not_claim_full_completion`, `test_no_remove_action`.
- [ ] Add QML integration tests with temporary real fixture results: engine warnings stay empty, grouped rows materialize on expansion, narrow view scrolls, keyboard selection resolves the same stable key after another group expands. Run `python -m pytest tests/test_duplicates_ui.py -q`. Expected: missing model/bridge/page failures before implementation.
- [ ] Implement model and bridge. Preserve selection by stable key across navigation and unrelated row shifts; collapsing its own group clears it. Invalid drafts/rejected admission do not erase old results. Filter summary freezes per task; show exact bytes as a decimal string to avoid QML floating-point precision loss. Raw numeric roles remain for sorting/accounting in Python.
- [ ] Implement Figma-aligned QML with Basic controls, native folder picker, phase counters, Cancel, virtualized group/member delegates, full-path details and Open folder. Show the active owning tool and a navigation action on both file pages when another scan blocks starting. Existing reduced-motion preference disables decorative animation. Never imply the selected row is selected for deletion.
- [ ] Render populated/empty/partial states at 1400×940 and 680×360; inspect clipping, focus, scrolling and disclosure. Run UI tests, full suite and Ruff. Expected: green. Commit/push `feat: add grouped Duplicate Finder preview workspace`.

## Task 6: Cross-platform validation, review and handoff

**Files:** `README.md`, `docs/progress.md`, `docs/windows-validation.md`, this plan; CI workflow only if an actual compatibility failure requires a change.

- [ ] Run full tests, Ruff and `git diff --check`; inspect tracked changes for accidental scan paths/content/digests/secrets. Expected: no failures, only explicitly classified platform skips, clean repository data boundaries.
- [ ] Push verified milestones and open or update the draft PR against `feature/file-scanning`. Inspect Windows and Ubuntu CI at the actual code head; fix failures with regressions. Verify native handle/alias fixtures and disclose any permission-dependent skips. Do not confuse API simulations with provider-backed Windows validation.
- [ ] Request one independent whole-branch review with this plan/spec and the five Review Focus items. Fix important findings through RED→GREEN regressions and rerun the suite; record deferred minor findings. Preserve the existing native execution method unless the user changes it.
- [ ] Document working controls/defaults, budgets, exact-match semantics, skip reasons and explicit no-removal scope. Record Figma links and verified CI commit/run IDs. Keep provider hydration, interactive Explorer/high-DPI and clean-machine packaging labeled pending unless actually tested.
- [ ] Update verified checkboxes and commit/push `docs: record Duplicate Finder verification and remaining Windows gates`. Leave main unchanged and the feature branch available for review.

## Self-review and execution handoff

Coverage: Task 1 pins immutable contracts/budget; Task 2 gates content access and aliases; Task 3 owns equality/accounting/partial outcomes; Task 4 owns global admission/telemetry independence; Task 5 owns persistent grouped UI and Figma; Task 6 owns CI/review/privacy evidence. Each Review Focus item has an explicit regression in its owning task. The plan separates content handles from directory metadata handles and inspection selection from removal selection.

Recommended/preserved method: native execution in this session, followed by one independent whole-branch review. The six tasks share reader, event and admission interfaces; a single implementer can keep them consistent while the final review checks the safety boundary. The user approved execution on 2026-10-10. Tasks 1–4 are implemented; Task 5 is blocked by the Figma Starter MCP call limit, reconfirmed on 2026-10-10. No grouped QML page has been implemented. Backend checkpoint review and CI evidence are recorded in docs/progress.md; the full UI milestone remains incomplete.
