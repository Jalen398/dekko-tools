# Storage Cleaner: recoverable cleanup
Status: proposed for written review, October 11, 2026. No cleanup is enabled by this document.

## Goal and scope
Finish the Files & Folders cleanup flow in the existing Storage Cleaner: recycle the exact reviewed files, preserve unchecked descendants and newly created files, and report each outcome. The Apps list and Windows uninstall handoff remain a separate flow. This follows the approved storage-explorer design and its explicit native-safety gate.

The first version offers “Move reviewed files to Recycle Bin”. It does not permanently delete files, empty the Bin, remove directories, elevate privileges, or terminate applications. Recycled files continue to occupy disk space until the user empties them through Windows. Display this before confirmation and in results; never label logical bytes moved as space freed.

## Approach and alternatives
Recommended: a narrow Windows-native adapter, with a mandatory disposable-fixture feasibility gate before production wiring. It must establish both exact-identity targeting and recycle-only behavior. If either cannot be established, keep the action unavailable and report the concrete limitation.

A path-based recycling library plus a last-second stat is simpler, but does not close the race between validation and mutation; reject it as the safety basis. Private staging can support handle-based acquisition but changes Windows Restore destinations and needs persistent recovery mapping; it is outside this version. A staging fallback requires a revised design, not a hidden implementation change.

## User flow
1. Scan, browse, check folders/files and exclude descendants using the current controls.
2. Review the existing exact file list and logical-byte total. Show excluded/protected counts and any partial scan notice.
3. Prepare cleanup on a background worker, reserving the shared operation coordinator. Revalidate eligibility and create a one-use immutable intent for this generation and exact IDs. The confirmation lists eligible count/bytes and skipped items with reasons.
4. Confirm “Move N files to Recycle Bin”, or cancel without mutation. Explain that folders and excluded/unobserved files remain, and disk space is not yet reclaimed.
5. Process one file at a time, with progress and Cancel. Cancel stops admitting subsequent files; the current native operation completes or returns an observed failure.
6. Show recycled, skipped, failed, not-started and uncertain counts with per-file reasons. Provide “Open Recycle Bin” through a fixed Windows shell target. Windows manages restoring and emptying it; the app never silently empties it.

Selection changes, successful rescans and generation replacement invalidate unconsumed intents. Disable selection, scanning and app uninstall while preparation/confirmation/cleanup holds the reservation. Navigation and telemetry stay responsive. Cancelling confirmation releases the reservation. Consuming an intent is atomic; double clicks and stale callbacks cannot repeat it.

## Identity, protection and capability gate
Scanner metadata is evidence for revalidation, not deletion authority. Before each file, rediscover and apply canonical protected-location policy, reject reparse/offline entries, and validate volume identity, file identity, regular-file kind, size, modified time and root/ancestor chain against the review. Any mismatch or uncertainty skips the file. Initially restrict execution to validated local fixed NTFS volumes; removable, network, unsupported filesystems and multiple-hard-link files are skipped. No fallback to guessed paths or broad recursive operations.

The native feasibility work must demonstrate an identity-to-operation contract through the actual mutation, including root/ancestor rename, file replacement, in-place changes and competing handles. A handle that permits delete sharing is not a lock against replacement. A handle that blocks delete may also block recycling. Rechecking in a callback, binding an IShellItem, or merely holding a handle does not itself prove the contract.

Use a Windows STA worker and evaluate IFileOperation with explicit recycle-on-delete semantics, no connected-item expansion, no recursive deletion, and no automatic Yes-to-All or elevation. Validate behavior when recycling is disabled, the item exceeds Bin capacity, the Bin is unavailable, the drive disconnects, and shell settings change during execution. An unsupported condition must leave the source intact or return an accurately observed recoverable outcome; it must never authorize permanent deletion.

Acceptance requires a documented native API contract plus deterministic competing-process tests at the validation/mutation boundary. Successful stress runs alone are insufficient proof. If the contract cannot be supported, stop production mutation work, record why, and propose a separately reviewed alternative. Do not ship a button that only appears safe.

## Results and crash behavior
A queued DeleteItem success is not a completed recycle. Use the actual per-item completion result, cancellation state and confirmed recycled-item identity. Missing completion evidence is uncertain, never success. Post-operation evidence detects unexpected behavior; it cannot substitute for a preventive recycle-only guarantee. An unexpected permanent/uncertain outcome stops the batch immediately.

Each frozen item has one terminal status: recycled, skipped, failed, not-started, or uncertain. A confirmed recycled item is not retried automatically. Invalidate the storage snapshot after any mutation and require a rescan before another batch.

Before native mutation, persist a small operation-pending marker with operation ID and counts, without filenames. Remove it only after acknowledged terminal completion. On interrupted startup, explain that the previous outcome is uncertain, offer the Bin and a new scan, and require acknowledgment; never replay removal. A marker-write failure prevents mutation. Ordinary logs and preferences retain no file paths. Per-file results remain in session memory.

The mutation worker is owned and non-daemon. Closing requests cancellation and keeps the process alive until the current operation settles; show the active state and do not force-terminate the worker. If Windows terminates the process externally, the pending marker supplies the next-start warning. Application shutdown must not silently discard native work.

## Components
- Immutable cleanup intent/item/result records separate from scan records.
- Cleanup service owns validation, one-use intents, sequential execution, cancellation and result accounting.
- Windows adapter owns native identity/capability checks, STA COM lifetime and per-item outcomes. No platform-independent service invokes raw delete primitives.
- Dedicated mutation worker owns lifetime and marshals bounded progress/results to Qt.
- Storage bridge connects review/confirmation/progress/results and coordinator reservations.
- StorageCleaner QML adds the confirmation and results states while preserving the existing layout.

Reuse the shared coordinator’s external reservation API. Use one admission rule across scans, apps and cleanup; a reservation remains held until native work settles. No unrelated refactoring or changes to Messenger/Minecraft features.

## Verification and release
Use only uniquely named disposable fixtures on Windows, never actual user selections, user-wide scans, or global Bin emptying. Verify fixture content can be restored to its original location, and touch only those fixtures during cleanup of tests.

Unit tests cover frozen generations, exclusions, changed files, duplicate confirmation, reservation ownership, cancellation, incomplete callbacks, marker failures and shutdown. Native tests cover protected paths, reparses, root/ancestor replacement, file substitution, concurrent writes, locked files, hard links, unsupported volumes, unavailable recycling, recoverability and actual per-item outcomes. Inaccessible native scenarios remain explicit release blockers rather than mocked proof.

After the native gate succeeds: wire the service, exercise the Qt flow, run Windows/Linux tests and Ruff, package the Windows executable, and smoke-test startup and fixture recycling/restoration. Record exact CI/build evidence and limitations in the draft PR. Do not claim removal is enabled or complete before these gates pass.

## References
- Existing contract: docs/superpowers/specs/2026-10-11-storage-explorer-design.md
- Microsoft IFileOperation flags: https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperation-setoperationflags
- Microsoft per-item completion: https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperationprogresssink-postdeleteitem
