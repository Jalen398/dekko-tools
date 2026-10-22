# Development record

## 2026-10-22: Security workspace

Approved spec and implementation plan are on feature/security-defender, stacked on feature/messenger-sender. Implemented bounded Defender status reads, a persistent native Security page, Windows Security handoff, and a tested single-use scan/evidence contract. Direct production scan launching remains disabled under the approved fallback because live Windows event mapping/correlation has not been validated. No live antivirus scan or remediation action was performed.

Local full suite: 344 passed, 52 platform skips; Ruff clean. Compact UI rendered and inspected; Windows status/harmless process fixtures and packaged checks await CI. No claim of native direct scan acceptance. The existing Actions artifact quota remains independent of source implementation.

## 2026-10-05: core dashboard milestone

Canonical GitHub repository: Jalen398/dekko-tools. Branch: feature/core-dashboard.

Completed: settings, suite/module navigation, telemetry, bounded task manager, QML dashboard, network display, appearance controls. Initial backend milestone: nine tests passed. UI milestone: ten tests passed before review. Screenshot rendered using Qt's offscreen software backend with real development-machine readings.

Remaining: safe file services, Defender integration, network probes/history, startup controls, Windows build/runtime verification and release packaging. Roadmap pages deliberately have no operational actions.

Ruling: requirements files pin the locally installed/tested dependency versions because online lock resolution timed out. No fabricated uv.lock is checked in. Windows CI must establish wheel availability and compatibility.

Ruling: current-user system font Segoe UI is used in the native build until Roboto can be bundled with its verified license. Figma remains the design reference.

Ruling: local Git is a development snapshot. The GitHub connector creates atomic commits with the canonical remote parent; direct authenticated clone was unavailable. Local and remote commit hashes therefore differ. Before further work, read the GitHub branch and never overwrite unknown remote changes.

Navigation, telemetry and task tests cover core behavior. No Windows-only functionality has been marked verified from Linux.

## Review corrections

- Adapter enumeration failure preserves CPU, memory, disk and network readings; unavailable adapter data is cleared.
- The read-only task pool uses one persistent daemon worker and a two-task admission limit. This preserves sampler thread affinity and allows process exit even if an OS read hangs. File mutations must use a separate completion-safe lifecycle.
- The initial window fits available desktop geometry; narrow windows have a scrollable compact sidebar.
- CI exposed a missing Linux EGL runtime and Windows native-control customization warnings. Linux CI installs the runtime libraries; QML explicitly imports the customizable Basic style (https://doc.qt.io/qt-6/qtquickcontrols-styles.html).
- Local regression suite: 13 tests passed, including subprocess shutdown with a blocked read, partial telemetry failure and small-window geometry. Ruff passed. Remote CI is being rerun after these changes.

Follow-up polish: suite-tab arrow navigation should stay within the tab bar; settings drafts should persist across page changes; corrupt configuration should not generate repeated recovery copies. Windows interactive scaling, keyboard/screen-reader navigation and packaged launch remain unverified.

## 2026-10-06: file-scanning design and implementation plan

The user approved the shared-scanning/Large Files design. The implementation plan is saved on `feature/file-scanning`, stacked on the core dashboard branch. The user approved native execution with one independent whole-branch review on 2026-10-06.

Editable Figma Large Files frame: https://www.figma.com/design/flOR3IUImnB9uQyMWTslIl?node-id=9-23 . Main layout inspected; no raster UI layers. State examples: node 11:144. Starter MCP quota blocked the final state-board background/action polish and active sidebar text correction. See the plan for exact remaining work.

No production scanner code was added in this planning milestone. Existing core CI evidence remains commit `70ee88cfa9b40ff609972b6a7aac3ff44e8f9365`: GitHub Actions run 37333149086 passed on Windows and Ubuntu. Interactive Windows validation and executable packaging remain pending.

## 2026-10-09: Large Files workspace

Tasks 1–4 are committed on `feature/file-scanning`; draft PR #2 targets `feature/core-dashboard`. Main remains unchanged. Shared services now validate paths and filters, walk metadata iteratively, skip unsafe locations, report partial outcomes, and sort matching files numerically. The scan worker has independent cancellation and bounded delivery; telemetry continues separately. QML provides a native folder picker, persistent filter drafts, virtualized results, full-path details and revalidated Open folder. No deletion action exists.

Local verification before review: 61 passed, 2 Windows-only tests skipped; Ruff and whitespace checks passed. Populated Qt renders inspected at 1400×940 and 680×360; the page scrolls vertically at small sizes and long paths wrap in details. Fixtures were temporary sparse files, not user data. Windows/Ubuntu CI and final review evidence will be recorded below.

Ruling: use a lazy policy factory in the worker rather than discovering Windows folders on the UI thread; this keeps slow OS calls off the event loop. Its interface still accepts an already-built policy for service tests.

Ruling: related plan test cases are combined into behavior-focused tests (navigation plus narrow layout, full-path selection plus structured/revalidated opening); all scenarios are checked without duplicating fixtures.

### Independent review and corrections

The fresh whole-branch review found two important issues and no critical issue. Both were reproduced with failing regressions, fixed, and followed by a green full suite (64 passed, 2 Windows-only skipped on Linux):

- Recheck the selected root and current directory identities after opening enumeration and after child metadata reads. Observed directory replacement becomes a classified skip, including replacement just before enumeration or during child inspection. These metadata checks are not an atomic filesystem snapshot and never authorize deletion.
- Frozen builds protect the executable installation directory as well as the Python package/config/log directories. A simulated PyInstaller layout verifies protection for the executable and sibling dependencies.

Windows CI run 37944163603 exposed a test-only forward-slash/backslash comparison mismatch in QUrl output. The assertion now compares native Path objects. That run otherwise passed 61 tests, including real Windows known-folder and junction tests, with one non-Windows-only test skipped. Ubuntu passed. Corrected-head validation is linked from draft PR #2.

Deferred minor: selected-file details round MiB/GiB instead of also displaying the exact integer byte count. Services retain exact bytes; totals and sorting use integers. The existing typography and Figma quota-blocked polish remain follow-ups.

Review rulings: provider-backed cloud hydration, native Explorer interaction and clean-machine executable launch require interactive Windows fixtures; no claim of verification is made. DOS-device/SUBST aliases are not verified by this lexical policy. This read-only preview is not deletion authority; alias mapping and provider behavior remain release validation gates. Cost if these assumptions fail: unexpected metadata may be listed or an Explorer operation may fail, never deletion by this build. Concurrent documentation edits were checked separately from the review's code range.

Final automated evidence: [run 37944896574](https://github.com/Jalen398/dekko-tools/actions/runs/37944896574) passed Windows and Ubuntu tests and Ruff at commit `2157f491f7d0a48a88786d48408bbe763a115a0f`. This includes the directory-replacement and bundled-install regression fixes. Interactive checks above remain pending. Subsequent evidence-only documentation commits do not change the tested runtime or tests.

## 2026-10-10: Duplicate Finder backend checkpoint

The user approved the specification, implementation plan and native execution. Tasks 1–4 are committed to `feature/duplicate-finder`, stacked on `feature/file-scanning` in [draft PR #3](https://github.com/Jalen398/dekko-tools/pull/3). Main is unchanged.

Implemented: immutable duplicate records, whole-GiB production budget validation, chunked read accounting, a guarded Windows content reader, size/SHA-256/byte equality grouping, hard-link deduplication, explicit cancellation/limit/skip outcomes, and application-wide file-scan ownership. Large Files now shares the coordinator while telemetry remains independent. Rejected scans preserve earlier results. Scan paths, digests and content stay in memory; fixtures own their temporary files.

Automated evidence at code commit `62d76fcd19e69fbaa093809820fde68d18ecf456`: [run 38018680146](https://github.com/Jalen398/dekko-tools/actions/runs/38018680146) passed Windows (127 passed, 2 non-Windows-only skips), Ubuntu (122 passed, 7 platform skips) and Ruff on both. Native Windows cases exercised real handle reads/identities, writer conflicts, junctions, protected SUBST aliases and handle closure. An earlier CI failure came from simulated Windows paths in the test adapter; a portable regression and adapter correction resolved it.

Ruling: retain ancestor metadata handles for each content unit, bounded to 256 ancestors, to prevent rename/replacement between validation and reading. Cost: additional temporary handles and conservative skips for unusual ancestry.

Ruling: related missing/same-size/growing representative cases share a parameterized regression. Cost if coverage differs: an untested mutation timing; independent review checks the safety boundary.

Task 5 remains blocked: Figma returned `You've reached the Figma MCP tool call limit on the Starter plan` again on 2026-10-10. No Duplicate Finder design frame or QML page is claimed. The existing Dashboard and suite tabs remain intact. The backend is reviewed as a checkpoint; the full UI milestone remains incomplete. No new approval is required to resume the approved plan once design access is available.

### Independent backend review and corrections

The fresh review found three Important findings and no Critical or Minor findings. Each was reproduced with a failing regression and fixed:

- Retain each completed digest bucket immediately, so a later same-size bucket cannot discard verified groups on budget exhaustion or cancellation.
- Capture the selected root identity before enumeration and require it in the guarded reader. Replacing the root while retaining a candidate file's identity now prevents content reads. A native Windows replacement fixture complements the adapter regression.
- Prepare required canonical protection before enumeration. Unavailable protection raises a dedicated fatal error and routes to the coordinator's error signal, rather than returning completed-with-skips.

Local post-fix verification: 127 passed, 8 platform skips; Ruff and whitespace checks passed. Corrected code commit: `88d2dadad3f4f2a24afc3a7e9c4eda1b01fed0e2`; its verified Windows/Ubuntu CI evidence appears below.

Review rulings: the content-reader protocol now requires `prepare(root, root_identity)`; custom readers must implement it. Grouped selection/navigation remain unassessed because the UI is blocked and absent. Provider hydration, Explorer interaction and clean-machine packaging remain acceptance gates; normal-user release compatibility is not yet assured. An exhausted budget can conservatively prevent a required EOF probe, yielding fewer groups at the exact boundary; the result remains explicitly incomplete. No minor review findings were deferred in this checkpoint.

The dedicated existing feature checkout was reused, with main unchanged; the cost is no second independent checkout. The plan workspace is retained for resumption because Tasks 5–6 are not fully complete. The completed backend has been independently reviewed; the later grouped UI still needs its own implementation and acceptance checks.

Final corrected automated evidence: [run 38018979035](https://github.com/Jalen398/dekko-tools/actions/runs/38018979035) passed Windows and Ubuntu tests and Ruff at code commit `88d2dadad3f4f2a24afc3a7e9c4eda1b01fed0e2`. Windows: 133 passed, 2 non-Windows-only skips. Ubuntu: 127 passed, 8 platform skips. This includes all three review corrections and the real Windows root-replacement fixture. Subsequent documentation-only commits do not change the tested code.

## 2026-10-10: Duplicate Finder desktop workspace

After requesting continuation, the user explained they cannot purchase additional Figma access. The next screen was implemented from the existing approved JARVIS design; editable Figma synchronization is deferred. The quota was not bypassed and no new Figma frame is claimed.

The Duplicate Finder page now has a folder picker, size/type/subfolder/read-budget controls, explicit scan/cancel actions, phase and byte counters, expandable verified groups, stable-key inspection, exact selected byte counts, and revalidated Open folder. Both file pages identify the active scan owner and offer navigation to it. Drafts/results/selection survive suite navigation; changing a filter does not relabel the previous snapshot. No removal is enabled.

Local verification: 140 tests passed, 8 platform skips; Ruff and whitespace checks passed. Native Qt renders were inspected at 1400×940 and 680×360, including populated, empty, incomplete and scrolled selected-detail states. The visual fixtures were illustrative only; production starts empty. QML tests cover group expansion, selection after unrelated row shifts, keyboard movement, navigation persistence, narrow scrolling, real temporary fixture scanning, and changed-file folder validation.

The fresh UI review found no Critical or Important issue. Two Minor findings are deferred: selected details do not repeat the modified date and human-readable size from rows/group headers; elapsed time is not yet displayed. Exact bytes, scan phases and partial outcomes remain available. Windows CI first exposed a test-only QUrl/native path separator comparison; the assertion now compares Path objects.

Review decisions: new Figma synchronization remains deferred for cost reasons; native-render review was performed by the author while the reviewer inspected QML/tests. Backend internals retain their previous independent review and regression evidence. Interactive Explorer/cloud-provider/high-DPI/clean-machine packaging remain acceptance gates; maximum-scale latency has not been benchmarked at 100,000 entries. These limits are not presented as verified. Main remains unchanged and draft PR #3 contains the current project.

Verified UI milestone: [CI run 38038572445](https://github.com/Jalen398/dekko-tools/actions/runs/38038572445) passed Windows and Ubuntu tests and Ruff at code commit `304ecbc523a6787867907830dc5210241ad55ddc`. Windows: 146 passed, 2 platform skips. Ubuntu: 140 passed, 8 platform skips. Subsequent documentation commits do not change the tested code. Native Explorer interaction, provider hydration, high-DPI and clean-machine packaging remain pending.

## 2026-10-10: display polish and Windows packaging validation

Continued the approved Duplicate Finder requirements: selected-copy details now repeat the modified date and readable size beside exact bytes, and running/terminal summaries show elapsed time. Both previous UI review minors were reproduced with failing tests and corrected. Local verification: 142 passed, 8 platform skips; Ruff and whitespace checks passed. A damaged local Ruff binary was reinstalled at the same pinned version; no dependency version changed.

The existing Windows preview workflow now runs for relevant pull-request changes as well as manual dispatch. It runs the full test suite, builds the windowed PyInstaller folder bundle, checks that the executable stays running for ten seconds under Qt's offscreen/software backend, and uploads the complete folder as a 14-day artifact. This is an automated startup check, not a claim of clean-machine or interactive Explorer/high-DPI validation. Main is unchanged; artifacts are development previews, not signed releases.

Verified packaging milestone at code commit `49bedd3aa0e69b2ca8117f9abaf22e46a8ad4adc`: [test run 38041357054](https://github.com/Jalen398/dekko-tools/actions/runs/38041357054) passed Windows (148 passed, 2 skips), Ubuntu (142 passed, 8 skips), and Ruff on both. [Build run 38041357108](https://github.com/Jalen398/dekko-tools/actions/runs/38041357108) passed its Windows tests, PyInstaller build, ten-second offscreen executable startup check, and artifact upload. [Preview artifact 11666211514](https://github.com/Jalen398/dekko-tools/actions/runs/38041357108/artifacts/11666211514) is 265,885,481 bytes and expires October 24, 2026. Clean-machine launch and interactive acceptance remain pending; subsequent documentation-only commits do not change the tested code.

## 2026-10-10: responsive window and startup identity

User approved a bounded update: screen-fit sizing, compact laptop layout, cyan D/ring executable icon, and a brief skippable intro. The supplied image is a visual reference; the new repository-native SVG artwork is original and the supplied JPEG is not bundled.

Reproduced the window sizing defect: an 800-logical-pixel available screen received an 800-pixel client height, leaving no allowance for native window decoration. Initial dimensions now reserve 48 horizontal and 64 vertical logical pixels; Qt retains native DPI handling. Header/sidebar/dashboard spacing and metric cards adapt to compact windows. No global forced DPI override is added.

The startup overlay closes after 1.8 seconds, supports Escape and Enter workspace, and is omitted with reduced motion. A seven-resolution ICO generated from SVG is used by Qt and embedded by PyInstaller. `packaging/build_icon.py` rebuilds it using the existing Qt dependency.

Local validation: 146 passed, 8 platform skips; seven UI tests also pass with QT_SCALE_FACTOR=1.5 and 2. Native Qt renders inspected at 1100×650. Windows CI and packaging results will be recorded after publishing. Interactive validation on the user's monitor remains necessary to confirm their particular overscaling report. Storage Cleaner scan-and-preview is the next functional milestone; no removal or Defender changes are included here.

Verified branded preview at code commit `dff4cf0b64bb7b7f33737deae3cf5e9a7433a7da`: [CI run 38061617498](https://github.com/Jalen398/dekko-tools/actions/runs/38061617498) passed Windows (152 passed, 2 skips), Ubuntu (146 passed, 8 skips), and Ruff on both. [Build run 38061617496](https://github.com/Jalen398/dekko-tools/actions/runs/38061617496) passed Windows tests, icon-enabled PyInstaller packaging and offscreen executable startup. [Artifact 11673850930](https://github.com/Jalen398/dekko-tools/actions/runs/38061617496/artifacts/11673850930) contains the updated preview (265,967,696 bytes; expires October 24, 2026). Native Explorer icon-cache behavior, mixed-monitor scaling and clean-PC launch still require interactive validation. Subsequent documentation-only commits do not change tested code.

The next Storage Cleaner written design is in `docs/superpowers/specs/2026-10-10-storage-cleaner-design.md`, proposed for review before implementation planning. It keeps a dedicated allowlisted policy separate from general AppData protection.

## 2026-10-11: Storage Cleaner scope expanded

The user requested scanning accessible drives broadly, largest-first folder totals, selecting folders for cleanup, and double-click browsing to exclude contents. The new written storage-explorer design supersedes the category-only proposal. It separates metadata inventory, snapshot-bound selection/review and a later recoverable mutation contract; parent selection never authorizes recursive directory deletion. Existing AppData protection for other tools remains intact. Written design is pending user review under the requested Superpowers architectural workflow; no storage explorer runtime or deletion feature is claimed.

The user approved the drive-wide storage-explorer written design. A six-task implementation plan is now recorded in `docs/superpowers/plans/2026-10-11-storage-explorer.md`: discovery/policy, bounded folder tree, nested selection, Qt bridge, browsing/review UI, and Windows verification. Plan review and execution-method selection remain the next Superpowers gate; no runtime changes are claimed.

## 2026-10-11: Storage Explorer and Apps preview implementation

Both written designs and plans were approved for native execution with one independent review. Storage Cleaner now has Files & Folders and Apps views. The folder explorer scans bounded metadata trees, sorts roots/children largest first, supports double-click/Enter navigation and nested exclusions, and updates exact preview rows after selection changes. Folder deletion remains disabled.

The Apps view discovers desktop registrations and current-user main Store packages, sorts known estimated sizes largest first, searches names/publishers, and shows version/scope/source/registration identity in details and fresh confirmation. Removal is a confirmed Windows installed-apps handoff, followed by explicit verification. Historical usage currently displays Unknown; direct MSI execution, app-specific icons and observed free-space measurement remain deferred.

Independent review found three Important defects: stale exact-review rows, unsorted roots and indistinguishable same-name installations. Each was reproduced with a failing regression test and fixed. A cancellation-during-revalidation race was also reproduced and fixed before review. No Critical finding was reported. The reviewer exercised actual QML double-click/checkbox interactions.

Verified code commit `b71622d8b6ad01234be5dbfb740d7e24f831ca81`: [CI run 38131941750](https://github.com/Jalen398/dekko-tools/actions/runs/38131941750) passed Windows (202 passed, 2 skips) and Ubuntu (194 passed, 10 skips), plus Ruff on both. Local UI checks passed with scale factors 1.5 and 2; the 100,000-node selection fixture advanced a Qt heartbeat and produced the expected 99,999-file selection. These are automated tests, not native interactive acceptance. The Windows build run is 38131941785; its final artifact evidence is recorded separately after success.

The first GitHub CI run exposed five earlier local dependency files that had not been uploaded. The corrected code commit includes them. A usage-limit failure temporarily blocked the branch update; publishing resumed after the user requested continuation, without bypassing approval checks. Main is unchanged; [draft PR #5](https://github.com/Jalen398/dekko-tools/pull/5) contains the milestone.

Implementation decisions: reuse the existing dedicated checkout; maintain a manual execution ledger because packaged helper scripts were unavailable; display Unknown for unvalidated history; use Windows Settings rather than unvalidated direct MSI launch; use generic icons until safe native extraction is verified; disable navigation during large projections instead of coalescing requests; and persist only a generic unfinished-flow marker, whose acknowledgement is user-attested. The confirmation service is stateful to enforce one-use tokens across validation and launch. These choices trade convenience/coverage for clear behavior and bounded operations. Interactive native discovery accuracy, Settings handoff/removal and clean-PC launch remain pending.

Verified Windows build: [run 38131941785](https://github.com/Jalen398/dekko-tools/actions/runs/38131941785) passed tests, PyInstaller packaging, ten-second offscreen startup and artifact upload for code `b71622d8b6ad01234be5dbfb740d7e24f831ca81`. [Preview artifact 11698664467](https://github.com/Jalen398/dekko-tools/actions/runs/38131941785/artifacts/11698664467) is 266,039,521 bytes and expires October 25, 2026. Extract the full ZIP and keep `_internal` alongside `DekkoTools.exe`. Clean-PC and interactive uninstall acceptance remain pending. Subsequent documentation-only commits do not change this tested code.
