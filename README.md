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

## Large Files preview

Open **PC Tools → Large Files**, choose a local Windows folder, then select **Start scan**. The minimum defaults to 100 MiB. Extensions are comma-separated (for example `.mp4, .zip`); subfolder paths are relative to the chosen folder. Dates use local `YYYY-MM-DD` boundaries. Blank optional fields are unbounded. Editing filters leaves the previous scan summary unchanged; **Scan again** applies them.

Results sort numerically from largest to smallest on completion. Live rows are unsorted. Select a result for its full path and **Open folder**. Sizes are logical file lengths, not reclaimable disk space. Reliable hard-link identities count once. Cancellation preserves partial results; skipped and limited scans are explicitly labeled. Switching suites retains scan state and filter drafts while telemetry continues independently.

**File removal is unavailable.** This read-only milestone skips protected Windows/application locations, configured exclusions, symlinks/junctions, reparse points, offline/cloud placeholders and nonregular files. Production scanning requires Windows and local fixed/removable storage; network/device paths are rejected. Limits are 100,000 matching files, 1,000,000 inspected entries and 10,000 pending directories; reaching any limit produces incomplete results. Paths stay in session memory and are not written to logs. A stalled filesystem read can delay cancellation, so a replacement scan waits for acknowledgement.

## Duplicate Finder preview

Open **PC Tools → Duplicate Finder**, choose a local folder, set filters and the read budget, then start the scan. Expand verified groups to inspect copies, their paths and modified dates. Selected-copy details show the modified date, readable size and exact integer bytes; **Open folder** revalidates the selected copy. Selection is for inspection only. Scan summaries include elapsed time. Drafts and results persist when switching suites.

This workspace follows the existing approved JARVIS design. Figma synchronization is deferred because the user cannot purchase additional access; no new editable Figma frame is claimed.

The service groups equal-size candidates, hashes them with SHA-256, and verifies candidate matches byte for byte. Hard links count once; missing physical identities are skipped. Production content access uses guarded Windows handles, canonical volume locations, protected-path checks and unchanged-file fingerprints. This is a session snapshot, not authority to delete anything.

The defaults are a 1 MiB minimum and a 100 GiB read budget (whole GiB values from 1 through 1,024). The budget counts hashing and both sides of comparisons. Content chunks are at most 1 MiB, with at most two content handles open. Candidate, traversal and pending-directory limits produce explicit incomplete results; cancellation or read-budget exhaustion preserves earlier completed groups. Logical redundant bytes are not a promise of physically reclaimable disk space.

Large Files now uses the application-owned file-scan coordinator, sharing admission with Duplicate Finder. Only the owning tool can cancel its scan, and another scan waits for terminal acknowledgement. Telemetry remains independent. No automatic scan, deletion, preferred-copy selection, or result persistence is added.

## Storage Cleaner preview

Open **PC Tools → Storage Cleaner**. **Files & Folders** offers **Discover drives** (ready fixed drives selected, removable drives opt-in) or **Choose folder**. Review the targets, then scan. Roots and folders sort largest first. Double-click a folder or press Enter to browse; check a folder, then uncheck any files/subfolders to keep. Space toggles the current eligible row. **Review selected files** shows the exact snapshot paths and integer byte sizes, updating when the selection changes.

Files can be moved into managed Recovery after an exact confirmation. Parent selection covers only eligible observed files, never new or excluded contents. Skips and bounds produce partial totals labeled **at least**. Protected locations cannot be selected; links/cloud placeholders are skipped. Logical totals count hard-linked directory entries and do not predict freed space. The shared bounds are 100,000 nodes, one million inspected entries and 10,000 pending directories. Navigation and selection wait for the current projection; telemetry stays independent.

**Apps** lists registered installed applications largest first, with search and estimated sizes (unknown sizes last). Details and confirmation distinguish version, installation scope, source and registration identity. **Uninstall…** opens a confirmation, then the Windows installed-apps page; choose the named installation there and complete or cancel its normal uninstaller. Return to Dekko and select **Installer finished / cancelled — verify**. Dekko rechecks the registration before reporting removal; closing the launcher alone is not success. File scans are blocked while that flow is active. Closing Dekko leaves a generic unfinished-flow marker for acknowledgement next time and never restarts uninstalling.

**Last-opened dates currently show Unknown.** No validated native history provider is enabled. App-specific icons, direct MSI launching, and freed-space measurement remain deferred; the view uses a generic app icon. Portable apps and launcher-managed games may not appear. Nothing executes registry uninstall command strings or removes application directories directly.

### Clear storage with Recovery

1. Scan and select files, then choose **Prepare move to Recovery** and review the exact list.
2. Confirm **Move to Recovery**. Files stay on the same drive and still use storage.
3. Open **Recovery** to restore files to their original locations without overwriting anything.
4. To reclaim storage, acknowledge the move results, check the desired Recovery entries, choose **Review permanent deletion**, tick the separate acknowledgment and confirm the exact file count. This bypasses the Recycle Bin and cannot be undone by Dekko.

This first version supports only your profile's local fixed NTFS volume. Other drives can be inspected but cannot be cleaned. Changed, protected, linked or locked files are skipped. Per-file results identify skipped, failed and unstarted items. Cancellation stops after the current file; closing waits for the journal and active file operation to settle.

Original locations persist only in the protected local recovery journal. Do not manually remove the Recovery directory or journal while it contains files you may need to restore. There is no automatic expiry or empty-on-exit behavior. See [Recovery validation and remaining limits](docs/windows-managed-recovery-validation.md).

## Not implemented yet

Defender integration remains a clearly labeled roadmap page. Ping, packet-loss monitoring, persisted connection history, startup registration and editable scan exclusions remain pending. Security scanning is not enabled; permanent file deletion is limited to separately confirmed Recovery entries, and app removal uses the Windows handoff described above. Minecraft remains a reserved workspace. Messenger Sender is available as the preview described below.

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

The **Build Windows preview** GitHub Actions workflow runs on relevant pull-request changes and supports manual dispatch. It tests the source, packages a windowed executable, runs disposable recovery fixtures inside the packaged executable, and smoke-tests startup before uploading the preview. Its artifact is a folder containing `DekkoTools.exe` and its dependencies; keep them together. Packaging is not yet verified on a clean Windows machine. No release installer, code signature or automatic updater is claimed.

### Download the latest Windows preview

1. Sign in to GitHub and open the [verified preview artifact](https://github.com/Jalen398/dekko-tools/actions/runs/38373313848/artifacts/11799573334) (about 267 MB).
2. Download and **extract the entire ZIP** to a folder you control.
3. Open `DekkoTools.exe` inside the extracted folder. Keep its `_internal` directory beside it; do not run the executable from inside the ZIP.

This artifact was built from `13a0cce4c687886027f4a53f4a437e30a8584df4` and expires on October 27, 2026. Source code and the rebuild workflow remain in this repository. The preview includes Dashboard, Network, Settings, Large Files, Duplicate Finder and the Storage Cleaner Files & Folders / Apps / Recovery views; roadmap pages identify unfinished modules. It is unsigned and has no installer. Do not disable Windows security protections to launch it.

Windows CI passed 295 tests (2 platform skips), built the bundle, ran generated recovery/deletion/partial-cancellation/shutdown fixtures inside the packaged executable, and verified ten seconds of offscreen startup. This does not establish interactive or clean-machine compatibility. See the [remaining Windows checks](docs/windows-validation.md).

### Window size and startup

The window starts within the available desktop with room for its native frame. Compact layouts reduce dashboard density on smaller screens while preserving Windows DPI scaling. The brief cyan-ring intro can be skipped with Escape or **Enter workspace**; **Reduce animations** in Settings disables it. The executable and application window use the same multi-resolution Dekko icon. Rebuild the icon after editing `src/dekko_tools/assets/dekko.svg` with `python packaging/build_icon.py`.

## Architecture and design

- [Architecture and staged plan](docs/architecture.md)
- [Current development record](docs/progress.md)
- [Proposed drive-wide Storage Cleaner design](docs/superpowers/specs/2026-10-11-storage-explorer-design.md)
- [Windows validation checklist](docs/windows-validation.md)
- [Editable Figma dashboard](https://www.figma.com/design/flOR3IUImnB9uQyMWTslIl?node-id=2-43)

The shell owns suite navigation; each suite owns its tools. Python services are independent of QML controls. Worker results are delivered on the Qt event loop and include the originating suite and module. Tests use temporary settings and never delete user data.

## Repository and privacy

This private repository is the canonical source of truth. Feature work stays on branches until reviewed and verified. Settings and logs live in your per-user application-data directories, not in Git. Logs contain aggregate app events, not credentials or scan contents. No browser profile or session data is collected. Never commit passwords, tokens, cookies, private keys, or user data.

## Design implementation note

The Figma mockup uses Roboto. The current native build uses the Windows system font, Segoe UI, to avoid bundling an unverified font asset. Colors, hierarchy and suite organization follow the approved design. Matching bundled typography is a later polish item.


## Messenger Sender preview

## Security preview

Open **PC Tools → Security** to refresh Microsoft Defender protection status, signature update time and latest quick/full scan completion times. Missing readings stay Unknown; a failed refresh marks previous readings stale. Use **Open Windows Security** to start scans and inspect threats. Direct scan buttons are disabled until live Windows scan tracking is validated; automated fixtures do not enable them. See [Security validation](docs/security-validation.md).

## Messenger Sender usage

Requires installed Microsoft Edge on Windows. Open **Messenger Sender → Open Messenger**, sign in manually in its dedicated Edge window, then **Load up to 30 chats** or **Add current chat**. New rows start unchecked. Search and select the conversations you intend to message; the count includes hidden selections. Discovery may be partial and does not distinguish group chats from individuals.

Write multiline text and/or choose one PNG/JPEG/WebP/GIF image (application limits: 20 MiB and 40 megapixels). **Review recipients and content** freezes recipients, text and image bytes. Check all recipients, then explicitly choose **Send to N chats**. Each receives a separate composition, without forwarding. Edits invalidate the review.

**Stop** cancels remaining work, but cannot retract an attempted message. A failed or uncertain result stops the batch; there is no automatic retry or Enter fallback. **Submitted** means the expected conversation's composer cleared, not delivered or read. Inspect uncertain results and any leftover draft in Edge before starting another reviewed batch. Closing Dekko waits for active browser and Recovery work to settle.

The dedicated browser profile keeps its login locally in your user data directory. No existing cookies are imported. No browser launches or messages send at app startup. The app does not persist message drafts or automatically resume batches. Live Messenger selectors and actual delivery have not been validated; the browser tests use intercepted synthetic pages only. See [validation and limitations](docs/messenger-validation.md).
