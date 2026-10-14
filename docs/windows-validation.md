# Windows validation gate

Track automated evidence separately from interactive Windows acceptance:

- [ ] Install pinned runtime and launch on Python 3.12 x64.
- [ ] Verify CPU/RAM/disk/network values against Task Manager, accounting for sampling differences.
- [ ] Verify 1366 x 768 and 150%/200% display scaling, keyboard focus and scrolling.
- [ ] Switch suites during sampling; preserve the PC page and keep receiving readings.
- [ ] Close during sampling and confirm the process exits.
- [ ] Save preferences and restart; validate configuration persistence.
- [x] Build preview executable in Windows CI; automated offscreen startup passed (run 38041357108).
- [ ] Launch artifact on a clean normal-user Windows profile without Python.
- [ ] Check Qt/QML dependencies and required third-party notices in the package.

Defender, file deletion and startup registration are not implemented in this milestone and must receive separate Windows safety validation before activation.

## File-scanning milestone

Automated coverage includes Windows known-folder discovery and a real NTFS junction fixture. CI run [37944163603](https://github.com/Jalen398/dekko-tools/actions/runs/37944163603) passed those cases, but failed an unrelated QUrl string-separator test assertion; that assertion is corrected to compare Path objects. The corrected branch's Windows/Ubuntu results are available in [PR #2 checks](https://github.com/Jalen398/dekko-tools/pull/2/checks).

Still requires interactive validation:

- [ ] Native folder picker and Explorer opening with spaces/non-ASCII paths.
- [ ] Large Files controls, keyboard selection, scrolling and 150%/200% scaling.
- [ ] Cancellation and suite switching on slow/removable drives.
- [ ] Provider-backed OneDrive/cloud placeholders: confirm metadata inspection never hydrates files.
- [ ] DOS-device/SUBST/multiple-drive-letter aliases against protected folders; lexical checks alone are not canonical identity authorization.
- [ ] Frozen installation and normal-user clean-machine launch.

The current module performs metadata-only inspection and offers no removal. Directory identity rechecks detect observed replacements; concurrent filesystem changes are not an atomic snapshot. Any future destructive workflow needs separate handle-based validation, preview and explicit confirmation.

Final automated evidence: [run 37944896574](https://github.com/Jalen398/dekko-tools/actions/runs/37944896574) passed Windows and Ubuntu tests and Ruff at commit `2157f491f7d0a48a88786d48408bbe763a115a0f`. This includes the directory-replacement and bundled-install regression fixes. Interactive checks above remain pending. Subsequent evidence-only documentation commits do not change the tested runtime or tests.

## Duplicate Finder backend checkpoint — 2026-10-10

Automated Windows and Ubuntu tests and Ruff passed at code commit `62d76fcd19e69fbaa093809820fde68d18ecf456` in [run 38018680146](https://github.com/Jalen398/dekko-tools/actions/runs/38018680146): Windows 127 passed, 2 non-Windows-only skips; Ubuntu 122 passed, 7 platform skips. Native Windows coverage includes snapshot identity/read verification, rejection of writable files, junction and protected SUBST aliases, and repeated handle cleanup. The initial failed Windows run exposed a malformed simulated volume path in the test adapter; a portable Windows-path regression reproduces the issue and the adapter was corrected.

This evidence applies to the guarded Duplicate Finder content reader. It does not turn the existing metadata-only Large Files policy into canonical mutation authorization.

Remaining gates:

- [x] Grouped Duplicate Finder QML integration and native desktop/narrow render inspection using the existing approved design. Editable Figma synchronization is deferred.
- [ ] Provider-backed OneDrive/cloud hydration behavior under normal user permissions; `OPEN_NO_RECALL` is not a universal provider guarantee.
- [ ] Interactive slow/removable-drive cancellation, file locking behavior, Explorer actions, keyboard access and display scaling.
- [ ] Clean-machine packaging and normal-user `.exe` launch.

No content is executed, no files are removed, no privileges are elevated, and no Windows security settings are changed. Ancestor metadata handles are retained during each content unit (bounded to 256 ancestors); this prevents rename/replacement but can conservatively skip inaccessible or unusually deep paths. Results are a read-only session snapshot, never an atomic guarantee against future filesystem changes.

Final corrected automated evidence: [run 38018979035](https://github.com/Jalen398/dekko-tools/actions/runs/38018979035) passed Windows and Ubuntu tests and Ruff at code commit `88d2dadad3f4f2a24afc3a7e9c4eda1b01fed0e2`. Windows: 133 passed, 2 non-Windows-only skips. Ubuntu: 127 passed, 8 platform skips. This includes all three review corrections and the real Windows root-replacement fixture. Subsequent documentation-only commits do not change the tested code.

Verified UI milestone: [CI run 38038572445](https://github.com/Jalen398/dekko-tools/actions/runs/38038572445) passed Windows and Ubuntu tests and Ruff at code commit `304ecbc523a6787867907830dc5210241ad55ddc`. Windows: 146 passed, 2 platform skips. Ubuntu: 140 passed, 8 platform skips. Subsequent documentation commits do not change the tested code. Native Explorer interaction, provider hydration, high-DPI and clean-machine packaging remain pending.

## First packaged Windows preview — 2026-10-10

Verified packaging milestone at code commit `49bedd3aa0e69b2ca8117f9abaf22e46a8ad4adc`: [test run 38041357054](https://github.com/Jalen398/dekko-tools/actions/runs/38041357054) passed Windows (148 passed, 2 skips), Ubuntu (142 passed, 8 skips), and Ruff on both. [Build run 38041357108](https://github.com/Jalen398/dekko-tools/actions/runs/38041357108) passed its Windows tests, PyInstaller build, ten-second offscreen executable startup check, and artifact upload. [Preview artifact 11666211514](https://github.com/Jalen398/dekko-tools/actions/runs/38041357108/artifacts/11666211514) is 265,885,481 bytes and expires October 24, 2026. Clean-machine launch and interactive acceptance remain pending; subsequent documentation-only commits do not change the tested code.

## Responsive window and branded startup

Verified branded preview at code commit `dff4cf0b64bb7b7f33737deae3cf5e9a7433a7da`: [CI run 38061617498](https://github.com/Jalen398/dekko-tools/actions/runs/38061617498) passed Windows (152 passed, 2 skips), Ubuntu (146 passed, 8 skips), and Ruff on both. [Build run 38061617496](https://github.com/Jalen398/dekko-tools/actions/runs/38061617496) passed Windows tests, icon-enabled PyInstaller packaging and offscreen executable startup. [Artifact 11673850930](https://github.com/Jalen398/dekko-tools/actions/runs/38061617496/artifacts/11673850930) contains the updated preview (265,967,696 bytes; expires October 24, 2026). Native Explorer icon-cache behavior, mixed-monitor scaling and clean-PC launch still require interactive validation. Subsequent documentation-only commits do not change tested code.

## Storage Apps development (2026-10-11)

Desktop inventory reads uninstall registrations (per-user and machine, both registry views), with installer-supplied EstimatedSize treated as an estimate. Current-user Store inventory uses the fixed Get-AppxPackage command with Main filter, a 30-second deadline and an 8 MiB output cap. Unknown package sizes remain unknown.

Primary references: https://learn.microsoft.com/en-us/windows/win32/msi/uninstall-registry-key and https://learn.microsoft.com/en-us/powershell/module/appx/get-appxpackage .

Historical usage is **not yet available** in this implementation. Matching/formatting contracts have fixture tests, but no native history provider is enabled; the UI explicitly shows Unknown. App-specific icons and direct MSI uninstall are deferred. Uninstall uses a confirmed handoff to Windows installed apps; it never executes registry command strings. The user must complete/cancel the external installer and then request verification. Absence from an incomplete inventory is not reported as removal. Observed freed space is currently unavailable.

Native discovery, interactive Windows Settings handoff, controlled app removal, and clean-PC packaging checks remain pending. Do not describe these as passed from Linux fixture results.

Code `b71622d8b6ad01234be5dbfb740d7e24f831ca81` passed the Windows CI suite (202 passed, 2 skips) and Ubuntu suite (194 passed, 10 skips) in run 38131941750, with Ruff clean. The Windows inventory smoke test executed, but does not establish completeness on the user's PC. Exact historical usage, direct MSI actions and actual removal remain unverified/deferred. Independent review findings about root order, exact review refresh and duplicate-name confirmations were fixed with regressions. Automated scaling checks at 1.5/2 and a 100,000-node projection test passed locally.

Verified Windows build: [run 38131941785](https://github.com/Jalen398/dekko-tools/actions/runs/38131941785) passed tests, PyInstaller packaging, ten-second offscreen startup and artifact upload for code `b71622d8b6ad01234be5dbfb740d7e24f831ca81`. [Preview artifact 11698664467](https://github.com/Jalen398/dekko-tools/actions/runs/38131941785/artifacts/11698664467) is 266,039,521 bytes and expires October 25, 2026. Extract the full ZIP and keep `_internal` alongside `DekkoTools.exe`. Clean-PC and interactive uninstall acceptance remain pending. Subsequent documentation-only commits do not change this tested code.


## Managed Recovery preview — 2026-10-13

Code `13a0cce4c687886027f4a53f4a437e30a8584df4` passed [Tests 38373313863](https://github.com/Jalen398/dekko-tools/actions/runs/38373313863): Windows **295 passed / 2 skips**, Ubuntu **248 passed / 49 skips**, Ruff clean on both. [Build 38373313848](https://github.com/Jalen398/dekko-tools/actions/runs/38373313848) passed packaging, generated packaged Recovery/Restore/Purge/partial-cancel/shutdown checks, offscreen startup and upload. [Artifact 11799573334](https://github.com/Jalen398/dekko-tools/actions/runs/38373313848/artifacts/11799573334) expires October 27, 2026.

This supersedes the earlier preview-only limitation for Storage Cleaner: exact file moves and original-location restores are enabled on the user's local fixed NTFS profile volume; permanent deletion requires a separate acknowledged Recovery selection. The rejected Shell recycling contract was replaced by held-handle managed recovery. Other file tools remain read-only. [Detailed native evidence, independent review fixes, choices and limitations](windows-managed-recovery-validation.md) distinguish automated fixtures from unperformed interactive/clean-machine checks. App historical usage remains Unknown.
