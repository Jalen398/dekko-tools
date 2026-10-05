# Development record

## 2026-10-05: core dashboard milestone

Canonical GitHub repository: Jalen398/dekko-tools. Branch: feature/core-dashboard.

Completed: settings, suite/module navigation, telemetry, bounded task manager, QML dashboard, network display, appearance controls. Initial backend milestone: nine tests passed. UI milestone: ten tests passed before review. Screenshot rendered using Qt's offscreen software backend with real development-machine readings.

Remaining: safe file services, Defender integration, network probes/history, startup controls, Windows build/runtime verification and release packaging. Roadmap pages deliberately have no operational actions.

Ruling: requirements files pin the locally installed/tested dependency versions because online lock resolution timed out. No fabricated uv.lock is checked in. Windows CI must establish wheel availability and compatibility.

Ruling: current-user system font Segoe UI is used in the native build until Roboto can be bundled with its verified license. Figma remains the design reference.

Ruling: local Git is a development snapshot. The GitHub connector creates atomic commits with the canonical remote parent; direct authenticated clone was unavailable. Local and remote commit hashes therefore differ. Before further work, read the GitHub branch and never overwrite unknown remote changes.

Navigation, telemetry and task tests cover core behavior. No Windows-only functionality has been marked verified from Linux.
