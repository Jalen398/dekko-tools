# Dekko Tools

A modular Python/Qt desktop control center. This is an early development build, not the finished utility suite.

**PC Tools | Messenger Sender | Minecraft Tools**

## Working in v0.1

- Independent suite navigation, with the last PC page retained when switching suites.
- Live CPU, physical RAM, system-drive usage, upload/download speed, uptime and system information.
- Last 60 network samples and adapter link status.
- Background sampling with bounded workers and cancellation support.
- Midnight/Deep Blue preferences and reduced-motion controls, saved atomically in per-user configuration.
- Command search (`Ctrl+K`), suite cycling (`Ctrl+Tab`), local recent activity and rotating application logs.

## Not implemented yet

Storage Cleaner, Duplicate Finder, Large Files and Defender integration have clearly labeled roadmap pages. Ping, packet-loss monitoring, persisted connection history, startup registration and editable scan exclusions remain pending. No deletion or security-scan actions are enabled. Messenger Sender and Minecraft are independent reserved workspaces. The existing Messenger Sender has not been rebuilt or imported.

## Run on Windows

Install Python 3.12 (64-bit), then open a terminal in the repository:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\pythonw.exe -m dekko_tools
```

The final command opens the desktop window without a terminal window owned by the app. Development entry point: `python -m dekko_tools`.

The app reads the computer it is running on. Screenshots captured in a Linux development environment show that environment, not your PC.

## Test

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QUICK_BACKEND = 'software'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
```

On Linux, use `.venv/bin/python` and `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software python -m pytest -q`.

## Windows packaging

A manual **Build Windows preview** GitHub Actions workflow is provided. Its artifact is a folder containing `DekkoTools.exe` and its dependencies; keep them together. Packaging is not yet verified on a clean Windows machine. No release installer, code signature or automatic updater is claimed.

## Architecture and design

- [Architecture and staged plan](docs/architecture.md)
- [Current development record](docs/progress.md)
- [Windows validation checklist](docs/windows-validation.md)
- [Editable Figma dashboard](https://www.figma.com/design/flOR3IUImnB9uQyMWTslIl?node-id=2-43)

The shell owns suite navigation; each suite owns its tools. Python services are independent of QML controls. Worker results are delivered on the Qt event loop and include the originating suite and module. Tests use temporary settings and never delete user data.

## Repository and privacy

This private repository is the canonical source of truth. Feature work stays on branches until reviewed and verified. Settings and logs live in your per-user application-data directories, not in Git. Logs contain aggregate app events, not credentials or scan contents. No browser profile or session data is collected. Never commit passwords, tokens, cookies, private keys, or user data.

## Design implementation note

The Figma mockup uses Roboto. The current native build uses the Windows system font, Segoe UI, to avoid bundling an unverified font asset. Colors, hierarchy and suite organization follow the approved design. Matching bundled typography is a later polish item.
