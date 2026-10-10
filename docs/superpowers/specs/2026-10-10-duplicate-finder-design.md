# Duplicate Finder: exact-match preview

Status: written specification approved by the user on 2026-10-10. This document does not claim implementation or approve file removal.

## Intent and milestone boundary

Help the user identify redundant copies in a chosen local Windows folder, see every copy's path/size/date, and understand the amount of duplicate logical data. Preserve the JARVIS-style dashboard, suite tabs and PC sidebar. Keep the existing Messenger Sender untouched. GitHub remains the canonical home.

This milestone adds exact duplicate detection and grouped inspection. It reads file contents only after the user starts the scan. It does not execute files, unpack archives, examine image similarity, choose a preferred copy, select files for removal, recycle files, or permanently delete anything. The later removal milestone will supply explicit selection, retained-copy checks, final preview, confirmation and a Windows recycle backend.

## Approach and alternatives

Recommended: reuse protected enumeration, group candidates by exact logical size, hash only size groups containing at least two distinct physical files with SHA-256, then compare bytes within matching hash buckets. This bounds unnecessary reads and makes equality independent of a hash alone. A matching filename is irrelevant; differently named files can be duplicates and identically named files can differ.

Alternative: size plus SHA-256 alone. It reads less but provides no byte-comparison verification and weakens collision regression coverage.

Alternative: persistent indexing or an external duplicate-search executable. It may accelerate repeated scans, but introduces stale records, persistence or packaging dependencies before this module needs them. Keep results and digests session-only.

## User flow and defaults

1. Open PC Tools > Duplicate Finder. Show READY TO SCAN and an empty explanation; never sample production results.
2. Choose one local folder, including its descendants. The first version accepts one root, matching Large Files. Multiple roots can be added without changing the service's equality rules.
3. Optional filters: minimum size (default 1 MiB), maximum size (blank means unlimited), comma-separated extensions, and a relative subfolder. An empty extension filter includes extensionless files. A zero minimum includes empty files, which contribute zero redundant bytes.
4. A visible total read budget defaults to 100 GiB, editable from 1 through 1,024 whole GiB. This includes hashing and byte-comparison reads. Show the chosen value in the immutable scan summary.
5. Explicitly start. Report FINDING CANDIDATES, HASHING, VERIFYING, CANCELLING and final outcomes. Progress includes inspected files, candidate files, files hashed, bytes read, completed groups, skipped counts and elapsed time. Do not invent an overall percentage while traversal size is unknown.
6. Completed groups sort by redundant logical bytes descending, then a stable path key. Each header shows copy count, size per copy and `(distinct copies - 1) * size`. Call this redundant logical data, never guaranteed recoverable disk space.
7. Expand a group and select a row to inspect the full path, modified date, exact integer bytes, human-readable size and scan-time verification status. Open folder revalidates the selected entry and opens its containing directory with structured arguments. It never executes the file.
8. No preferred or removable copy is preselected. Selecting a row is inspection only. The UI says: `Preview only. File removal is not available in this build.`

Draft fields and completed results survive suite/module navigation. Editing a draft does not relabel previous results. A new explicit scan replaces the old result snapshot. Results are observations at scan time, not a promise that files remain identical afterward.

## Content-reading safety: required before hashing

The existing path policy and metadata scanner remain the first filter. Their lexical checks alone are insufficient authority to read file contents through aliases or a changed path. Add a Windows handle-based reader as a separate adapter; do not use unguarded `Path.open()` for production hashing.

The adapter must enforce these invariants before the first content read:

- Only a regular, local, existing file inside the selected root and outside protected/excluded locations qualifies. No elevation, network/device paths, alternate data streams, reparse points, offline/recall placeholders or unrecognized file identities.
- Validate the current ancestry, root identity and candidate metadata. Obtain the file's identity and final normalized location from the opened handle, and compare against the enumeration snapshot.
- Compare the opened location, selected root and protection/exclusion roots in a consistent canonical Windows namespace. Use handle-derived volume paths rather than assuming a drive letter uniquely identifies a location. A SUBST/alternate-drive alias must not bypass protection. If canonical protection cannot be established, scanning fails closed before content reads.
- Open existing data read-only, without enabling reparse traversal on the final component, and permit read sharing only while hashing/comparing. A file being written, renamed or deleted by another process is skipped when the sharing contract cannot be established; do not retry indefinitely or modify other applications.
- Recheck attributes and metadata on the opened handle. A no-recall flag is not proof that every cloud provider will avoid hydration; unsupported/cloud entries must be rejected, with provider-backed verification tracked separately.
- Hold handles during the actual operation and close them on every exit path. Recheck identity, size and modification time after reading and before publishing the group. Changed or missing files are skipped. Do not claim an atomic snapshot of the whole filesystem.

Canonical-path discovery, file I/O and shell-target validation run outside the UI thread. Failure to discover required protection roots blocks the scan; an isolated permission/sharing/read failure skips that file and preserves unrelated results. Error messages and logs contain classified reasons rather than raw exceptions containing paths.

Microsoft references for the implementation adapter:

- [CreateFileW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew): OPEN_EXISTING, sharing behavior, reparse handling and no-recall semantics.
- [GetFinalPathNameByHandleW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfinalpathnamebyhandlew): normalized handle paths and volume-GUID names.

The APIs support the proposed adapter; the adapter's guarantees still require Windows tests. In particular, opening the final component without reparse handling is not sufficient to validate its ancestors.

## Detection and accounting

Enumerate without reading contents and retain at most 100,000 eligible candidate records. Keep the existing 1,000,000-inspected-entry and 10,000-pending-directory limits. Deduplicate reliable volume/file identities: hard links represent one physical file, not independent redundant copies. Missing identity is an explicit skip for this module.

Hash only size buckets containing two or more independent candidates, in chunks no larger than 1 MiB. Check cancellation and remaining read budget between chunks. Never load whole files or whole groups into memory. An unexpected short read, size growth or metadata change invalidates that candidate.

Within each size/hash bucket, compare members against representatives to form byte-equal subgroups. A forced hash collision must separate unequal contents. Hold at most two content handles at once during comparison. Recheck both sides before accepting equality. If a representative changes or becomes unavailable, discard its in-progress subgroup rather than promoting unverified members.

Publish only fully processed, verified subgroups with at least two valid independent members. Cancellation or read-budget exhaustion drops the current incomplete hash/comparison work and preserves previously completed groups. If enumeration hits a limit, processing the retained candidates is allowed, but the final scan must remain explicitly incomplete. Do not imply that unprocessed files are unique.

All read operations, including repeated representative reads, count against the byte budget. Checks occur before reading another chunk. Budget exhaustion is RESULT LIMIT REACHED with a reason and actual bytes read. It must never silently truncate a digest or accept a partial comparison.

Final outcomes: SCAN COMPLETE, COMPLETED WITH SKIPS, CANCELLED, RESULT LIMIT REACHED, ERROR. Zero verified groups means no exact matches in the processed scope; when incomplete, explicitly say that the full scope was not checked.

## Architecture and lifecycle

Keep Qt out of services. Proposed focused files:

- `services/duplicate_models.py`: frozen query, group, progress and result records, including task/generation IDs and immutable completed member tuples.
- `safety/windows_reader.py`: context-managed guarded Windows reads and handle/canonical-location validation, with an injected adapter for deterministic tests.
- `services/duplicates.py`: candidate size buckets, bounded hashing, byte comparison, grouping and logical accounting.
- `core/file_scan_coordinator.py`: application-owned admission for one active file scan across Large Files and Duplicate Finder. Telemetry retains its independent worker.
- `bridge/duplicates.py` and `bridge/duplicate_list.py`: persistent state and a virtualized flat model with group-header/member row types and explicit expansion state.
- `ui/pages/Duplicates.qml`: scope controls, phase/status, grouped rows and selected-copy details.

Reuse `walk_files`, `PathPolicy`, `FileEntry` and the bounded scan worker pattern. Generalize operation dispatch only where needed; preserve Large Files behavior and regression coverage. Extract shared policy creation/open-folder validation into focused helpers if both bridges need it, without adding unrelated refactoring.

The coordinator rejects a second scan while either module is active or cancelling. Both pages identify which tool owns the active scan and offer navigation to it. Cancellation is scoped to the owning task. No second worker is started before acknowledgement. A blocked read can delay cancellation; the UI reports that honestly. Switching suites does not stop a scan.

Workers emit immutable task-tagged events through a bounded queue (eight pending events), checked for cancellation while waiting. Throttle UI delivery to ten updates per second. Model mutations happen on the Qt thread. Closing requests cancellation and allows process exit for the read-only worker. Late events never overwrite another task's results.

No new runtime dependency is anticipated: hashlib plus the existing Python/Qt stack and a narrow Windows standard-library adapter. Do not persist filenames, digests, content, results or selections. Logs record only tool, outcome and aggregate counters.

## Figma and responsive layout

Execution update 2026-10-10: after asking to continue, the user stated they cannot purchase Figma access. The UI now uses the existing approved JARVIS design with native Qt render validation; editable Figma synchronization is deferred. This replaces the earlier Figma-before-QML gate below without bypassing the tool quota.

Reuse the inspected existing suite bar, PC sidebar, token colors and file-control components in file `flOR3IUImnB9uQyMWTslIl`. Keep the Dashboard frame untouched. Add a separate Duplicate Finder frame with an active Duplicate Finder sidebar item, scope/read-budget controls, phase/status strip, collapsible group headers, member rows and selected-copy details. At narrow widths stack controls/details, keep full paths accessible and virtualize member rows.

Design fixture: one group of three 256 MiB ZIP copies, 512 MiB redundant logical data, illustrative paths and dates. Mark it illustrative; no values become production defaults. Empty/finding/hashing/verifying/cancelled/limited states must explain what has and has not been checked.

On 2026-10-10, read-only Figma calls successfully inspected the reference frame `9:23`, existing components and variables. The subsequent Duplicate Finder screen-creation call was rejected by the Starter-plan tool quota. No new Duplicate Finder frame or completed visual validation is claimed. Complete and inspect the editable Figma screen before implementing the QML page; do not bypass the quota using another access route.

## Verification and acceptance

Tests must cover exact copies with different names; same-size unequal data; forced digest collisions; extensionless/empty files; hard links; unknown identities; deterministic numeric group ordering; exact logical totals; changed, removed, unreadable and actively written files; candidate/hash/verification cancellation; budget exhaustion; bounded memory/chunks/handles; no persistence of sensitive content; and handle closure after errors.

Windows integration must cover real file IDs, sharing violations, junction/reparse rejection, replacement between enumeration/open/read, canonical containment, protected-root aliases using a temporary SUBST mapping where permitted, and packaged installation protection. Tests own all temporary paths and restore temporary drive mappings in finally blocks. Provider-specific cloud hydration and interactive Explorer behavior remain separately labeled until tested on actual fixtures.

Qt coverage must prove one shared file-scan admission, independent telemetry, task ownership and stale-event rejection, draft/result persistence across suites, virtualized groups, keyboard selection, precise selected-copy details, and warning-free desktop/narrow layouts. Existing Large Files tests remain green. No fake digest/progress or automatic scan in production.

## Git and next handoff

Use `feature/duplicate-finder`, based on `feature/file-scanning` at canonical GitHub commit `991d26a3c128722e1dfa2e167002ed13d1b61ebd`. Main and earlier draft PRs remain unchanged. Commit this design before implementation. After written-spec review, prepare the focused implementation plan using Superpowers, finish Figma design, then implement and commit tested milestones. Keep a final independent review and Windows/Ubuntu CI as completion gates.

Self-review: the milestone is read-only; detection and inspection are separated from removal, scan-time equality is distinguished from future file state, all resource limits have explicit partial outcomes, and Figma/Windows validation gaps are stated rather than assumed complete.
