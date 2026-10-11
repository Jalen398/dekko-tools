# Storage Cleaner: drive-wide storage explorer

Status: approved by the user October 11, 2026; implementation plan pending review. Supersedes the October 10 category-only proposal. No new runtime feature or deletion is claimed by this document.

## User goal and agreed direction

Scan broadly across accessible local drives, see the largest folders and files first, select folders for cleanup, and double-click into a selected folder to exclude particular files or subfolders. Preserve the approved compact JARVIS shell, PC Tools sidebar, suite tabs, background responsiveness and repository-first workflow. Never remove user data without a final explicit confirmation.

The October 11 continuation approves this direction. This written design makes the selection and safety behavior concrete before implementation planning.

## Approach and trade-offs

Use a metadata-only folder tree, backed by a bounded background scan and a separate selection model. This directly supports navigation and folder totals. Reusing the existing flat Large Files model would make folder completeness and exclusions ambiguous; maintaining a persistent disk index would add privacy, staleness and database work that this stage does not need. Results stay in memory for the session.

## Drive discovery and scan scope

Discover ready local fixed drives through Windows APIs. The initial target is all ready fixed drives; list the actual targets before the user presses Scan. Users may choose fewer drives or one folder. Removable drives are opt-in. Network drives, UNC paths and device namespaces are unsupported in this stage. Coalesce overlapping targets and duplicate volume aliases before scanning.

“Everywhere” means reachable metadata under those targets with ordinary user permissions. Do not elevate privileges, take ownership, unlock files or disable protection. Do not follow junctions, symbolic links, mount-point reparses or offline/cloud placeholders. Report excluded, inaccessible, changed and unsupported locations explicitly; do not label partial coverage as a full disk scan. Avoid opening file contents and do not claim universal cloud-provider hydration prevention without native validation.

Introduce separate read-only inventory and mutation policies. The inventory may list metadata inside ordinary readable system/application locations, but those rows must be visibly protected and unselectable for cleanup. Existing Large Files and Duplicate Finder policies remain unchanged. Protected roots include Windows, Program Files, ProgramData, Local/Roaming AppData, recovery/system-volume locations, Recycle Bin internals, and Dekko's own program/config/log locations. Failed protected-root discovery disables cleanup eligibility; never infer safety from a folder name alone.

## Folder tree and totals

Each snapshot has a generation ID. Each node has a stable ID, parent ID, path, type, observed identity, size, modified timestamp, protection reason and coverage state. Store directories explicitly, including empty ones. Aggregate sizes bottom-up from observed regular-file logical sizes. Sort children by descending size, then normalized name and stable ID for deterministic ties. Sorting and aggregation run off the UI thread.

Totals represent logical bytes, not physical reclaimable space. Count directory-entry logical sizes consistently, including hard-link entries, and explain that multiple links/compression/sparse files can overstate physical savings. Deduplicate overlapping scan roots, not unrelated directory entries. Skipped descendants or cancellation propagate an incomplete flag to their ancestors. Show partial totals as “at least” values. Unknown sizes are displayed as unavailable, not zero.

Use iterative traversal with global bounds across all targets: 100,000 retained nodes including directories, one million inspected entries, and 10,000 pending directories. These bounds prevent an unbounded scan from exhausting memory. Reaching a bound retains the partial tree and tells the user to narrow the scan; it must not silently claim every file was scanned. File paths are not written to app logs or persisted with preferences.

## Navigation and selection

The first screen displays drives/folders with size, file count, coverage and selection controls, largest first. Double-click or Enter opens a directory; breadcrumbs and Back return to its parent. Each directory view lists both subfolders and files by descending size. Clicking a checkbox changes selection; double-clicking the row only navigates. Keyboard Space toggles selection. A selected row shows its full path and details.

All cleanup selections start unchecked. Selecting an eligible folder includes its currently observed eligible descendants. Mixed selections show an indeterminate parent checkbox. Opening that folder lets the user uncheck any descendant; exclusions remain when navigating back or switching suites. Explicitly checking a parent again means “select all eligible scanned descendants” and clears that subtree's previous exclusions. Unchecking a parent clears that subtree. Protected rows and drive/profile roots cannot be selected as wholesale deletion targets.

Selections refer to snapshot node IDs, never visual row indices. A new scan creates a new generation and clears selection after successful admission; a rejected start preserves the existing tree and selections. Sorting, navigation and filtering do not change which nodes are selected. Selection remains disabled while the scan is running; partial terminal results can be inspected, but cleanup review is limited to eligible files actually present in that snapshot.

## Review and preservation contract

Review expands selection into a deduplicated exact file list from the frozen snapshot. Display each selected file, excluded count, protection/skip count, total logical bytes and snapshot time. No recursive directory deletion is permitted. Selecting a parent is a selection shortcut, not permission to delete the directory wholesale. Excluded descendants, unobserved contents, empty directories and files created after scanning are retained. Any containing folders remain on disk, even if selected files are later removed.

The first implementation milestone delivers scanning, browsing, selection and review with a clear “Preview only — cleanup is not enabled yet” status. It must not display a working Delete button before the mutation service has passed its own safety validation. This is a staged delivery of the requested cleanup workflow, not a claim that preview fulfills deletion.

## Recoverable cleanup follow-on

The intended cleanup action is “Move reviewed files to Recycle Bin”, never silent permanent deletion. It requires a frozen review and an explicit in-app confirmation per operation. Unsupported recycling, insufficient permissions, changed files and uncertain identities are skipped with a reason. Do not silently fall back to permanent deletion. Cancellation stops new work and reports files already processed.

Before implementing this follow-on, specify and validate Windows canonical protection, ancestor/root replacement handling, file identity/metadata revalidation, actual Recycle Bin behavior, per-item shell outcomes and the race between path validation and shell mutation. The existing metadata walker is explicitly not mutation authorization. If a safe identity-to-operation contract cannot be established, keep deletion unavailable rather than claim that a path check makes it safe. Review approval does not authorize the assistant or tests to delete real user files.

## Modules and worker integration

- `services/storage_models.py`: immutable query, node, progress and snapshot records.
- `services/storage_inventory.py`: bounded metadata traversal, coverage propagation and size aggregation.
- `safety/storage_policy.py`: read-only traversal boundaries and separate cleanup eligibility, using Windows-discovered protected locations.
- `services/windows_drives.py`: ready local-drive discovery and alias/overlap handling.
- `core/storage_selection.py`: snapshot-bound selection, exclusions and exact review projection.
- `bridge/storage.py`: Qt list model, current directory, breadcrumbs, details, selection and review state.
- `ui/pages/StorageCleaner.qml`: responsive scan, browse and review views in the current shell.

Reuse FileScanCoordinator owner `cleaner` for one application-wide scan, preserving cancellation acknowledgement and existing Large Files/Duplicate Finder ownership. Keep telemetry independent. Reuse the bounded worker event queue; throttle progress and deliver immutable snapshots on the Qt thread. Folder totals and large selection/review calculations must not block the GUI. Use a dedicated bounded worker for expensive projections, with generation tokens to discard stale results. Navigation and selections survive suite switching. No browser or Messenger data is imported.

## Errors, cancellation and close

Unavailable individual drives/folders produce explicit per-target partial results; failure to initialize the scanner produces an error and preserves the previous snapshot. Cancellation retains observed metadata with partial coverage. Drive disconnection becomes a partial result, not a crash. Closing a read-only scan requests cancellation using the existing worker shutdown contract. The later mutation worker needs a separate shutdown contract and must never be treated as a disposable daemon task.

## Acceptance tests

Use temporary fixtures only. Cover nested size aggregation, largest-first ordering and ties, empty directories, hard links, overlapping roots, volume aliases, junctions, unavailable metadata, disappearing or replaced roots, unreadable folders, global bounds, cancellation and partial propagation. Windows-specific tests cover drive discovery and protected-known-folder classification without scanning the user's real drives.

Selection tests must prove parent selection with child exclusion, nested exclusions, reselect-parent semantics, mixed checkbox state, protected rows, no duplicated review entries, generation resets, rejected-start preservation, new-file exclusion and absence of recursive deletion. UI tests cover double-click/Enter browsing, Space selection, breadcrumbs, retained selection after sorting/navigation, suite switching, shared scan ownership, review totals, compact layout and 150%/200% DPI scenarios.

Before declaring the preview stage complete: run the full Windows/Linux suite and Ruff, inspect native QML renders, verify bounded behavior with a synthetic large tree, build and smoke-test the Windows executable, and publish code and evidence to GitHub. Actual machine scans, provider behavior, high-DPI interaction and any later recycle operation remain explicitly identified acceptance gates until exercised. Figma synchronization remains deferred because the user cannot purchase additional access; follow the existing approved visual direction.
