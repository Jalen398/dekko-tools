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
