# Windows validation gate

Pending until run on Windows:

- [ ] Install pinned runtime and launch on Python 3.12 x64.
- [ ] Verify CPU/RAM/disk/network values against Task Manager, accounting for sampling differences.
- [ ] Verify 1366 x 768 and 150%/200% display scaling, keyboard focus and scrolling.
- [ ] Switch suites during sampling; preserve the PC page and keep receiving readings.
- [ ] Close during sampling and confirm the process exits.
- [ ] Save preferences and restart; validate configuration persistence.
- [ ] Build preview executable in Windows CI.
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
