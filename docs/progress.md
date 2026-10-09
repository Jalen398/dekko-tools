# Development record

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
