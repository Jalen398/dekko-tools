# Storage Cleaner Apps Design

Date: 2026-10-11
Status: proposed written specification; user approved the conversational direction.
Related: 2026-10-11-storage-explorer-design.md and its implementation plan.

## Intent and scope

Add Files & Folders | Apps within the existing Storage Cleaner workspace. Apps helps the user find large installed applications, see how recently they were opened where reliable evidence exists, and reclaim space through confirmed uninstalling. Retain the approved folder explorer, nested exclusions, largest-first ordering and preview semantics. Do not discard the in-progress inventory tests or weaken file protections.

This is a separate apps subsystem. The folder explorer's preview-only restriction remains unchanged: an Apps uninstall action never authorizes raw folder deletion. Figma updates remain deferred; use the approved compact JARVIS shell.

## User experience

The Apps view has Refresh, search, and size-descending ordering. Rows show app name, icon when available, publisher, size with an estimated/unknown label, and last-opened information. Unknown sizes sort last; ties use name and stable ID. Show exact bytes in details when available, while retaining the estimate label.

A last-used entry reads "Last recorded open: 12 days ago", with the exact local date and evidence source in details. Display Unknown when no supported, confidently matched record is available. Never infer usage from installation dates, file-access times, update times or the absence of evidence. Unsupported or unavailable history is not "never opened". No new continuous activity tracking is included.

Selecting an app shows its details and Uninstall when supported. Confirm the exact app identity and explain that the app's uninstaller controls removal and may remove its saved data. Do not promise Recycle Bin recovery. Launch one interactive uninstall at a time; the user completes any installer or Windows elevation prompts. Unsupported entries can offer Open Windows installed apps instead. No bulk uninstall, forced removal or leftover-folder cleanup.

Keep selection by stable identity across sorting and refresh. Preserve app and folder views while switching suites. Refresh must not erase a previous valid inventory when discovery fails; label stale results.

## Discovery and data contracts

Use a dedicated Windows discovery service with injected adapters for tests. Enumerate supported per-user and machine-installed desktop registrations across registry views and registered Store packages through supported Windows facilities. Discover only the current user's accessible scope without automatic elevation. Exclude system components from actionable results; dependencies/framework packages and protected entries cannot be uninstalled from this UI.

Immutable AppRecord fields include stable identity, installation scope, source, display name, publisher, optional icon reference, optional estimated bytes, optional last-recorded-open timestamp, usage provenance/confidence, and supported action descriptor. Separate display strings from native identifiers. Deduplicate by registration/package identity and scope, never by display name alone.

Registered app sizes are estimates, not guaranteed recoverable space. Missing size remains unknown; never guess a folder from the app name or recursively attribute shared program folders. Installed-app discovery is not a promise to find portable executables or all games hidden behind launchers.

Usage evidence lives behind a separate adapter. Research and test supported Windows sources and mappings before enabling each source. Ambiguous mappings, inaccessible sources, invalid/future timestamps and unsupported formats produce Unknown. This requirement permits partial coverage rather than fabricated dates.

## Uninstall boundary

Use a dedicated service separate from the metadata scanner and folder selection engine. Re-resolve the selected installation identity and supported uninstall action immediately before confirmation/launch; refuse stale or changed registrations.

Prefer structured platform identities and standard Windows management routes. Never execute an arbitrary registry command through a shell. Only validated, explicitly supported executable-and-argument forms may be launched directly; uncertain forms route to Windows installed apps. A later implementation plan must specify the supported forms and validation tests before direct launching is enabled.

Do not request silent removal or suppress prompts. Do not kill running applications, take ownership, disable security or manually remove program directories. Treat process exit as completion of the launcher, not proof that the app was removed. Re-query inventory after the user finishes and report Removed, Still installed, or Unable to verify. Installer cancellation is not success.

Before and after measurements may show observed free-space change on relevant volumes when available. Label it as observed and affected by other activity, not exact space reclaimed by this app. Unknown measurements remain unknown.

## Integration and responsiveness

Create apps models, Windows discovery and usage adapters, an uninstall service, a persistent Qt bridge and virtualized Apps QML view. Keep filesystem inventory models independent.

Run discovery and usage collection off the UI thread with bounded result delivery, cancellation and generation checks. App metadata refresh must not block telemetry. Do not allow a Dekko file scan and a Dekko-initiated uninstall to overlap: disable uninstall during scans, and block new scans during an active uninstall flow. This coordination does not grant permission to cancel another tool's work. Do not launch or resume uninstalling automatically after restart.

Store no app usage history or installed-app list in settings or logs. Keep inventory in memory; log generic operation outcomes without sensitive command lines. User settings may retain view preferences only. Validate icon sources and tolerate missing icons with a built-in fallback.

## Verification criteria

- Desktop/Store fixtures, user/machine scopes, registry views, duplicate names and missing metadata.
- Numeric largest-first sorting with unknowns last, stable selection and search.
- Estimate labels; no equation of summed estimates with recoverable disk space.
- Usage matching, relative/local date formatting and Unknown for missing/ambiguous evidence.
- Confirmation cancellation produces zero launches; changed identities are rejected.
- Protected/system entries and unsupported uninstall forms cannot launch.
- Literal argument handling and malicious command fixtures never invoke a shell.
- Removal is verified by refreshed identity, including cancelled installers and launcher-only exit.
- Scan/uninstall mutual exclusion, stale worker results, responsive telemetry and safe shutdown.
- Existing folder explorer behavior remains intact.
- Compact layout and DPI renders, Windows native discovery checks, packaged startup verification.
- Interactive uninstall testing uses a disposable test app on a Windows test environment, never the user's apps without a specific confirmation.

## Delivery and boundaries

Implement in stages: read-only inventory and sizes; best-effort usage; Qt Apps view; confirmed supported uninstall flow; Windows verification and preview. Keep GitHub as the source of truth and main stable. Do not claim uninstalling or historical usage works until its applicable tests and Windows checks pass.

The existing folder scanner is already approved for implementation. This written Apps addition requires user review under the requested Superpowers workflow before its implementation plan is written.

