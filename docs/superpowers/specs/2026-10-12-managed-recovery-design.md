# Storage Cleaner: managed recovery and permanent cleanup

Status: proposed written design, October 12, 2026. The user approved switching direction from Windows Recycle Bin to managed recovery plus separately confirmed permanent deletion. This document awaits written-spec review; no mutation has been enabled.

## Goal and supersession

Keep the existing largest-first scan, parent selection, nested exclusions and exact review. Add two deliberate stages: move reviewed files into Dekko-managed recovery, then let the user Restore or permanently delete selected recovered files to reclaim storage.

This supersedes the recycle-only mutation design in `2026-10-11-storage-cleanup-design.md` and its blocked implementation plan. The earlier explorer and Apps features remain. It does not authorize an assistant or test to remove actual user files; runtime actions require the app user's confirmations. Tests use generated fixtures exclusively.

## Chosen approach and trade-offs

Use a native handle for the same file from validation through rename or deletion. Windows SetFileInformationByHandle accepts the open file handle for rename and deletion disposition, avoiding the separate Shell path lookup that blocked the previous approach. This is a documented candidate mechanism, not a claim that the complete adapter has already passed native validation.

The alternatives are the blocked Shell recycling approach or a Windows Settings cleanup handoff that cannot preserve Dekko's exact selection. Managed recovery preserves that selection and supports restart recovery, at the cost of a persistent original-location journal and an app-specific Restore flow.

Initial execution supports the user's profile volume only, and only when it is a ready local fixed NTFS volume. Inventory continues to show other drives, but their cleanup rows explain “Recovery is not supported on this drive yet.” No cross-volume copy-and-delete fallback. Additional-volume recovery is a later extension.

## User flow

1. Select and exclude files as today, then open the exact review.
2. Click “Move to Recovery”. Preparation revalidates the frozen review, lists eligible count/logical size and per-item skip reasons, and displays: “Files remain on this drive and still use storage. You can restore them from Recovery.”
3. Confirm the listed batch once. Process files sequentially; Cancel stops new items and allows the current item to settle.
4. Open the new Recovery view within Files & Folders. Show original name/location, logical size, date moved and status; sort largest first, support search and checkboxes. All destructive selections start unchecked. Recovery contents are excluded from ordinary cleanup scans.
5. “Restore selected” shows the destination and count before confirmation. Restore to the original location only. An occupied destination, changed parent directory or missing parent produces a conflict and preserves the recovery copy; never overwrite or silently choose another destination.
6. “Permanently delete selected” opens a separate confirmation with the exact recovered-file list, count and logical size. State: “These files will not go to the Recycle Bin and cannot be restored by Dekko.” Require a distinct acknowledgment checkbox and an explicit “Permanently delete N files” button. The main review cannot directly purge original files.
7. Show individual moved/restored/deleted/skipped/failed/not-started/uncertain outcomes. Do not auto-empty, expire, purge on exit or automatically select all Recovery contents.

Moving to Recovery does not reclaim space. Permanent deletion removes directory entries after native completion, but logical bytes are not a promise of physical savings because of compression, sparse files and filesystem accounting. Show logical bytes deleted separately from an optional observed volume free-space change; label that measurement as potentially affected by other activity. Deletion is not secure erasure.

## Recovery location and persistent journal

Use `%LOCALAPPDATA%/DekkoTools/Recovery/` on the supported volume, with a private object directory and SQLite journal. Discover the actual known-folder path through Windows, validate canonical volume identity, reject reparses, and use an application-owned directory with restricted inherited access (current user and SYSTEM). Verify existing directory identity and permissions rather than adopting arbitrary contents. Failure to establish a trustworthy recovery location disables mutation.

Store payloads under generated UUID names, preserving the file through a same-volume rename. Keep original names and relative restore components in the journal. Payloads are not copies and have the same on-volume file identity after a successful move. Do not use the Windows Recycle Bin or modify its internals.

The journal records entry/operation IDs, original canonical location and ancestor identities, registered recovery-root identity, generated payload name, volume/file identity, size/timestamps, operation state and result. This is an explicit exception to the previous session-only path rule: original paths must persist for Restore. Explain this in Recovery help. Paths stay local in this protected journal, never ordinary logs, telemetry or preferences; no content indexing or cloud sync. Do not claim journal encryption.

Use SQLite full synchronization and a transaction before each native mutation to record intent, followed by a transaction recording the observed result. Rename and database commit are not one transaction: startup reconciliation handles interruption between them. Journal-write failure before mutation prevents it; failure after mutation stops the batch and leaves recovery required. Never overwrite a corrupt journal with an empty database. Keep unresolved records and payloads available for investigation.

Terminal restored/deleted records may be removed after acknowledgment; unresolved records must remain. Recovery data is not a cache: app updates and configuration reset must preserve it. No automatic recursive directory cleanup. Warn in Recovery help that manually deleting the recovery directory or app data loses recoverability.

## Native identity and protection contract

Validate the frozen scan generation and exact IDs. Reject unknown or changed identity, size, modification time, unsupported volume, non-regular file, reparse/offline/cloud placeholder, multiple hard links and protected/excluded location. Unchecked, new, unobserved and containing-directory entries are never targets.

Open source files with GENERIC_READ | DELETE and sharing that excludes WRITE and DELETE; retain the handle through validation, mutation and result capture. Do not use metadata-only access as a sharing lock: the earlier experiment proved that insufficient. Acquire ancestor and destination-directory handles with access that participates in directory sharing checks, deny DELETE sharing, and verify identity/canonical location while held. The adapter must prove these directory locks on supported Windows versions instead of reusing the existing metadata reader's claims.

Move and Restore use FileRenameInfo, a pinned destination-directory handle plus a single validated basename, and ReplaceIfExists=false. Keep source and ancestor guards live throughout. Resolve protected Windows/application roots canonically and fail closed when discovery fails. The Recovery service has a narrowly scoped exception for its registered payload directory; ordinary file cleanup cannot select AppData or arbitrary files there.

Permanent deletion accepts only an acknowledged Recovery entry, reacquires and validates its exact payload handle, matches journal identity and metadata, rejects extra hard links and verifies containment under the registered root. It then uses FileDispositionInfo on that same handle and closes it. A successful disposition request is not itself reported as completed deletion; verify the terminal result, otherwise report pending/uncertain and retain the journal. No pathname unlink fallback, POSIX force-delete flags, recursive deletion or removal of original locations through the purge path.

Even inside Recovery, the pathname alone is never authority. If an external process replaces or modifies a payload, skip it and retain a recovery-required record. Source/destination replacement, file-ID reuse and journal tampering must not be disguised as successful recovery. Validate record structure and generated basenames; journal contents are data, not executable paths or commands. The app does not claim resistance to administrator/kernel compromise, malicious same-account edits to its journal, or hardware failure; those are not reasons to weaken ordinary identity and containment checks.

Native tests must establish that the selected sharing/access modes permit our handle-based mutation while preventing competing rename/write operations. If the handle combination cannot satisfy that contract, report the specific failed case before enabling the relevant action.

## Crash recovery and state machine

Per-entry states: preparing-move, stored, preparing-restore, preparing-purge, restored, deleted, conflict, and uncertain. Persist the intended operation before touching the file and its observed terminal state afterward.

On startup, inspect unresolved records using read-only identity checks. A matching payload at the registered recovery location means it is still stored; a matching original at its expected location with no payload means the move did not persist or Restore completed, according to the recorded intent. Both present, neither present, changed identity, missing volume or damaged journal is uncertain. For an interrupted purge, missing data is not proof of successful deletion: mark outcome unknown. Do not automatically repeat any move, restore or purge.

Show the recovery issue and allow safe inspection; acknowledgment alone never turns an uncertain entry into a purge candidate. Block new mutation while journal integrity or storage-root identity is unresolved. Ordinary read-only views remain usable; reconcile shared scan/uninstall recovery blockers without competing startup reservations.

## Admission, cancellation and lifetime

Use separate one-use confirmations for move, restore and purge, bound to immutable entry sets and revisions. New scans, selection changes or recovery-list revisions invalidate pending tokens. A double click cannot consume a token twice.

Reuse the application-wide coordinator: no scan, uninstall or other cleanup mutation may start while preparation/confirmation/native execution owns the reservation. A process-level Windows named mutex keyed to user and recovery root prevents a second Dekko instance from mutating the same journal. Journal transactions alone are not sufficient for cross-process admission.

Run native operations on an owned non-daemon worker; keep Qt responsive and bound/coalesce progress. Closing requests cancellation and defers exit until the current native operation and journal update settle. Keep the reservation until then. External process termination is handled through reconciliation, not automatic replay.

After movement/restoration/purge or uncertainty, invalidate affected scan totals and require a new scan before another original-file cleanup batch. Do not hide partial success behind an all-or-nothing success message.

## Modules and delivery sequence

- Native recovery adapter: guarded handle acquisition, registered-root validation, same-handle rename/disposition and observed outcomes.
- Recovery journal: typed records, transactional intent/result persistence and read-only reconciliation.
- Recovery service: exact intents, policy, confirmation consumption, per-item state transitions and cancellation.
- Owned mutation worker and Recovery Qt bridge: lifetime, admission, progress and model updates.
- Existing Storage bridge/QML: review handoff plus Recovery list, Restore and permanent-delete confirmations.

First prove move and restore with a tiny disposable native fixture, including held-handle substitution tests. Then implement journaling and crash reconciliation, integrate move/restore UI, and finally add purge with its independent confirmation. Each stage remains disabled until its own checks pass. Purge must not be enabled merely because move/restore works.

## Acceptance and verification

Cover parent selection with nested exclusions, stale generations/revisions, duplicate confirmation, new-file preservation, logical totals and unsupported drives. Native fixture tests cover file and ancestor replacement at operation boundaries, directory-lock behavior, in-place writers, mapped/locked files, reparses, hard links, Unicode/long paths, canonical protected paths, no-overwrite collisions and same-handle targeting. Unsupported path forms produce explicit skips rather than lossy normalization.

Crash-inject before/after each journal commit and native operation; verify no replay, identity-based reconciliation and no lost mapping. Cover full disk, write/flush failure, corrupt records/database, missing payload/root, modified payload, second process, simultaneous uninstall recovery marker, cancel mid-batch and window close. Keep actual restore/purge tests confined to registered generated fixture directories; never delete or scan real user data.

Run full Windows/Linux tests and Ruff, inspect the compact QML and high-DPI views, and test packaged Windows move/restore/purge on fixtures. Record precise native evidence and supported limits. Publish to the feature branch/draft PR; do not merge main or describe the feature as finished without the corresponding implementation and evidence.

## References

- Prior investigation: `docs/windows-recycle-contract.md`
- Same-handle API: https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfileinformationbyhandle
- Root-directory relative rename and collision behavior: https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_rename_info
- Share-access participation: https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-fsa/8c0e3f4f-0729-49f4-a14d-7f7add593819
