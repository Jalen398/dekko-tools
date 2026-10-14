# Independent final review — managed recovery

Review date: 2026-10-13. This completes the single required final review interrupted by the session restart; it is not a second review cycle.

Scope: baseline `4dc6efd` through supplied HEAD `4412581`, approved design and implementation plan, execution ledger, and current implementations of the native adapter/root, journal/service, worker, admission, bridge and QML integration. Production files were not edited by this reviewer. The implementer was concurrently fixing the previously reported journal provenance issue, confirmation button layout, and generated fixture short-path issue. Subsequent working-tree fixes are identified separately from findings against the reviewed version.

## Assessment

No Critical destructive-targeting defect was found. Important issues must be resolved and the remaining required native/package evidence supplied before describing the feature as complete. The architecture has useful fail-closed boundaries: mutations use held handles; generated payload names are validated; journal begin checks complete stored-record equality; uncertain outcomes stop the batch; the native worker owns journal/native lifetime; and coordinator blockers are owner-scoped independently of reservations.

## Important findings

### I1. Uncertain transitions lose operation provenance, preventing successful Restore reconciliation

Location: `services/recovery_service.py`, execute exception handling and reconcile; `services/recovery_journal.py`, stored record schema/finish.

After a successful Restore, a transient result-commit failure can be followed by a successful `finish(..., 'uncertain')`. The record then loses its `preparing-restore` state. Reconcile recognizes an exact original with absent payload only for `preparing-move`/`preparing-restore`, so the entry remains uncertain permanently, blocking subsequent mutation even though the original is safely restored. A transient observation failure during reconciliation similarly overwrites a preparing intent. Purge must not be solved by treating every uncertain original-only record as restored.

Required correction: retain durable action provenance independently of display state and use it in read-only reconciliation. Required regressions: one-shot restored-result commit failure followed by successful uncertain write/reopen; preparing-restore observation failure followed by a later exact original observation; uncertain purge with original-only presence must remain uncertain.

Status during review: implementer acknowledged and added durable pending action plus those regressions. The current targeted suite passed (see evidence below). This report preserves the original finding rather than declaring an additional review gate.

### I2. Profile ancestor reparses are not checked by root discovery

Location: `safety/recovery_root.py:151-171`, especially the leaf-only profile open at 162 and LocalAppData-only ancestor walk at 167.

`FILE_FLAG_OPEN_REPARSE_POINT` checks the opened final component; it does not reject junctions traversed in preceding components. `open_recovery_root` opens the profile leaf and compares volume identity, but walks only LocalAppData ancestry. When LocalAppData is separately redirected to a normal path on the same volume, a profile path containing a junction in an ancestor can therefore pass. This violates the explicit Review Focus requirement to reject a reparse profile path. The initial profile/LocalAppData leaf handles also close before registration.

Reproduction executed during review: a deterministic SecurityApi fake marked `profile.parent` as a reparse that raises if opened, returned the same volume for both leaf handles, and supplied a normal separate LocalAppData path. The actual `open_recovery_root` returned `ACCEPTED`; `profile.parent in opened` was `False`. This is a control-flow reproduction, not Windows-native junction evidence.

Required correction: validate and retain guards for both profile and LocalAppData ancestor chains through volume validation/root registration. Add a deterministic test for the bypass and a generated native junction fixture where possible, plus explicit different-volume rejection. Existing native root tests exercise `register_recovery_root`, not the profile discovery path.

Status during review: implementer accepted this finding and started a targeted regression/fix.

### I3. The UI discards individual outcomes and skipped-item reasons

Location: `bridge/recovery.py:238-260`; `ui/pages/Recovery.qml`; `ui/pages/RecoveryConfirmation.qml`.

Preparation displays only an unavailable count and builds confirmation rows solely from eligible entries. Completion reduces `RecoveryOutcome` objects to status counts, then discards them. The Recovery model contains journal entries only. Consequently, an original skipped during preparation, failed before journal begin, or not started after cancellation has no individual path/status/reason row the user can inspect. A mixed batch can show “1 moved, 1 failed” without identifying the failed original. The same flow does not retain a clear final logical-bytes-deleted total (the transient progress signal is coalesced and its final value may be discarded by terminal delivery).

This falls short of the approved per-item results, preparation skip-reason list, and logical-deleted-byte reporting. It matters for understanding partial results and deciding what to do next.

Required correction: retain an immutable batch-result model with original display locations, status, reason and logical-byte result, including non-journaled skipped/failed/not-started items; expose it in the QML and show a final logical-byte deletion total. Regressions should exercise mixed success/failure/cancellation and skipped preparation, ensuring every frozen item remains individually visible and a fast purge displays the final bytes even if no progress tick fires.

Status during review: implementer accepted this finding and started targeted tests/implementation.

### I4. Required purge interruption and package lifetime cases are not yet evidenced

This is a verification gap, not an observed wrong-target deletion.

`tests/native/test_recovery_crash.py` covers move before intent, after intent, after native rename and after result. `tests/native/test_recovery_purge.py` covers happy-path purge, acknowledgment, extra links and replacement, but does not test a separate compatible reader delaying deletion completion or process interruption after disposition. `recovery_fixture_check.py` cancels before the first item; it does not exercise partial cancellation or the worker shutdown path. The existing responsive-close test blocks a generic worker function, not the after-disposition/before-result-delivery boundary singled out by Review Focus.

Before closing Tasks 5/6, add and run generated Windows fixtures for delayed completion, interrupted purge (missing payload remains uncertain, never replayed), and close after disposition/before result delivery with record retention and worker settlement. Exercise partial cancellation and shutdown in the packaged application, or explicitly record these as unvalidated limits rather than claiming all package acceptance cases passed. A Linux skip is not native evidence.

## Minor findings / delivery notes

- Recovery help currently explains storage use and supported volumes but omits that original locations persist locally in the protected journal and that manually deleting Recovery/app data destroys recoverability. Add the approved concise help copy before delivery.
- Unsupported-volume files remain ordinary eligible inventory rows and receive the generic preparation skip text. Give them the approved explicit unsupported-drive explanation, so users can distinguish the product limit from changed/locked/protected files.
- The confirmation button clipping/syntax issue and temporary fixture 8.3-path normalization were already under implementer correction when this resumed review started; no duplicate finding was raised.
- The worker sets `_active = False` after emitting its terminal signal. Current Qt queued delivery and the immediate-next-operation test pass, but clearing worker admission before terminal publication would make that ordering guarantee explicit if the worker is later connected with different delivery semantics. No reproduced failure; not a release blocker from this review.
- `docs/windows-managed-recovery-validation.md` was not present when inspected and README/Windows validation did not yet describe Recovery. Complete the planned delivery evidence with exact commits and actual counts; do not imply that the earlier native gate included later UI/root/service changes.

## Review Focus coverage

| Focus | Assessment |
| --- | --- |
| Redirected profile volume/reparse | Direct volume comparison exists; profile ancestor reparse gap I2 reproduced. Native discovery-path coverage missing. |
| Stale stored selection after refresh/acknowledgment | Journal `begin` compares full immutable entry and revision; held stored handle rechecks exact stamp. Existing stale-revision and native replacement tests cover the key rejection paths. No additional wrong-payload finding. |
| Disk full after native before commit | Durable pre-native intent exists. Persistent write failure leaves preparing record. Transient failure exposed provenance bug I1; implementer regressions now pass locally. |
| Another instance plus uninstall notice | Root/user keyed lifetime mutex and owner-scoped mutation blockers separate from active reservations. Existing mutex process and other-owner blocker tests match design. No ownership collision found. |
| Close during confirmation/after purge before delivery | Non-daemon worker, cancellation, deferred exit and reservation retention are present. Specific purge boundary and packaged shutdown evidence remains I4. |

## Verification performed / evidence limits

- Read the approved spec, plan and ledger and inspected the full relevant source paths above and their native/unit/Qt tests.
- Ran the deterministic root-discovery reproduction described under I2 with generated scratch paths and fake native calls; observed `root result: ACCEPTED` and `profile reparse ancestor checked: False`.
- Ran `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software /workspace/scratch/4fd7bbf8266b/dekko-env/bin/python -m pytest tests/test_recovery_service.py tests/test_recovery_bridge.py tests/test_recovery_worker.py tests/test_file_scan_coordinator.py -q`: **39 passed in 1.08s** on the current working tree, including the implementer's provenance regressions. No production file was changed by the reviewer.
- Supplied previous evidence: native gate `48c5c8f`, Windows 272 passed / 2 skipped; integration `f989a0d`, Windows 282 passed / 2 skipped / 1 failed (generated smoke fixture short alias); local HEAD evidence 240 passed / 45 skipped and Ruff clean. These were supplied by the coordinating agent, not independently rerun here.
- This environment is Linux. No new Windows-native result or packaged Windows run is claimed by this review. Full-suite, Ruff, rendered UI and package reruns after fixes remain the implementer's completion work under the existing plan.

## Implementation disposition

All four Important findings were accepted. Action provenance, both known-folder ancestor chains, individual result rows and final logical deleted bytes have covering regressions. Windows delayed-reader purge, interrupted purge and generated partial-cancel/close-during-disposition fixtures pass in code `13a0cce4c687886027f4a53f4a437e30a8584df4`. Packaging evidence and deferred minors are documented in [managed recovery validation](../windows-managed-recovery-validation.md). No additional independent re-review was performed; the implementer verified the single fix pass with failing regressions, corrected behavior and the full suite.
