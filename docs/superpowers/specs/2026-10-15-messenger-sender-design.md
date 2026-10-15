# Messenger Sender integration

Date: 2026-10-15
Status: conversational design approved; written specification ready for review.
Source: user-uploaded sender.py, October 14, 2026.
Branch: feature/messenger-sender, based on the verified storage-cleanup fixes.

## Outcome

Integrate the user's existing Edge/Playwright sender into Dekko Tools' Messenger Sender workspace. The user chooses conversations, writes one message and/or selects one image, reviews the exact recipients and content, and starts one sequential batch. The message is composed separately in each conversation, not forwarded. Keep the existing PC Tools workspace and storage fixes.

The approved scope includes loading up to 30 chats, search, selection, adding the current conversation, duplicate prevention, text and images, recipient/content review, one browser worker, cancellation, individual results, and no automatic retry of uncertain sends. Discovery returns conversations, not verified groups: the UI must call them chats and show names plus conversation URLs. It must not claim that all returned entries are group chats.

## Approach and alternatives

Use a native QML workspace with a Python bridge and a browser service adapted from the supplied script. This preserves its useful discovery and Edge behavior while fitting the existing app, allowing tests without opening Messenger, and removing Tkinter globals.

Launching the original Tkinter script as another window would retain two UIs and make shutdown/results hard to coordinate. Rebuilding around a different messaging library would abandon the supplied browser implementation and introduce a separate authentication model. Neither alternative is selected.

## User workflow

1. Open Messenger starts a visible, dedicated Edge profile only when clicked. The user signs in manually. Reuse a valid Messenger tab; otherwise reuse its blank tab or create one. Closing Edge is recoverable through Open Messenger.
2. Load chats reads and scrolls the sidebar until 30 distinct conversation identities are found or bounded attempts finish. Show partial discovery honestly. Add current chat adds the conversation currently open in the dedicated browser. Both operations leave new rows unchecked.
3. Search filters names and URLs without discarding selected rows. Select visible and Clear visible affect only the filtered rows. Show the total selection count, including hidden selections. Deduplicate by normalized conversation identity, including equivalent supported Facebook/Messenger URL forms.
4. Compose supports multiline text and one local image. Display the selected filename and a bounded image preview. At least text or image is required.
5. Review freezes the selected recipients, full message and image contents. Display all recipients with names and URLs, plus the complete content and an explicit Send to N chats button. Editing recipients or content invalidates the review. Confirm consumes it once, preventing double-click replay.
6. Sending disables conflicting browser/discovery/edit commands. Show the current chat, progress and per-chat outcomes. Stop cancels remaining chats; it cannot retract a message already submitted. An uncertain submission stops the batch for manual inspection and leaves remaining entries not started.
7. Results distinguish submitted (UI evidence), failed before submission, uncertain after a submission attempt, and not started. Never label composer clearing alone as delivered or read. Starting a new batch requires fresh selection/review; reopening the app does not resume a batch.

## Components and ownership

- services/messenger_models.py: immutable Chat, reviewed batch, attachment and result records; strict URL normalization and validation.
- services/messenger_browser.py: adaptation of supplied discovery, tab selection, composer, attachment and submission routines. Imports Playwright lazily so missing browser support cannot break PC Tools startup.
- services/messenger_service.py: batch validation, frozen attachment staging, ordered processing and cancellation boundaries.
- core/messenger_worker.py: one non-daemon browser-owner thread. Playwright startup, all page/context calls and shutdown occur on that thread. A bounded command queue and admission lock prevent overlapping commands. Release admission before delivering terminal Qt signals, following the corrected recovery-worker pattern.
- bridge/messenger.py: Qt properties, chat/result models, selection, review revisions and worker signal routing. UI mutations happen on the Qt thread; workers emit immutable results.
- ui/pages/Messenger.qml and focused components: native suite controls, review and results. Switching suites preserves state and never triggers a browser action or send.
- app.py and navigation.py: lazy service lifecycle and suite availability, with close coordination alongside Recovery.

Do not import the original script as a module: its module-level Tkinter startup would execute immediately. Adapt the relevant functions explicitly, recording provenance in repository documentation. Keep the uploaded original unchanged.

## Browser behavior and failure handling

Accept only HTTPS URLs on exact supported Messenger/Facebook hosts with a recognized conversation path and nonempty conversation identifier. Reject credentials, lookalike hosts and generic inbox URLs. Verify the active conversation identity after navigation and immediately before submission. An existing draft or ambiguous composer blocks that recipient; do not append to or erase the user's draft silently.

Use a unique, visible, enabled composer and Send control scoped to the conversation. Attachment readiness must be associated with the composer; arbitrary blob images elsewhere are not evidence. A readiness timeout prevents submission. Preserve message newlines without using Enter to type text.

Perform at most one send action per recipient in a batch. Do not use the original Enter fallback after an attempted click: a timeout can occur after a successful click. Record an attempted submission before invoking it; errors afterward are uncertain. Check conversation identity while observing the post-send UI. Composer clearing can support a submitted result only in the expected conversation with a still-present composer and the staged attachment cleared; it does not prove server delivery. If selectors are ambiguous or evidence cannot be obtained, stop and explain what needs manual checking.

Poll using bounded timeouts, check cancellation between browser steps and recipients, and never continue to the next recipient after uncertain submission. Closing the app requests cancellation, lets the current bounded action settle, closes the dedicated context on its owner thread, and only then exits. Never kill an unrelated Edge process.

## Local data and packaging

Store the dedicated browser profile under the current user's DekkoTools data directory, outside the repository and installed executable folder. Do not auto-import cookies or an existing profile. Login stays in the visible browser. Exclude browser profiles, sessions, staged attachments and private message data from Git, test artifacts and logs.

Stage a bounded copy of the selected image for the review so the transmitted bytes cannot change after confirmation. Clean owned staging files after cancellation/completion and clear stale owned staging files at the next startup. The result list remains in memory; do not persist message text or chat names in general application logs.

Use installed Microsoft Edge through Playwright's msedge channel. Pin a verified Playwright version and its required Python dependencies during implementation. Include its driver in the Windows package; no automatic browser download, login or send at startup. Explain missing Edge or launch errors in the Messenger workspace while leaving PC Tools operational.

## Verification and acceptance

Automated checks cover URL rejection/normalization, duplicate chat aliases, filtered selection, immutable review and image bytes, stale-review invalidation, single-use confirmation, sequential ordering, cancellation, timeout before/after submission, no fallback/retry after an attempt, uncertain-stop behavior, exact recipient identity checks, browser reopening, worker thread ownership and shutdown.

QML checks cover loading the workspace, narrow layouts, multiline review content and long recipient lists. Fixture browser pages exercise discovery/composer/attachment state changes without external messaging. The Windows build must validate Playwright driver availability and packaged startup without opening a signed-in service.

Live Messenger selectors and real delivery require user-run validation in the user's Edge session. Do not claim they were verified by fixture tests. No messages to real people will be sent during development without separate explicit authorization for the recipients and content.

## Scope boundaries

No scheduling, background auto-send, account rotation, forwarding, multiple attachments, password entry, automatic retries, or guarantees of exactly-once network delivery. The guarantee is at most one automated submission attempt per normalized recipient per reviewed batch. A deliberate later batch can send the same content again after fresh review.

Implementation must remain on the feature branch. GitHub is the source of truth; preserve main and the storage PR. Deliver a new Windows preview only after its stated checks pass, with live-service limitations reported plainly.
