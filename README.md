# Dekko Tools

A native Python/Qt Windows control center with independent tool suites.

**PC Tools | Messenger Sender | Minecraft Tools**

## Development status

Architecture and editable Figma design established. Core dashboard implementation is underway on `feature/core-dashboard`. Messenger Sender and Minecraft are reserved workspaces; the existing Messenger tool is not rebuilt.

- [Architecture and staged implementation plan](docs/architecture.md)
- [Figma dashboard](https://www.figma.com/design/flOR3IUImnB9uQyMWTslIl?node-id=2-43)

This repository is the canonical source of truth. No credentials, local settings, browser profiles, or user scan data belong in Git.

## Planned stack

Python 3.12, PySide6 with Qt Quick/QML, psutil, platformdirs and Send2Trash. Windows packaging and smoke validation are separate gates before a release is called ready.

## Safety

Normal-user operation. No automatic deletion, permanent-delete fallback, Defender bypass, or background messaging. File tools must preview exact paths and confirm a specific selection before recycling.
