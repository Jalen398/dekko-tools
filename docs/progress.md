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

The user approved the shared-scanning/Large Files design. The implementation plan is saved on `feature/file-scanning`, stacked on the core dashboard branch. Native execution with one independent whole-branch review is recommended; plan review/execution selection remains pending under the requested Superpowers workflow.

Editable Figma Large Files frame: https://www.figma.com/design/flOR3IUImnB9uQyMWTslIl?node-id=9-23 . Main layout inspected; no raster UI layers. State examples: node 11:144. Starter MCP quota blocked the final state-board background/action polish and active sidebar text correction. See the plan for exact remaining work.

No production scanner code was added in this planning milestone. Existing core CI evidence remains commit `70ee88cfa9b40ff609972b6a7aac3ff44e8f9365`: GitHub Actions run 37333149086 passed on Windows and Ubuntu. Interactive Windows validation and executable packaging remain pending.
