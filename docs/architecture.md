# Dekko Tools: architecture and development plan

Date: 2026-10-05

Status: repository created; initial documentation committed before implementation.

Figma: https://www.figma.com/design/flOR3IUImnB9uQyMWTslIl?node-id=2-43

Canonical repository: `Jalen398/dekko-tools` (private initially).
Repository created privately under Jalen398. GitHub connector writes maintain the canonical history; the local development snapshot is mirrored through atomic tree commits when direct authenticated git transport is unavailable.

## 1. Product contract

Build a real, modular Windows desktop utility with a restrained JARVIS-inspired interface. All operational readings must come from the current machine. Figma sample readings must never become production defaults. The app must remain responsive during scans, report partial failures honestly, and require explicit review and confirmation before every file deletion.

GitHub is the source of truth for code, architecture, design references, tests, dependency definitions, packaging configuration, and progress. This planning document is prepared before repository access; import it into the repository as the initial documentation milestone. Subsequent project changes belong in the repository checkout and are committed and pushed throughout development.

Dekko Tools is one application containing multiple independent tool suites. PC Tools contains every current PC module. Messenger Sender and Minecraft Tools are separate top-level workspaces, initially showing an honest not-integrated-yet state. The Messenger Sender implementation remains excluded: do not rebuild or import it, browser profiles, cookies, or sessions. Roblox Dev Tools and School Tools are future examples, not initial tabs.

## 2. Framework decision

Choose Python 3.12 and PySide6 with Qt Quick/QML.

| Approach | Strength | Trade-off |
|---|---|---|
| PySide6 + Qt Quick/QML, recommended | Custom animations, scalable layouts, Python service integration, desktop packaging | Requires a narrow Python/QML bridge and careful Qt thread ownership |
| PySide6 + Qt Widgets | Strong desktop tables and conventional controls | Custom fluid presentation takes more painting and styling work |
| Python + embedded web UI | Flexible web styling | Adds a browser runtime and extra process/bridge complexity |

Use Qt Quick Controls and standard Qt modules, avoiding Qt Design Studio-only runtime imports. Start with a normal resizable Windows frame to preserve system behavior and accessibility. Use Qt's supported software-rendering fallback if hardware acceleration fails. Package on Windows; a Linux test pass is not evidence that Defender or Windows packaging works.

Dependency budget: PySide6, psutil, Send2Trash, and platformdirs at runtime. Standard-library hashlib, pathlib, subprocess, dataclasses, logging, JSON, and SQLite handle the rest. Development tools: pytest, pytest-qt, Ruff, and PyInstaller. Resolve exact compatible versions during bootstrap and commit a reproducible lock file. Include dependency licenses in packaged distributions.

Official packaging reference: https://doc.qt.io/qtforpython-6.10/deployment/deployment-pyinstaller.html

## 3. Visual specification

Use the editable Figma dashboard as the first design reference. It contains four reusable metric instances, editable vector charts, navigation, a command field, protection status, system information, and recent activity. All displayed readings are sample values.

Palette: background `#080D15`, sidebar `#0B121D`, panels `#101B29`, borders `#233549`, text `#EDF5FF`, secondary text `#9BAFC5`, cyan `#60D9EE`, success `#7CE5BA`, secondary chart `#789FFF`.

Typography: Roboto in the design; bundle the matching font with its license for the app. Large light-weight metric numerals; body text at 14 logical pixels; labels at 12; clear headings. Keyboard focus must be visible. Never communicate an error or security state through color alone.

Layout: a 68-pixel global suite bar above the unchanged PC workspace. Top-level tabs are PC Tools, Messenger Sender, and Minecraft Tools. Use restrained cyan active outlines and a dark inset surface, without browser-tab shapes or close buttons. Under the bar, PC Tools retains its 224-pixel sidebar, command bar, page heading and state chip, four primary cards, network/protection row, and system/activity row. Reference size 1440 x 1008. The future suite workspaces have their own content and do not inherit the PC sidebar. Implementation must reflow cards and provide scrolling on 1366 x 768 displays and at 150%/200% scaling.

Motion: 150–220 ms hover and page transitions, interpolated metric bars/rings, restrained active-scan animation. No continuous decorative particle effects. Reduced-motion disables nonessential animations; background/minimized windows reduce repaint frequency. Panels simulate glass with subtle shading, rather than requiring expensive whole-window blur.

Global states: SYSTEM READY, SCANNING, CANCELLING, SCAN COMPLETE, COMPLETED WITH SKIPS, ERROR. Empty, unavailable, permission-denied, and stale readings each have distinct messages. A completed scan is not a completed cleanup.

## 4. Architecture and project structure

```text
dekko-tools/
  pyproject.toml
  uv.lock
  README.md
  .gitignore
  .github/workflows/ci.yml
  .github/workflows/build-windows.yml
  docs/architecture.md
  docs/design.md
  docs/superpowers/specs/2026-10-05-core-design.md
  docs/superpowers/plans/2026-10-05-core-dashboard.md
  docs/windows-validation.md
  packaging/dekko-tools.spec
  src/dekko_tools/
    __init__.py
    __main__.py
    app.py
    core/models.py
    core/registry.py
    core/navigation.py
    suites/pc_tools/suite.py
    suites/messenger/suite.py
    suites/minecraft/suite.py
    core/tasks.py
    core/config.py
    core/activity.py
    core/logging_setup.py
    safety/paths.py
    safety/selection.py
    safety/recycle.py
    services/telemetry.py
    services/filesystem.py
    services/cleaner.py
    services/duplicates.py
    services/large_files.py
    services/defender.py
    services/network.py
    services/startup.py
    bridge/dashboard.py
    bridge/file_tools.py
    bridge/security.py
    bridge/network.py
    bridge/settings.py
    ui/Main.qml
    ui/SuiteHost.qml
    ui/components/SuiteTabs.qml
    ui/pages/ComingSoon.qml
    ui/Theme.qml
    ui/components/
    ui/pages/
    assets/fonts/
  tests/unit/
  tests/integration/
  tests/ui/
```

This is the target structure, not a claim that these files already exist. Create modules only as their milestones become working software.

QML pages communicate with typed QObject bridges through properties, signals, and narrowly scoped slots. Bridges submit work to a TaskManager. Services own no QML objects and return immutable data records. Background workers never mutate UI objects. Bounded worker concurrency, cancellation flags, throttled progress, and task identifiers prevent event flooding and stale results from overwriting newer scans.

The application shell owns a SuiteRegistry and NavigationController. SuiteSpec(id, title, workspace_url, status, modules) defines one suite; ModuleSpec(id, title, page_url, capabilities) is scoped within that suite. Stable identifiers are pc_tools, messenger, and minecraft. Modules belong to exactly one suite. Built-in suites register explicitly; do not execute arbitrary third-party plugins from a directory.

NavigationController.select_suite(suite_id) restores that suite's last selected module. select_module(module_id) operates only within the active suite and rejects unknown IDs. The shell hosts SuiteTabs and SuiteHost; the PC workspace owns its sidebar. Lazy creation of suite workspaces keeps initial load small. Switching suites does not destroy service state, discard selections, or cancel background scans. Task identity includes suite_id and module_id. Results are routed to the originating suite, never whichever workspace happens to be visible.

Maintain a last_module_by_suite mapping and validate restored values against the registry, falling back to the PC dashboard if a suite was removed. Global appearance settings remain available through PC Tools > Settings for this release; suite-specific configuration is namespaced. The command palette groups commands by suite and navigates to the owning suite before invoking a tool. Left/right keys move tab focus, Enter/Space activates, and Ctrl+Tab cycles suites. On narrow windows or when more suites are added, keep one row with horizontal scrolling and a keyboard-accessible overflow menu. Do not shrink labels until they are unreadable or wrap to a second bar.

Messenger and Minecraft are selectable placeholders with no operational actions, side effects, integrations or fake results. Adding a future suite requires registering its SuiteSpec and workspace implementation, not rewriting the shell or PC navigation.

Configuration is versioned JSON in the user's application-data directory, written atomically. Invalid settings are preserved for recovery and replaced with safe defaults with an explanatory message. Logs rotate and exclude file contents, credentials, raw command output with sensitive data, and full paths by default. Activity events record tool, time, outcome, and aggregate counts. Detailed network history is local, opt-in, and retention-bounded.

## 5. File safety contract

All three file tools share a single safety and deletion service.

1. Resolve explicitly selected roots. Reject Windows, Program Files, ProgramData, application installation/data directories, system recovery locations, device paths, and exclusions. Cleaner exceptions are narrowly allowlisted and cannot grant general access to an excluded tree.
2. Do not follow symlinks, junctions, or other reparse points. Deduplicate physical file identities so hard links are not counted as reclaimable duplicate copies. Skip inaccessible and offline cloud files; never force cloud hydration while scanning.
3. Record immutable scan entries containing identity, absolute path, size, modification timestamp, category, and applicable digest. Present exact paths, dates, category totals, and selection totals.
4. Nothing is preapproved for deletion. The user selects entries/categories and sees the final file count and byte estimate in a confirmation dialog.
5. Bind confirmation to that immutable selection and scan generation. Revalidate root membership, exclusions, identity, timestamps, and link status immediately before each operation. Duplicates also require a still-valid retained copy and matching digest. Skip anything that changed. Never claim this eliminates every possible filesystem race; avoid privileged execution and minimize the check-to-operation window.
6. Move eligible files to the Recycle Bin through the Windows-supported backend. If recycling is unsupported or fails, report failure; do not silently fall back to permanent deletion.
7. Report moved, skipped, and failed files separately. Cancellation stops before the next file and reports already completed changes. Never claim moved files were erased or that cancellation rolled them back.

Recycle Bin emptying is a separate, explicitly irreversible action with its own preview and confirmation. Keep it outside ordinary cleanup selections. Use supported Windows APIs rather than deleting raw `$Recycle.Bin` files. Thumbnail caches and other locked caches are reported as locked, not unlocked by terminating Explorer.

## 6. Module behavior

| Module | Scope and acceptance |
|---|---|
| Dashboard | CPU, physical RAM, selected local disk, upload/download deltas, uptime and OS/hardware data. Sample telemetry once per second without blocking. The first sample and counter resets cannot create bogus speed spikes. Defender has an independent refresh cadence and timestamp. |
| Storage Cleaner | Explicit rules for aged user temporary files, user crash dumps and known regenerable cache/log locations; Windows temporary directories only through narrow reviewed rules. Default age threshold 7 days. Never treat every log or cache as disposable. Preview rule/reason per category. Recycle Bin and thumbnail handling are separate Windows adapters. |
| Duplicate Finder | Enumerate selected roots, group by size, SHA-256 candidates in chunks, and verify unchanged identity before accepting groups. Present all copies and wasted storage as `(copies - 1) * size`. Keep at least one verified copy; never choose or delete copies automatically. |
| Large Files | Numeric descending size order; filters for extension, contained folder, modification age, and size. Open the containing folder with a safely formed argument list. Shared recycle-confirmation flow. |
| Security | Microsoft Defender status, signature age, recent detections and quick/full/custom scan requests through fixed PowerShell commands. No shell interpolation of user paths; quote/encode structured arguments. Display unavailable/passive/permission-denied states honestly. Scan request acceptance is not scan completion. Defender alone handles remediation. |
| Network | Per-adapter counters and monotonic-time speed deltas, bounded graph history, adapter information, opt-in ping to a visible configurable target, rolling sent/received/loss counts. ICMP timeout means no response, not proof of an Internet outage. Handle adapter changes and counter resets. |
| Settings | Midnight theme and accent preference, reduced motion, sampling defaults, exclusions, default scan roots, log verbosity/retention, and startup preference. Startup registration is current-user, opt-in and reversible. No automatic administrator launch. |

The main process runs as a normal user. Permission failures explain the blocked action. Never disable Defender, change execution policy, add antivirus exclusions, or retry file deletion as administrator. The first implementation may link to Windows Security for actions the current Windows policy does not allow.

## 7. Git workflow and milestones

Create `Jalen398/dekko-tools` privately, with `main` and a README. Private is the initial default; publication is a separate decision. Commit documentation, dependency metadata and executable project foundation before adding features. Use `feature/core-dashboard` for the first implementation and focused branches for later modules. Push each tested milestone, preserving meaningful commits. Merge only after the available checks pass; explicitly track outstanding Windows-only checks.

Suggested milestones:

1. `docs: establish Dekko Tools architecture and design direction`
2. `chore: bootstrap desktop package and Windows CI`
3. `feat: add modular shell and live dashboard`
4. `feat: add safe filesystem scanning and recycle review`
5. `feat: add duplicate and large file tools`
6. `feat: integrate Defender status and scan actions`
7. `feat: add network history and persistent settings`
8. `build: add validated Windows desktop packaging`

Ignore virtual environments, caches, test output, build/dist, logs, settings, scan databases, browser profiles, cookies, sessions, .env files, tokens, certificates, private keys, and local user data. Keep example configuration synthetic. Run secret checks before pushing. Do not add an automatic updater in the initial release.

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

## 9. Later milestone test requirements

File-tools tests must use temporary fixtures, never real user folders. Cover links/junctions, hard links, cloud placeholders, overlapping roots, exclusions, permission failures, cancellation, files modified after scanning, deleting all duplicate copies, and recycle failures without permanent fallback.

Defender tests must mock Windows command responses for active, passive, disabled, unavailable, denied, timeout and malformed output states. Validate fixed command construction with paths containing spaces, quotes and shell metacharacters. Windows smoke tests verify live status and an explicitly initiated quick scan. Full/custom scans are never triggered by the test suite automatically.

Network tests cover resets, disconnection, adapter replacement, ping timeout, invalid target, and rolling loss accounting. Packaging tests build a windowed executable on Windows, launch it on a clean user profile, and verify QML/fonts/Qt platform plugins are included. No claim of a finished distributable until that workflow has succeeded.

## 10. Current completion record

- Completed: connected GitHub identity and accessible repositories inspected.
- Completed: dedicated Figma file and editable dashboard direction created and visually inspected.
- Completed: architecture, safety contract, milestone sequence, and first implementation plan prepared.
- Completed: browser fallback approved by the user.
- Completed: Figma suite navigation and independent Messenger/Minecraft workspace designs added; architecture and core plan updated.
- Completed: GitHub sign-in and private repository creation.
- Next: source scaffold, application implementation, tests and Windows validation.
