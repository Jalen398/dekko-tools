# Storage Cleaner: next implementation stage

Status: superseded by [the drive-wide storage explorer design](2026-10-11-storage-explorer-design.md) after the user expanded the requested scope. Retained as historical context; scanner and cleanup actions are not implemented.

## Outcome

Replace the roadmap page with a Windows-only, read-only inventory of narrowly defined cleanup candidates. The user explicitly starts a scan, selects categories and inspects exact paths, modified dates and logical sizes. Display estimated candidate bytes rather than promising reclaimable disk space. No file deletion, empty-bin action, privilege elevation or security setting change is included in this stage.

## Category scope

| Category | Discovery and boundary | Initial eligibility |
| --- | --- | --- |
| User temporary files | Windows-discovered Local AppData, fixed `Temp` child | Regular files last modified at least seven days ago |
| User crash dumps | Windows-discovered Local AppData, fixed `CrashDumps` child | `.dmp` files at least seven days old |
| Thumbnail cache | Windows-discovered Local AppData, fixed `Microsoft/Windows/Explorer` child; nonrecursive | `thumbcache_*.db` at least seven days old |

These are candidates for review, not proof that a file is unused. Unsupported or unavailable categories are labeled explicitly. System temp, Windows Update caches, application/browser caches, generic logs and Recycle Bin content are deferred until their category-specific contracts are designed. The general file scanner's blanket AppData protection must not be loosened to support this feature.

## Architecture

Add a category registry and Windows-known-folder discovery service. Each immutable descriptor contains a stable ID, label, trusted discovered root, recursion rule, file pattern and minimum age. A dedicated cleaner policy admits only these fixed roots; user input cannot supply an arbitrary root or broaden the patterns. Preserve application-data exclusions, user exclusions, local-drive checks, ancestor checks and reparse/offline rejection. Canonical discovery must reject aliases to Windows, Program Files, the app's own data or excluded locations before traversing an allowlisted category.

A read-only inventory service produces immutable category results and file entries. Reuse the existing bounded enumeration mechanisms and application-wide FileScanCoordinator with owner `cleaner`; keep current ownership/cancellation semantics. Limits apply across the entire scan: 100,000 result files, one million inspected entries, 10,000 pending directories, with bounded event batches. Cancellation, unavailable categories and limits produce explicit partial results. Do not open file contents or persist scan paths.

The Qt bridge owns scan drafts, category selections and the frozen result snapshot. The QML page follows the current compact JARVIS shell, with category cards, aggregate counts, a virtualized preview list, file details, scan/cancel controls and an active-tool banner. Results survive suite navigation. Changing category selection recalculates preview totals but does not silently rescan. Open folder must revalidate the selected snapshot before invoking Explorer.

## Verification requirements

Use temporary fixtures and injected category discovery for portable tests; never scan the actual user's Temp during tests. Cover the age boundary, category patterns, nonrecursive thumbnail scope, exclusions, missing roots, symlinks/junctions, root replacement, canonical protected aliases, duplicate/hard-linked identities, aggregate limits, cancellation and busy ownership. Native Windows fixtures verify the dedicated category policy. UI tests cover category toggles, exact totals, preview selection, narrow layout and suite navigation. Render and inspect the page using the approved design; editable Figma synchronization remains deferred because of the exhausted quota.

## Later cleanup stage

Any future removal implementation needs a separate reviewed mutation contract: explicit per-file preview and confirmation, retained-copy constraints where relevant, identity revalidation, recoverable deletion support and accurate success/failure accounting. This inventory does not authorize that implementation or deleting user files.
