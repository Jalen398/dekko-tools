# Windows recycle contract investigation

Status: BLOCKED at Task 1 of the approved recoverable-cleanup plan (October 11, 2026). Product cleanup remains disabled. This report is not a claim that safe recycling is impossible; the selected shell-and-handle approach has not established the stricter reviewed-identity contract.

## Contract finding

Microsoft documents that an open handle without FILE_SHARE_DELETE prevents subsequent opens requesting DELETE access; that access covers both deleting and renaming. With FILE_SHARE_DELETE, competing processes can acquire delete access and rename the file. These restrictions require a handle whose granted access participates in share accounting. An attributes-only handle is insufficient, even if its share flags omit DELETE. Reusing the existing read adapter is not a validated mutation contract.

IFileOperation.DeleteItem accepts IShellItem, queues work, and does not accept the existing file handle or an expected volume/file ID. Its public contract does not promise atomic identity comparison against the scanner's recorded ID. PreDeleteItem runs before deletion, but its documented callback contract does not provide a lock handoff or atomic identity condition. A last-second path check leaves a gap after the check; an IShellItem alone is not documented proof that a reviewed identity stays targeted after replacement.

This is the reason for blocking, even before recycle-only behavior is validated. No production adapter, service, worker or cleanup button was added. No permanent-delete fallback was introduced.

## Executable experiment

`tests/native/recycle_contract_probe.py` creates its own uniquely named disposable directory, registers fixture IDs and rejects unregistered/replaced/reparse targets. It accepts no external target directory. On Windows it holds a GENERIC_READ handle and, while that handle is still held:

1. Attempts a second open for DELETE access (without deleting or setting any disposition).
2. Starts a separate process that attempts to rename the fixture and create a replacement at the original name.
3. Captures errors, whether the replacement has a different file ID, and whether the original payload survived.

The two share modes are READ|WRITE and READ|WRITE|DELETE. The expected first result is sharing violation 32 for both operations; the expected second result is successful opens/rename with a distinct replacement. The probe never calls IFileOperation or any recycling/deletion API. Temporary-directory teardown removes only generated fixtures. Its containment checks are a test-harness guard, not a race-proof production mutation boundary.

Run on Windows:

```
python -m pytest tests/native/test_recycle_contract.py -v
python tests/native/recycle_contract_probe.py
```

The JSON capability report always says supported=false. Passing primitive tests demonstrate the lock trade-off only. They do not establish shell recycling behavior or restore support.

## Evidence and unperformed gates

Local Linux baseline: 194 passed, 10 skipped. New harness checks: 5 passed, 1 Windows-specific skip. Initial Windows CI run 38141262470 exposed a bug in the probe: its attributes-only handle did not enforce the intended sharing restriction (1 failed, 207 passed, 2 skipped). Independent review identified the same cause using the MS-FSA sharing algorithm. The probe now requests GENERIC_READ; its unchanged native assertion supplies the regression check. Corrected commit 497d4ad74bc010dae93a4adbcdcd7e89720202c2 passed Windows CI: 208 passed, 2 skipped; Ubuntu: 199 passed, 11 skipped; Ruff passed on both. Run: https://github.com/Jalen398/dekko-tools/actions/runs/38227452949 . The native share-mode assertion ran and passed on Windows (not skipped). This verifies the primitive trade-off, not recycling.

Not exercised: shell recycling/restoration; full/disabled/unavailable Bin; shell settings changing during operation; actual root/ancestor replacement during shell mutation; drive disconnect; unsupported volumes; locked-file recycling; hard-link recycling; long-path/alias shell handling; cancellation callbacks; packaged interactive cleanup. These remain unproven release gates, not implicit passes. Native mutation experiments after the primitive are intentionally not implemented because the required documented contract was not established first.

## Next design decision

The approved design excludes staging, so introducing it here would silently change restore behavior. One possible revised approach acquires the exact file through a handle and moves it into app-managed recovery storage with an original-path journal and an explicit Restore action. That needs its own durable recovery design and Windows proof; it cannot be called ordinary Recycle Bin restoration. It also does not free physical disk space until a separately confirmed permanent purge, which is outside the current approved scope.

Another option is to expose a Windows-managed cleanup handoff while retaining the explorer as a preview. That can be implemented without claiming the app enforces an exact-reviewed-list mutation contract, but Windows then owns the final selection and confirmation. Neither alternative has been substituted for the approved design.

## Review correction

The first probe incorrectly treated FILE_READ_ATTRIBUTES as a sharing lock. Microsoft MS-FSA section 2.1.5.1.2.2 excludes metadata-only access from the relevant share checks. The correction requests GENERIC_READ on generated fixtures only. This fixes the experiment; it does not solve the identity-to-shell-mutation blocker. Independent review found no other Important issues in the fixture-only change and agreed with the narrow BLOCKED conclusion. It also flagged that pre-existing WindowsContentReader metadata-only ancestor handles do not establish rename exclusion; that separate reader behavior has not been fixed or certified by this investigation.

## Authoritative references

- CreateFileW sharing and DELETE access: https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew
- IFileOperation.DeleteItem signature and queue semantics: https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperation-deleteitem
- PreDeleteItem timing and cancellation: https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperationprogresssink-predeleteitem
- Explicit recycle flag: https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperation-setoperationflags
- Actual per-item outcome, including recycled destination: https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperationprogresssink-postdeleteitem

- MS-FSA share accounting: https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-fsa/8c0e3f4f-0729-49f4-a14d-7f7add593819
