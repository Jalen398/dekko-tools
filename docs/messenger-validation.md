# Messenger Sender validation

The user-supplied `sender.py` was adapted, not imported: its Tkinter module startup is excluded. The original upload is unchanged.

| Supplied routines | Native integration |
| --- | --- |
| normalize_chat_url | Strict host/path parser and canonical conversation identity in messenger_models |
| read_chat_links, extract_chat_name, find_chat_scroll_element, collect_30_chats | Bounded sidebar discovery in MessengerBrowser.discover |
| browser_worker, open_messenger | One browser-owner thread and visible dedicated persistent Edge context |
| find_message_box, wait_for_composer, find_file_input, wait_for_attachment | Scoped selectors and bounded preparation |
| send_to_chat, click_send_button, wait_until_sent | Single-attempt submission and conservative UI observation; Enter fallback removed |
| GUI selection, confirmation and results functions | Persistent Qt bridge, immutable review and native QML |

## Runtime and controls

Pinned Playwright 1.64.0, pyee 14.0.0 and greenlet 3.5.6; existing Qt pins are unchanged. The Windows build collects Playwright including its driver. It uses installed Microsoft Edge through `msedge`, with no startup browser download. References consulted: [library/threading and packaging](https://playwright.dev/python/docs/library), [browser channels](https://playwright.dev/python/docs/browsers).

The current English DOM contract requires one visible `[role="main"]`, one visible `[contenteditable="true"][role="textbox"]`, and one enabled visible `[aria-label="Send"]`. Attachment controls are limited to the composer's nearest ancestor containing a file input. Readiness requires composer-associated Remove attachment/photo/image controls. Preparation hashes the staged browser File against the frozen image bytes and binds the exact document, composer, Send element, File object and sole attachment control. Submission rechecks those identities and content, then dispatches one DOM click in the same synchronous JavaScript task; it has no locator auto-wait or fallback. If the website ignores DOM dispatch, the result remains uncertain and stops. If Messenger clears its file input or replaces the controls after preparation, the guard fails closed. Other locales or redesigned Messenger markup may fail closed. Navigation is bounded to 30 seconds, preparation waits to 15 seconds, observation to 25 seconds; cancellation is checked between actions, not by interrupting an in-flight browser call.

Recipients, text and image bytes are frozen in memory. No shared disk staging is used. Images are limited to 20 MiB encoded and 40 megapixels decoded; these are application limits. Source file replacement after selection cannot alter the retained bytes. Profiles and real chat content are excluded from Git and general application logs.

## Evidence and limits

- Model/service checks cover hostile URL forms, equivalent aliases, single-use review, ordered submissions, immutable images, malformed/oversized input, cancellation and stop on uncertainty.
- Worker/bridge checks cover owner-thread lifecycle, immediate admission after completion, filtered selections, double confirmation, cancelled review results, and simultaneous Recovery/Messenger shutdown.
- Browser checks cover wrong conversation, changed document/composer/Send control, replaced or additional attachment, changed draft, missing composer, failed-open cleanup, closed-context reopen and a click that times out after one attempt.
- `--messenger-fixture-check` opens headless Edge with a temporary profile and intercepts all page traffic with generated HTML. It checks text/image preparation, single attempt, existing drafts, ambiguous composers, foreign history blobs and uncertain-stop behavior. It never opens a signed-in user profile or sends externally.
- Offscreen QML tests load the tab and preserve draft state across suite changes. Synthetic 30-recipient/40-line review renders were inspected at 680×360 logical pixels at 100%, 150% and 200% scaling. Content scrolls vertically; no browser is started.
- The local full test process encounters a Qt segmentation fault in Recovery UI; isolated Messenger tests pass. This is recorded separately from clean-runner CI, not counted as a local full-suite pass. The screenshot harness now explicitly destroys its QML engine before its backend; subsequent captures have no teardown warnings.
- Windows/Linux CI and packaged acceptance results will be attached to draft PR #6 for the exact delivered commit. No preview is accepted based only on unit tests.

**Live Messenger selectors and real delivery remain unverified.** Synthetic fixtures verify the adapter contract, not Meta's current UI or server behavior. Initial user validation should use an explicitly reviewed intended recipient and content. No real-account messages were sent during implementation. Submitted is UI evidence only; uncertain outcomes require manual inspection and never trigger retries.


## Independent review

One independent review found two material issues: navigation could retarget an auto-waiting locator, and an attachment-presence boolean did not establish reviewed-image identity. Both were replaced by the bound DOM state and synchronous guard described above. Regression tests execute the actual guard in a synthetic JavaScript DOM, while the isolated Edge fixture exercises document/control replacement and image replacement/addition.

Known pre-click rejections are **failed**: missing preparation, conversation verification failure before evaluating the submission script, or an explicit false return from the atomic guard. These use a dedicated `SubmissionRejected` exception. Exceptions from script evaluation (including timeouts and ordinary ValueError) remain **uncertain**, since a click may already have occurred. Both outcomes stop the batch, consume confirmation and leave remaining chats **not started**; neither retries. Prepared browser handles are disposed even when preparation is missing or mismatched.

Review scope exclusions remain explicit: no live Messenger compatibility/delivery judgment, no independent Windows rerun by the reviewer, no diagnosis of the local Recovery Qt crash, and no claim of line-for-line fidelity to the original Tkinter script. The coordinator separately verified packaged checks and documented the adapted routines.
