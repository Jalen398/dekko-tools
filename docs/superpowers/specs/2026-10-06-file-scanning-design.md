# Shared file scanning and Large Files

Status: approved by the user on 2026-10-06. Implementation plan prepared for review. No scanner or deletion implementation is claimed by this document.

## Purpose and scope

Continue Dekko Tools with a reusable, responsive file-scanning foundation for PC Tools. Preserve the approved dashboard and the PC Tools / Messenger Sender / Minecraft Tools suite navigation. GitHub remains canonical. Messenger Sender remains untouched.

The first slice delivers a working Large Files scan and preview. Duplicate hashing and cleaner rules build on the same records and safety policy in later slices. File mutation is a separate milestone after scan safety is verified. The Large Files preview will state clearly that removal is not yet available.

User requirements carried forward: explicitly chosen roots, exact paths and sizes, useful filters, cancellation, protected locations, no automatic deletion, no security weakening, and a UI that stays responsive. Defaults proposed here: minimum size 100 MiB, local folders only, one active file scan, a 100,000-entry snapshot limit, and session-only results.

## Approach decision

Recommended: one shared enumeration service, one Windows path-policy adapter, and separate tool services. This gives the three tools consistent exclusions and one place to test links and protected paths.

Alternative: build each tool's scanner independently. It is simpler initially but duplicates safety logic and makes fixes inconsistent.

Alternative: build an indexed search database first. It helps repeated searches but introduces stale records, persistence and background indexing before scan correctness is established. Defer it.

## First user flow

1. Open PC Tools > Large Files. Show an empty state with Choose folder and scan controls, not fake results.
2. Choose a local folder with the native folder picker. Display the full selected root. Choosing a drive root is allowed, with protected descendants excluded.
3. Set minimum/maximum logical size, extension filter, optional contained subfolder, and modified-age range. Invalid ranges block starting and explain the error.
4. Start scan. Show SCANNING, files inspected, matching files, skipped count, and elapsed time. Use an indeterminate indicator because total work is unknown.
5. Cancel remains available. Navigation and telemetry continue; switching suites preserves the scan and filters.
6. Show results in numeric descending size order, with path, size, modified time, and file type. Equal-size entries use a stable path ordering.
7. Select a row for its full details and Open folder. Do not open the file itself. No delete button is enabled in this slice.
8. Distinguish SCAN COMPLETE, COMPLETED WITH SKIPS, CANCELLED, RESULT LIMIT REACHED, and ERROR. Partial results are always labelled; cancellation is never described as completion.

Changing filters after scanning starts a new query/scan on explicit user action, rather than implying the existing filtered snapshot contains every file. Starting again replaces the previous snapshot only after the user intentionally starts the new scan. Completed results stay in memory until replacement or app exit.

## Components and interfaces

- `safety/paths.py`: pure root-membership and exclusion decisions, with an injected platform policy. Return structured skip reasons, not Boolean-only decisions.
- `safety/windows_paths.py`: discover protected known folders, classify reparse/offline attributes and reject unsupported path types. Missing required protection data prevents scanning rather than silently weakening checks.
- `services/filesystem.py`: cancellable iterative traversal using a directory queue. Does not follow links or read file contents. Emits immutable entries and aggregate progress.
- `services/large_files.py`: validated query, filtering, stable numeric ordering and result limits. Depends on enumeration, not Qt.
- `core/scan_tasks.py`: dedicated read-only scan worker, independent of the existing telemetry worker. One admitted scan at a time; cooperative cancellation; bounded event queue.
- `bridge/file_tools.py`: QObject properties/slots and a QAbstractListModel. Applies queued batches on the Qt thread; retains scan state outside QML page lifetimes.
- `ui/pages/LargeFiles.qml`: root picker, filters, progress, virtualized results and details pane. Uses the existing shell and reusable buttons/panels.

Core records:

- `ScanQuery(root, minimum_bytes, maximum_bytes, extensions, subfolder, modified_after, modified_before, exclusions)`; frozen at task start.
- `FileEntry(path, relative_path, logical_bytes, modified_ns, identity, attributes)`; identity includes device/volume and file ID when reliably available.
- `ScanProgress(task_id, inspected, matched, skipped, elapsed_seconds)`.
- `ScanResult(task_id, entries, totals, skip_counts, outcome, started_at, finished_at)`.

All timestamps used for filtering are timezone-aware; convert displayed local date choices once at scan start. Modified-age means last modification, not creation time. Extension matching is case-insensitive. An empty extension filter means all types, including extensionless files. Subfolder selection must remain within the selected root.

## Safety boundaries

Reject device/extended namespace input, UNC/network paths, and roots that are themselves links/reparse points or protected locations. The first slice supports local filesystems only; unsupported roots receive an explanation.

Protection includes Windows, Program Files, Program Files (x86), ProgramData, recovery/system-volume locations, the application's installation/configuration/log folders, and user exclusions. Discover actual Windows locations rather than assuming they all live on C:. A drive root may be scanned, but protected descendants are pruned before enumeration.

Check root ancestry for symlinks/junctions/reparse points as well as each candidate. Use case-insensitive, component-aware comparisons on Windows; string prefixes are insufficient. The root itself is not exempt from exclusions. Do not cross a reparse point even if its target appears safe.

Skip symlinks, junctions, all other reparse entries, offline/cloud placeholders, non-regular files, inaccessible entries and metadata that changes during inspection. Never force cloud hydration and never request administrator privileges. Permission errors affect the entry/subtree and appear in skip totals; they do not erase valid results.

Do not treat hard links as independent reclaimable copies. Track reliable physical identities; count each physical file once in aggregate scan totals. Report logical file sizes as such: they are not guaranteed recoverable disk space, particularly for sparse, compressed or linked files. Unknown identity must be represented explicitly and cannot later qualify a file for duplicate removal.

Enumeration is an observation, not deletion authorization. Revalidation and a Windows-supported recycle backend are required before any later mutation; a scan-time check cannot eliminate filesystem races. No permanent-deletion fallback will be added.

## Responsiveness, limits and lifecycle

Keep telemetry on its existing worker. A long scan must not queue ahead of CPU/network sampling. The scan worker only reads; do not reuse it for file mutation.

Batch progress/results at no more than ten UI updates per second. The event queue is bounded; producers check cancellation while waiting for capacity. The QML list is virtualized. Store at most 100,000 matching entries per snapshot; when reached, stop and label the result incomplete, asking the user to narrow the root or filters. No silent truncation.

Use a fresh task ID for each scan. Ignore late events from cancelled/replaced tasks. Do not admit another scan until the current worker acknowledges cancellation; a blocked OS call is reported as still cancelling. No unbounded retries or additional abandoned workers.

Closing the app requests cancellation and permits exit without waiting indefinitely for a read-only OS call. No worker may mutate Qt objects. Startup does not automatically scan default folders.

## Errors and privacy

The UI may display exact paths because preview requires them. Do not send paths, filenames, contents or scan snapshots to GitHub, analytics or logs. Logs contain only aggregate counts and classified error types. Scan results are session-only and are not saved to settings.

Open folder uses the Windows shell with structured arguments and no command-shell interpolation. Revalidate the target location before opening; report missing/protected/changed locations without falling back to a broad command.

## Figma direction

Before UI implementation, add a separate editable Large Files frame to the existing Figma file. Reuse the suite bar, PC sidebar, typography and color tokens. Preserve the dashboard frame.

Layout: command bar and heading; root/filter panel; a slim status/progress row; a large result table; full path/details for the selected row. On narrow displays stack controls and details vertically while retaining the compact scrollable sidebar. Show explicit empty, scanning, completed and cancelled states. Any sample filenames/counts in Figma are labelled illustrative and never become runtime defaults.

## Verification gates

Pure tests cover component-aware containment, Windows case normalization, invalid roots/ranges, protected descendants, exclusions, numeric ordering, extensionless files, timestamp bounds, and hard-link accounting.

Temporary-directory integration tests cover nested traversal, overlapping exclusions, changed/disappearing entries, denied directories, symlinks, cancellation, result limits and bounded event delivery. Test fixtures own all files they create; never scan a developer's personal directories in CI.

Windows CI tests cover real path semantics and attributes. Junction and placeholder cases require platform tests or explicitly labelled adapter simulations; simulations alone must not be described as validating cloud-provider behavior.

Qt tests cover idle/scan/cancel/result states, navigation during scanning, telemetry continuing during a blocked scan, late-result rejection, result selection and shutdown. Visual inspection covers desktop and narrow layouts. Interactive Windows checks still require a real desktop session.

Before any deletion milestone, separately test confirmation binding, revalidation, changed files, retained duplicate copies, recycle failure without permanent fallback, and partial cancellation. That work is not implied complete by this read-only slice.

## Git and handoff

Build on the verified core dashboard head `70ee88cfa9b40ff609972b6a7aac3ff44e8f9365`. Use `feature/file-scanning` stacked on `feature/core-dashboard` while PR #1 remains draft. Do not merge either branch solely to start this work.

After written-design approval, create the focused implementation plan, update Figma, then implement through tests and working commits. Keep the plan, source, tests, configuration and status in GitHub. Duplicate Finder, Storage Cleaner rules and recycle confirmation each get a later focused implementation slice using this foundation.
