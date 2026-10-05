## 8. Core Dashboard Implementation Plan

> For agentic workers: use superpowers:executing-plans to implement this plan task by task. Apply test-driven-development, systematic-debugging when a defect occurs, and verification-before-completion. Keep the subsequent file-tools, Defender, network, and packaging milestones in separate focused implementation plans.

**Goal:** Deliver a working Windows shell with live dashboard, settings persistence, module registry, and safe background task infrastructure.

**Architecture:** QML presentation binds to Python QObject bridges. TaskManager dispatches service work without UI mutation from workers. Typed snapshots carry real telemetry and capability state.

**Tech stack:** Python 3.12, PySide6/Qt Quick, psutil, platformdirs, pytest, pytest-qt, Ruff.

**Spec:** Sections 1–7 of this document; move to the canonical spec path on repository bootstrap.

**Global constraints:** no synthetic production readings; no file deletion in the core milestone; three suite tabs with Messenger/Minecraft placeholders only; no Messenger implementation; no secrets in Git; nonblocking UI; reduced-motion support; normal-user execution.

**Review focus:** telemetry counter resets, stale task completion, closing during work, corrupt configuration, and small/high-DPI Windows displays.

### Task 1: Installable project and configuration

Files: `pyproject.toml`, `uv.lock`, `.gitignore`, `README.md`, `src/dekko_tools/core/config.py`, `core/logging_setup.py`, `tests/unit/test_config.py`, `.github/workflows/ci.yml`.

Interfaces: frozen `AppSettings(schema_version, reduced_motion, theme, exclusions, default_roots, log_level, startup_enabled)`; `load_settings(path: Path) -> AppSettings`; `save_settings(path: Path, settings: AppSettings) -> None`.

- [ ] Write tests: absent configuration yields safe defaults with startup disabled; save/load roundtrip retains exclusions; corrupt JSON is preserved and reported; interrupted replacement leaves a valid prior file.
- [ ] Run `pytest tests/unit/test_config.py -v` and confirm failures reflect missing behavior.
- [ ] Implement versioned configuration and atomic writes; configure rotating redacted logs in the application-data directory.
- [ ] Run the configuration tests and `ruff check .`; require successful exit codes.
- [ ] Commit and push `chore: bootstrap package and persistent configuration`.

### Task 2: Suite registry, navigation and background task ownership

Files: `core/models.py`, `core/registry.py`, `core/navigation.py`, `core/tasks.py`, `suites/pc_tools/suite.py`, `suites/messenger/suite.py`, `suites/minecraft/suite.py`, `tests/unit/test_registry.py`, `tests/unit/test_navigation.py`, `tests/ui/test_tasks.py`.

Interfaces: `ModuleSpec(id, title, page_url, capabilities)`; `SuiteSpec(id, title, workspace_url, status, modules)`; `SuiteRegistry.register(spec)` and `.suites()`; `NavigationController.select_suite(suite_id)` and `.select_module(module_id)`; `TaskManager.submit(suite_id, module_id, name, operation) -> str`; `.cancel(task_id)`; signals `progress(task_id, payload)`, `finished(task_id, result)`, and `failed(task_id, message)`. Operations receive a cancellation event and progress callback.

- [ ] Test duplicate suite IDs fail; duplicate module IDs within a suite fail; registry order is stable; the same module identifier may exist in different suites.
- [ ] Test PC Tools > Network, switch to Messenger, then return to PC Tools: Network must still be selected. Test unknown suite/module IDs are rejected and removed suites restore to the PC dashboard.
- [ ] Test a PC scan completing while Messenger is selected updates only PC task state and remains visible on returning to PC Tools.
- [ ] Test worker exceptions reach the error signal, cancel stops progress, and late results cannot update a newer task generation.
- [ ] Run these tests red; implement bounded workers with a two-task limit, queued Qt signals, and cooperative shutdown.
- [ ] Test closing during active work without a destroyed-running-thread warning; verify the event loop remains responsive.
- [ ] Commit and push `feat: add module registry and cancellable task manager`.

### Task 3: Real telemetry service

Files: `services/telemetry.py`, `bridge/dashboard.py`, `tests/unit/test_telemetry.py`.

Interfaces: `TelemetrySnapshot(cpu_percent, memory_used, memory_total, disk_used, disk_total, upload_bps, download_bps, sampled_at, error)`; `TelemetryService.sample() -> TelemetrySnapshot`. `DashboardBridge` exposes snapshots and availability through notify signals.

- [ ] Test initial network speed is unavailable, 1000 bytes over two seconds produces 500 B/s, counter reset does not create negative speed, and zero elapsed time cannot divide by zero.
- [ ] Test inaccessible disk readings become unavailable while CPU/RAM still update.
- [ ] Run tests red, implement injected monotonic clock and psutil adapter, then run tests green.
- [ ] Commit and push `feat: add real system telemetry with safe rate calculation`.

### Task 4: QML shell and live dashboard

Files: `app.py`, `__main__.py`, `ui/Main.qml`, `ui/Theme.qml`, `ui/SuiteHost.qml`, `ui/components/SuiteTabs.qml`, `ui/pages/ComingSoon.qml`, `ui/components/MetricCard.qml`, `StatusChip.qml`, `Sparkline.qml`, `Sidebar.qml`, `CommandBar.qml`, `ui/pages/Dashboard.qml`, `Settings.qml`, `tests/ui/test_shell.py`.

Consumes: registry, settings, task manager and dashboard bridge from Tasks 1–3. Produces the launchable `dekko-tools` GUI entry point.

- [ ] Write UI tests asserting the QML root loads, dashboard starts in an unavailable/connecting state, and module selection updates the current page. Test three suite tabs, PC-only sidebar visibility, independent placeholder workspaces, keyboard suite navigation, and retained PC page state.
- [ ] Run tests red; implement the Figma layout with working keyboard navigation, visible focus, Ctrl+K module search, real metric bindings, and reduced-motion support.
- [ ] Treat unfinished modules as explicitly unavailable with no active misleading action buttons. Implement Settings controls only for supported core preferences.
- [ ] Run `pytest tests/ui -v` using offscreen/software rendering where needed; capture and inspect a dashboard render.
- [ ] Verify 1366 x 768 and 150%/200% scaling on Windows; verify a busy background task does not block navigation.
- [ ] Commit and push `feat: deliver live control-center dashboard`.

### Task 5: Verification and handoff to core modules

Files: `docs/windows-validation.md`, `README.md`, `.github/workflows/ci.yml`, design references and progress documentation.

- [ ] Run `pytest -q` and `ruff check .`; check QML warnings and dependency-lock reproducibility.
- [ ] Document which checks actually ran on Windows and which remain pending. Do not mark Defender, deletion, or executable packaging verified from Linux.
- [ ] Review the diff for secrets, accidental data files, unimplemented enabled actions and synthetic readings.
- [ ] Push the branch and merge only after required checks pass. Record commit identifiers and a working run command in the README.
- [ ] Start the next focused plan for shared filesystem enumeration, protected-path handling, recycle preview and confirmation before implementing any cleaner or duplicate deletion.

