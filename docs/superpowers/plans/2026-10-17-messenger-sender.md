# Messenger Sender Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Integrate the supplied sender.py into Dekko Tools' Messenger Sender tab with reviewed, sequential text/image submission.

**Architecture:** Separate immutable batch records, browser adaptation, batch service, a single browser-owner worker and a Qt bridge. QML holds no browser objects; changing tabs retains bridge state. Preserve the existing PC Tools services and close coordination.

**Tech Stack:** Python 3.12, existing pinned PySide6, Playwright with installed Microsoft Edge, pytest/pytest-qt, Ruff, Windows PyInstaller.

**Spec:** docs/superpowers/specs/2026-10-15-messenger-sender-design.md (approved October 17).

## Global Constraints

- Load up to 30 chats. Discovery does not verify group membership; use the label chats.
- One text message and/or one image, composed separately per selected chat, not forwarded.
- At most one automated submission attempt per normalized recipient per reviewed batch. No automatic retries or Enter fallback after a click attempt.
- Manual login in a visible dedicated Edge profile. No browser action or send at startup.
- Freeze recipients, message and image bytes before explicit Send to N chats confirmation.
- Uncertain submission stops the batch; remaining recipients are not started.
- No real messages during development without separate explicit recipient/content authorization.
- Main and the storage PR remain unchanged. Work on feature/messenger-sender.
- Browser profiles, message contents, recipient names and staged images never enter Git or general logs.

## Review Focus

- Equivalent Messenger/Facebook links and hostile URL lookalikes must not duplicate or redirect recipients: Task 1.
- An image replaced after review must not change transmitted bytes; a second app instance must not lose its staged files: Task 2.
- Navigation or a pre-existing draft during composer preparation must block submission: Task 3.
- A click timeout after actual submission must never trigger fallback or advance to another chat: Tasks 2–3.
- Closing while browser work is active, including simultaneous Recovery work, must settle both owners without freezing Qt: Tasks 4–5.

## File boundaries

Create services/messenger_models.py for records/URL identity; services/messenger_service.py for review and batches; services/messenger_browser.py for browser automation; services/messenger_selectors.py for DOM locator helpers; core/messenger_worker.py for ownership; bridge/messenger.py for UI state. All paths are beneath src/dekko_tools unless stated otherwise.

Create ui/pages/Messenger.qml, MessengerReview.qml and MessengerResults.qml. Modify app.py, core/navigation.py and ui/Main.qml for composition only. Packaging and dependency changes belong to Task 6. Keep the uploaded original unchanged and document adapted functions in docs/messenger-validation.md.

## Task 1: Conversation identities and immutable records

**Files:** services/messenger_models.py; tests/test_messenger_models.py.

**Interfaces:** frozen Chat(key: str, name: str, url: str); Attachment(name: str, mime: str, data: bytes); Batch(token: str, revision: int, chats: tuple[Chat, ...], message: str, attachment: Attachment | None); SendResult(key: str, status: str, reason: str). normalize_chat(url: str, name: str) -> Chat; unique_chats(chats: tuple[Chat, ...]) -> tuple[Chat, ...].

- [ ] Write tests asserting messenger.com/t/123 and www.facebook.com/messages/t/123 share key 123; normalize to https://www.messenger.com/t/123. Preserve supported alphanumeric identifiers without decoding separators. Reject non-HTTPS, credentials, ports, lookalike hosts, inbox paths, encoded path separators and empty IDs. Allow exact messenger.com/www.messenger.com and facebook.com/www.facebook.com hosts only.
- [ ] Run `python -m pytest tests/test_messenger_models.py -q`; observe missing-interface failure.
- [ ] Implement records and URL parser. Strip query/fragment only after validating host/path. Deduplicate by key, preserving first occurrence and order. Empty display names fall back to the key.
- [ ] Run the model tests; expect pass. Commit `feat: define Messenger conversation and batch records`.

## Task 2: Frozen review and sequential batch service

**Files:** services/messenger_service.py; tests/test_messenger_service.py.

**Interfaces:** BrowserPort.open(cancel), discover(cancel) -> tuple[Chat, ...], current_chat() -> Chat, prepare(chat, message, attachment, cancel) -> None, submit_once(chat) -> None, observe_submission(chat, cancel) -> bool, close(). MessengerService(browser: BrowserPort); review(chats, message, attachment, revision) -> Batch; invalidate() -> None; execute(batch: Batch, cancel: Event, emit: Callable[[SendResult], None]) -> tuple[SendResult, ...]; close() -> None. load_attachment(path: Path) -> Attachment.

- [ ] Write service tests using a recording BrowserPort fake. Assert one ordered submit per deduplicated key, consumption of review tokens, rejection of stale tokens, empty batch/content rejection and not-started results on pre-set cancellation. Assert any submit exception or false observation yields uncertain and prevents subsequent prepare/submit calls. A prepare exception is failed-before-submission and stops the batch with the rest not started.
- [ ] Write attachment tests asserting bytes remain equal to the reviewed bytes after replacing the source file. Enforce a 20 MiB application limit; accept decoded PNG/JPEG/WebP/GIF only, using bounded Qt image-reader validation. Do not claim this is Messenger's service limit. Reject unreadable, oversized or undecodable input without creating a review.
- [ ] Run `python -m pytest tests/test_messenger_service.py -q`; confirm expected failures.
- [ ] Implement service review ownership and sequential execution. Mark attempted before submit_once; never retry it. Cancellation after an attempt continues bounded observation so results distinguish submitted from uncertain. Use immutable bytes with Playwright's in-memory file payload instead of shared staging files; this fulfills frozen-image semantics without disk cleanup or cross-instance races.
- [ ] Run service/model tests; expect pass. Commit `feat: add reviewed Messenger batch execution`.

## Task 3: Adapt the supplied Edge browser routines

**Files:** services/messenger_browser.py; services/messenger_selectors.py; tests/test_messenger_browser.py; tests/fixtures/messenger.html.

**Interfaces:** MessengerBrowser(profile: Path) implements BrowserPort from Task 2. Selectors expose conversation_scope(page), composer(scope), send_control(scope), attachment_input(scope), attachment_ready(scope), attachment_clear(scope). Ambiguous or absent required elements raise an explanatory error; no generic fallback textbox/send key.

- [ ] Write controlled page/locator tests plus a local HTML fixture for sidebar virtualization, unique composer/send controls, attachment preview, foreign blob images, stale drafts and conversation replacement. Assert ambiguous controls and mismatched current URL prevent a submit. Assert one click call even if it times out after recording a submission. Assert missing composer during observation is not success.
- [ ] Run `python -m pytest tests/test_messenger_browser.py -q`; observe expected failures.
- [ ] Adapt read_chat_links, extract_chat_name, sidebar scrolling, composer waiting and tab reuse from uploaded sender.py. Import sync_playwright lazily in open(). Own Playwright/context/page on the caller worker thread. Open persistent context with channel msedge, headless false and the current-user data directory profile. Reopen if the context/page was closed. Never close unrelated browser windows.
- [ ] Bound discovery to 30 unique chats, 80 scroll attempts and 7 consecutive no-new-chat attempts. Bound navigation to 30 seconds, preparation to 15 seconds and observation to 25 seconds; cancellation is checked between calls/polls. Return partial results with an honest status rather than claiming all chats were found.
- [ ] Scope controls to a unique conversation/composer region; verify the expected normalized key after navigation and immediately before click. Reject nonempty drafts/pre-existing attachments. Insert multiline text without Enter. Require composer-associated attachment readiness before click. A single enabled unique Send control is the only submission path.
- [ ] Observation requires expected conversation key, present empty composer and cleared staged attachment for three consecutive polls. Return only submitted evidence, never delivered/read. Failed or ambiguous evidence returns false. Sanitize exceptions before forwarding them to the UI.
- [ ] Run the browser tests including local fixture execution; expect pass. Document exact selectors and fixture limits. Commit `feat: adapt Messenger browser discovery and submission`.

## Task 4: Browser worker and Qt bridge

**Files:** core/messenger_worker.py; bridge/messenger.py; tests/test_messenger_worker.py; tests/test_messenger_bridge.py.

**Interfaces:** MessengerWorker(factory); submit(operation) -> str; cancel(); request_close() -> bool; shutdown(); finished(task, result), failed(task, reason), progress(task, result) signals. Factory returns MessengerService, constructed and closed on the single non-daemon worker. MessengerBridge(worker) exposes chatModel, resultModel, reviewModel, busy, state, notice, selectedCount, message, imageName, imagePreview, reviewVisible, reviewMessage, reviewCount. Slots openMessenger(), loadChats(), addCurrentChat(), setSearch(text), setChecked(key, checked), selectVisible(checked), setMessage(text), setImage(url), clearImage(), prepareReview(), cancelReview(), confirmSend(), cancel(), request_close(), shutdown().

- [ ] Write thread-identity tests proving construction, commands and close share one non-Qt thread. Assert concurrent submissions are rejected, command capacity is bounded, terminal delivery permits immediate next submission, and request_close returns promptly during active work while actual teardown waits.
- [ ] Write bridge tests asserting new chats unchecked, filtered select/clear affects visible rows only, hidden selections contribute to count, duplicates merge, edits invalidate review, confirm is consumed once, result records retain recipient identity and switching views cannot trigger sends.
- [ ] Run `python -m pytest tests/test_messenger_worker.py tests/test_messenger_bridge.py -q`; observe expected failures.
- [ ] Implement worker admission before queued work; release it before terminal signals. Keep the service and all browser objects owned by that worker. Implement bridge revisions and immutable command snapshots; do not read Qt properties from worker lambdas. Worker handles file reading/image preparation off the GUI thread. Clear selected recipients after batch completion; never auto-resume.
- [ ] Run all Messenger tests; expect pass. Commit `feat: connect Messenger worker and UI state`.

## Task 5: Native Messenger workspace and shared shutdown

**Files:** ui/pages/Messenger.qml; ui/pages/MessengerReview.qml; ui/pages/MessengerResults.qml; app.py; core/navigation.py; ui/Main.qml; tests/test_messenger_ui.py; tests/test_shutdown.py.

**Interfaces:** Controller.messengerTools returns the persistent MessengerBridge. Messenger.qml requires messenger. Main.qml selects this component only for suite messenger; minecraft remains futureSuite. Controller.requestClose() and _finish_close() wait for both recoveryTools and messengerTools; shutdown joins both.

- [ ] Write QML tests asserting messengerResults loads without warnings, browser-open count remains zero until explicit action, suite switching preserves selection/draft and PC tool state, long review content scrolls and controls remain reachable at 680x360. Assert close stays responsive with both workers blocked on bounded fake actions and only completes once both settle.
- [ ] Run `python -m pytest tests/test_messenger_ui.py tests/test_shutdown.py -q` with QT_QPA_PLATFORM=offscreen and QT_QUICK_BACKEND=software; observe expected failures.
- [ ] Implement Open Messenger, Load chats, Add current chat, search, Select visible/Clear visible, unchecked chat rows with names/URLs, multiline editor, one-image picker/preview, review and results. Disable conflicting controls while busy. Render all user strings as plain text. Review shows every selected recipient and full text/image, followed by Send to N chats; expose Stop during a batch.
- [ ] Integrate lazy worker/service startup and combined close coordination. Tab changes perform no browser operations. Add missing-Edge/dependency guidance confined to Messenger.
- [ ] Run the complete suite with offscreen/software Qt and Ruff; inspect 100%/150%/200% workspace renders. Commit `feat: integrate native Messenger Sender workspace`.

## Task 6: Windows packaging and delivery

**Files:** requirements.txt; requirements-dev.txt; pyproject.toml; .github/workflows/build-windows.yml; packaging/launch.py; src/dekko_tools/messenger_fixture_check.py; tests/test_messenger_packaging.py; README.md; docs/messenger-validation.md.

**Interfaces:** `DekkoTools.exe --messenger-fixture-check` executes a local synthetic fixture only, validates bundled Playwright driver discovery, and returns nonzero on failure. It must never access a real Messenger session or send externally.

- [ ] Add a failing packaged-fixture test covering driver startup plus local composer readiness, one submission attempt and uncertain-stop behavior. Keep the harness callable with an existing QApplication in tests and standalone in the executable.
- [ ] Verify official Playwright Python installation/threading/PyInstaller guidance and resolve a compatible exact Playwright/pyee/greenlet pin. Record versions and package collection changes; do not silently upgrade existing Qt dependencies. Bundle the driver with PyInstaller; use installed Edge without a browser download at app startup.
- [ ] Run full Linux/Windows CI and Ruff. Build on Windows; run packaged fixture and offscreen startup checks. If a runner lacks Edge, fail the browser acceptance gate explicitly instead of reporting it passed. Report local environment crashes separately from successful CI evidence.
- [ ] Document source-script provenance, manual login, selecting chats versus groups, no automatic retry, submitted versus delivered, Windows requirements and live-selector limitations. Keep all profiles/content out of repository and artifacts.
- [ ] Obtain one final independent review following the selected execution workflow, resolve material findings and rerun affected checks. Record evidence for the exact packaged commit.
- [ ] Commit and push tested milestones to feature/messenger-sender, create a draft PR against feature/storage-explorer and deliver the verified Windows artifact link. Do not merge. Live user-account messaging remains untested unless separately authorized.

## Self-review and handoff

Spec coverage: workflow and identities Tasks 1/4/5; immutable content and no-repeat execution Task 2; browser readiness and evidence Task 3; ownership/close Tasks 4/5; packaging/privacy/acceptance Task 6. In-memory attachment bytes replace disk staging without changing reviewed-content behavior. Task interfaces share Batch, Chat, Attachment and SendResult records. All five review-focus conditions have explicit owning tests.

Recommended execution: native inline implementation, followed by one independent final review. The six tasks share strict interfaces, so one implementer avoids coordination overhead while the final review checks recipient and submission boundaries. Written-plan approval is pending; no Messenger product code has been changed yet.
