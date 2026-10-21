# Security workspace: Microsoft Defender

Date: 2026-10-22
Status: scope approved; written specification awaiting review.
Branch: feature/security-defender, based on feature/messenger-sender at remote 7e1ab52bac6dddea9f2e4b1be2c27b222e769721.

## Purpose and approved scope

Replace the Security roadmap page with a native PC Tools workspace showing Microsoft Defender protection status, last scan times, quick/full scan actions, observed scan progress/results, and a Windows Security handoff. Preserve the JARVIS shell and existing tools. Defender owns threat handling under the user's existing Windows policies.

This is a new subsystem. The user approved this scope on October 22. This written design is the next review artifact under the brainstorming workflow; product implementation follows written-spec approval and implementation-plan review.

## Approach and alternatives

Use documented Defender PowerShell commands for local status and scan requests, with a persistent Qt bridge. This gives useful native controls while delegating antivirus work to Windows.

A Windows Security link alone is simpler but does not provide the approved in-app status and scan controls. Direct CIM calls avoid PowerShell but introduce additional Windows binding and lifecycle work without improving this milestone's user experience. Do not automate Windows Security UI or implement a separate malware scanner.

## User experience

Security opens with status cards for Defender service, antivirus, real-time protection, operating mode, signature update time, and last completed quick/full scan times. Missing or inaccessible values read Unknown/Unavailable; disabled Defender is not a claim that every antivirus product is disabled. Show last refresh time and stale status after failed refresh.

Actions: Refresh, Quick scan, Full scan, and Open Windows Security. Scan buttons open a short confirmation identifying the scan type and explaining that Defender can quarantine or remove detections according to its existing policy. Full scan additionally explains that it can take a long time and use disk/CPU resources. No scan starts on navigation, refresh, startup or restart.

Progress uses an indeterminate indicator, elapsed observation time and explicit states: requesting, observing, finished, stopped, failed to request, or outcome unknown. Never fabricate a percentage, file count, ETA, or clean-computer verdict. Command acceptance is not scan completion; completed scan is not proof that no threats exist. Results include observed completion time/type and a Windows Security link to review protection history.

Only one scan request from this Dekko instance can be outstanding. Double clicks, stale confirmations and duplicate callbacks cannot submit another request. Changing pages preserves state. Refresh remains available during observation. An existing observed scan disables launch controls; externally started scans are labeled as Windows activity rather than attributed to Dekko.

Use a scrollable layout at 680x360 and 150/200% scaling, keyboard-accessible controls, wrapping status text and the established native components. No new font or runtime dependency.

## Components and data flow

- services/security_models.py: immutable protection snapshot, scan observation and capability/result records. UTC-aware timestamps and optional booleans preserve unknown values.
- services/windows_defender.py: fixed-script Windows status/event adapter and validated scan-command construction. Imports remain safe on non-Windows hosts.
- services/security_service.py: normalize status, reconcile observations, and enforce single-use scan intent and state transitions independent of QML.
- bridge/security.py: persistent QObject, one independent read-only task manager for bounded refreshes, an owned process handle for the explicitly requested scan command, and bounded polling. All QML/model updates occur on the Qt thread.
- ui/pages/Security.qml: status, actions, confirmation, progress and result panel.
- app.py and ui/Main.qml: bridge ownership, navigation wiring and shutdown integration. Dashboard Security action opens the implemented page.

Read-only refreshes use their own task manager so slow Defender queries cannot queue behind or block telemetry. Coalesce refresh requests to at most one active read; tag results by generation. Keep the previous successful snapshot on errors and visibly mark it stale. Poll at five-second intervals only while observing a scan or while the Security page is visible; stop idle polling when hidden.

## Windows adapter contract

Resolve Windows PowerShell from the system directory API, not PATH or the working directory. Use NoProfile and NonInteractive, fixed literal scripts and argument arrays; accept only the enum QuickScan or FullScan. Do not interpolate UI text, paths or remote computer/session parameters. Do not change execution policy, Defender settings, exclusions, service configuration or privileges.

Status uses Get-MpComputerStatus and projects only necessary fields to compact JSON. Normalize dates explicitly to UTC ISO strings in the script. Reject malformed JSON, wrong field types, future/sentinel scan dates and oversized output. Bound each read to 15 seconds and 256 KiB; cancel/terminate only that owned read-only helper on timeout. No computer identifiers, usernames, threat paths or raw command errors enter logs/settings.

Start uses Start-MpScan -ScanType QuickScan or FullScan with Stop error handling and an explicit nonzero exit on caught errors. Launch through subprocess.Popen with DETACHED_PROCESS and CREATE_NEW_PROCESS_GROUP, shell=False, and all standard streams redirected to DEVNULL. Retain the handle and poll it nonblockingly from a Qt timer; do not use a QProcess whose destruction could terminate its child. There is no scan-output buffer or sensitive error capture. Its successful exit means the command returned successfully; completion still requires corroborating scan evidence. Failure after possible submission is outcome unknown, never an automatic retry.

Use Defender Operational event IDs 1000 (started), 1001 (finished), and 1002 (stopped), plus reported quick/full scan timestamps as observations. Query structured event XML, not localized message text, with a maximum of 128 recent events in a 24-hour window. Capture a pre-request event watermark. Pair events by scan ID and verify scan type when available. Missing IDs/schema, log rollover, inaccessible history, multiple candidate scans or timestamps alone cannot uniquely attribute completion to the request; report observed Windows activity and outcome unknown instead. Event-schema support must be validated by native Windows fixtures before claiming correlation works.

Protection status and scan observation have independent coverage/error states; unavailable logs do not erase valid protection readings. An unmatched historical start is not proof a scan is still running indefinitely. Show latest observed evidence with its time; fresh progress requires corroborating ongoing command/evidence, otherwise mark it unconfirmed and offer Windows Security.

No automatic elevation. An access-denied or policy-limited result provides the Windows Security handoff and explains that the operation could not be confirmed. Open a fixed Windows Security URI through the existing native URI-launch pattern, validating availability on Windows. If the handler is unavailable, provide a short instruction to open Windows Security from Start. Never accept arbitrary URLs from data.

## Scan ownership and shutdown

Defender performs the scan and any policy-configured remediation. Dekko neither deletes detected files nor restores/quarantines them itself. No stop-scan command is included in this milestone; users manage the scan in Windows Security.

Do not reuse the existing bounded_output helper for starting scans: it kills its child on timeout and is explicitly read-only. Closing during an outstanding scan command explains that Windows may continue scanning and offers Keep open or Close. On Close, stop UI observation and disconnect callbacks without terminating or waiting for the detached process. The child has no inherited app pipes or console and does not depend on Python threads remaining alive. Validate this with a harmless detached child on Windows, including the packaged executable; if parent/job-object lifetime restrictions prevent survival, disable direct scan capability in that environment and provide the Windows Security handoff. Never silently kill the scan helper or block the Qt event loop.

Restart does not replay commands or restore a scan request. It reads current Windows evidence afresh. No persistent scan queue, app activity history or detection details. No claim that this app can prevent externally scheduled Windows scans or coordinate all other antivirus activity.

## Failure behavior and boundaries

Unsupported OS/module, passive/disabled Defender, organization policy, permission denial, timeout, stale data and absent URI handler each get an actionable distinct state. No green protection indication from an empty/default response. Do not enable direct scans when required capability is unknown or unsupported; status/handoff can remain available.

Scope excludes offline/reboot scans, custom paths, automatic schedules, signature-update actions, protection toggles, exclusion management, third-party antivirus control and threat removal buttons. The approved security feature does not authorize scans on the user's computer during development.

## Verification and delivery

Unit tests cover schema/type/date parsing, partial status, denied/unsupported providers, bounded output, command whitelist, no shell interpolation, single-use confirmation, double click admission, uncertain submission and event-ID correlation including competing scans and log rollover.

Qt tests cover responsive telemetry, refresh coalescing/stale results, tab persistence, disabled launch states, long messages, confirmation cancel, process completion and close/detach behavior. Verify no scan command on construction, refresh, navigation or shutdown. Render the actual QML at compact and normal sizes and high DPI.

Windows CI validates read-only module/status availability without treating runner configuration as a universal platform guarantee. Use generated adapter/process/event fixtures for scan lifecycle; do not run full-machine scans or use malware samples in CI. A disposable Windows test environment must validate actual quick-scan event correlation, permission failure and close behavior before claiming live scan integration verified. Record any unavailable native validation explicitly and gate affected capability.

Run the full regression suite and Ruff, then Windows/Ubuntu CI and packaged startup checks. Publish meaningful commits on feature/security-defender with a draft PR targeting feature/messenger-sender; keep main stable. The existing Actions artifact quota can block download delivery independently of implementation/tests.

## Primary references checked October 22, 2026

- Get-MpComputerStatus: https://learn.microsoft.com/en-us/powershell/module/defender/get-mpcomputerstatus
- Start-MpScan, including QuickScan/FullScan and job semantics: https://learn.microsoft.com/en-us/powershell/module/defender/start-mpscan
- Defender scan-event semantics: https://learn.microsoft.com/en-us/defender-endpoint/troubleshoot-mdav-scan-issues
- Defender event IDs: https://learn.microsoft.com/en-us/defender-endpoint/troubleshoot-microsoft-defender-antivirus
- Windows URI-launch behavior: https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-default-app

These references establish supported command/event concepts, not proof that a particular machine grants access or that Dekko's adapter has been tested. Exact native event field mapping, URI availability and process lifetime are implementation validation gates.
