# Managed Recovery validation

## Behavior and limits

Storage Cleaner moves the exact confirmed eligible files into `%LOCALAPPDATA%/DekkoTools/Recovery/objects` on the user's profile volume. That volume must be local, fixed and NTFS. A move does **not** reclaim storage. Recovery offers original-location Restore without overwrite and a separate Permanently delete confirmation. No original-file purge, Recycle Bin fallback, recursive directory removal, cross-volume copying, automatic expiry or automatic purge is implemented.

Each file is revalidated and mutated through the same Windows handle. Source/payload identity, size, modification and creation metadata, link count, attributes, protected paths, ancestry and registered destination identity are checked. Sources use GENERIC_READ|DELETE with read sharing only; ancestor guards use share-accounted FILE_LIST_DIRECTORY and deny deletion. Unsupported, changed, protected, reparse, offline or locked files are skipped. Recovery retains individual results with original locations and reasons; reported deleted bytes are logical sizes, not guaranteed free-space gains or secure erasure.

The protected local SQLite journal persists original locations and file identity so restart recovery can work. These paths are not written to normal logs or settings. Do not manually delete Recovery or its journal while files remain stored; doing so destroys Dekko's mapping needed for restore. Uncertain records are retained and block new mutation until observations can establish a safe state. A missing payload after interrupted purge is never treated as proof of successful deletion.

## Native API evidence and corrections

- The rejected Shell Recycle Bin investigation is retained in `windows-recycle-contract.md`; it was not shipped as a mutation backend.
- Python 3.12 scan IDs require FileIdInfo's 64-bit volume serial and 128-bit file ID. The initial legacy 32-bit comparison failed native tests and was replaced.
- `SetFileInformationByHandle(FileRenameInfo)` rejected a non-null destination RootDirectory with WinError 87 in the runner. The adapter uses user-mode `NtSetInformationFile(FileRenameInformation)` with that pinned directory and the already validated source handle, preserving no-overwrite behavior. No pathname fallback exists.
- Private ACL descriptors are compared after Windows canonicalization because the runner's current-user SID is rendered as the LA alias. Only the current user and SYSTEM full-control grants are accepted.
- The registration manifest is read with ReadFile through its retained handle. Reopening it with Python file I/O was incompatible with the guard's delete-access sharing and failed native validation.
- Permanent purge uses FileDispositionInfo on a validated acknowledged Recovery payload handle. Journal completion occurs after handle release and an absence check; delayed or ambiguous completion remains uncertain.

Primary interface references: [NtSetInformationFile](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntsetinformationfile), [FILE_RENAME_INFORMATION](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/ns-ntifs-_file_rename_information), [FILE_ID_INFO](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_info), [SetFileInformationByHandle](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfileinformationbyhandle).

## Automated evidence

Final tested code: `13a0cce4c687886027f4a53f4a437e30a8584df4` (local equivalent `b1e4b8c`). [Tests 38373313863](https://github.com/Jalen398/dekko-tools/actions/runs/38373313863) passed Windows **295 tests, 2 platform skips**, Ubuntu **248 tests, 49 platform skips**, and Ruff on both. A skipped Linux native test is not Windows evidence.

Earlier native gate `48c5c8f7057156558c46bc741b0b120ef2814d74`, [Tests 38320422972](https://github.com/Jalen398/dekko-tools/actions/runs/38320422972): Windows 272 passed / 2 skipped and both-OS Ruff succeeded. This gate included held-handle move/restore, Unicode/long paths, protected/reparse/hard-link/mapped/changed files, competing-process rename prevention, private root registration, mutex ownership, move crash points and basic permanent purge. It predates the final review fixes.

The first extended suite reached the QML tests after its native fixtures passed but then exited because the standalone fixture had created QCoreApplication before pytest-qt initialized QApplication. The native fixture test now requests pytest-qt’s qapp first; this changes test ownership only, not the standalone packaged harness.

The integrated predecessor `8248aad48d922a71ac2ae56762ff6a277a952d84` passed [Tests 38371853261](https://github.com/Jalen398/dekko-tools/actions/runs/38371853261) and [Build 38371853259](https://github.com/Jalen398/dekko-tools/actions/runs/38371853259), including the packaged generated-fixture roundtrip and offscreen startup. It predates the final profile/result/lifetime additions and is not the final delivered build.

Local Qt renders inspected the list and full destructive confirmation at 100%, 150% and 200% scale, including a 680-pixel-wide window. File count, total size, full acknowledgment and the complete destructive button text remain readable. These are Linux renders, not interactive Windows DPI acceptance.

Final [Build 38373313848](https://github.com/Jalen398/dekko-tools/actions/runs/38373313848) passed source tests, PyInstaller packaging, the packaged recovery fixture check, ten-second offscreen application startup and artifact upload. The generated fixture covers move, journal reopen, restore, occupied-destination preservation, explicit purge, cancellation after one item, and closing after native disposition before Qt result delivery. The worker settles and the journal records completion before exit. Native subprocess tests separately cover process interruption before/after move and purge mutation; full interactive GUI restart acceptance remains pending.

[Download artifact 11799573334](https://github.com/Jalen398/dekko-tools/actions/runs/38373313848/artifacts/11799573334): 267,071,092 bytes, expires October 27, 2026. SHA-256: `8f0c54c61bb73a1205c0b9b0961cb099ba1427e7983654aee7285aa6076209a3`. Extract the entire ZIP and keep `_internal` beside `DekkoTools.exe`. Subsequent documentation-only commits do not alter the tested code.

Final local suite: 248 passed / 49 platform skips, Ruff clean. Final native cases include read mapping after the original handle closes, long paths, separate-process replacement attempts, hard links, reparse ancestors, exact restore collision, profile/LocalAppData volume guard, delayed deletion held by another reader, interrupted-purge ambiguity, one-use and stale confirmation rejection, and owner-specific startup blockers.

## Independent review and decisions

The single independent review found no Critical wrong-target mutation defect. Its Important findings were addressed with regressions: preserve action provenance across uncertainty; pin both profile and LocalAppData ancestor chains; retain skipped/failed/not-started per-item results and final deleted-byte totals; prove delayed/interrupted purge and packaged partial-cancel/shutdown boundaries. The interrupted review was completed by a replacement reviewer after the session restart, without a second review/fix cycle.

Implementation rulings, in execution order:

1. Skill bookkeeping helpers were unavailable, so the plan used a manual ledger and exact test commands. Cost: manual bookkeeping.
2. Isolated journal tests were prepared during native CI; no runtime mutation was enabled before its gate. Cost: sequencing only.
3. Use documented NtSetInformationFile for pinned-root rename after the Win32 wrapper rejected RootDirectory. Cost: Windows compatibility requires native validation, which is recorded above.
4. Isolated service, worker and admission tests were implemented while native CI ran, keeping tasks open until native evidence arrived. Cost: sequencing only.
5. Name the worker-owned service context `recovery_runtime.py`, because the repository excludes `*session*` to prevent credential artifacts. Cost: naming only.
6. Hold the process mutex and recovery-root directory guards for the worker lifetime. Cost: only one running Dekko instance can access Recovery at a time.
7. Resume the interrupted independent review with a replacement reviewer. Cost: some repeated inspection.
8. Add optional persisted `pending_action`, deriving it only from unambiguous older preparing states. Cost: an additive journal field; old uncertain actions are never guessed.
9. Resolve only the fixture harness's newly created temporary root to expand Windows 8.3 aliases. Production path rejection remains strict. Cost: fixture-only normalization.
10. Package restart coverage uses journal close/reopen; separate native subprocess tests prove actual process interruption, while interactive GUI restart remains an external acceptance item. Cost: no claim of full interactive restart validation.

Deferred minors: unsupported-drive skips currently share the generic unavailable reason (the supported-volume limit is visible); Recovery UI help does not yet include the journal-privacy/manual-deletion copy provided above; the worker clears its active flag just after queued terminal emission (immediate-next-operation regression passes, no failure reproduced).

## Remaining external acceptance

Clean-machine/normal-user launch, the user's Windows 10 installation, interactive Explorer/Windows Settings uninstall, mixed-monitor DPI and third-party cloud-provider behavior are not established by CI. The preview is unsigned and is not an installer. App last-opened history remains Unknown because no validated native history provider is enabled. Nothing here claims that app history or direct MSI uninstall was implemented.
