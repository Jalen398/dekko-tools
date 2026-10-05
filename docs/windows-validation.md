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
