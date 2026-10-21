"""Edge automation adapted from the user's sender.py; owned by one worker."""

import time
from hashlib import sha256
from urllib.parse import urlsplit
from .messenger_models import normalize_chat
from . import messenger_selectors as dom
from .messenger_submission import CAPTURE, GUARDED_SUBMIT, SubmissionRejected


class MessengerBrowser:
    def __init__(self, profile):
        self.profile = profile
        self.playwright = self.context = self.page = None
        self._prepared = None
        self._had_attachment = False
        self._prepared_state = None

    def open(self, cancel):
        self._check_cancel(cancel)
        from playwright.sync_api import sync_playwright

        if self.playwright is None:
            self.playwright = sync_playwright().start()
        try:
            pages = self.context.pages if self.context else []
            if not pages:
                if self.context:
                    self.context.close()
                self.profile.mkdir(parents=True, exist_ok=True)
                self.context = self.playwright.chromium.launch_persistent_context(
                    str(self.profile),
                    channel="msedge",
                    headless=False,
                    viewport={"width": 1280, "height": 850},
                    timeout=30000,
                )
                pages = self.context.pages
            valid = [
                p
                for p in pages
                if urlsplit(p.url).hostname
                in {"messenger.com", "www.messenger.com", "www.facebook.com", "facebook.com"}
            ]
            self.page = (valid or [p for p in pages if p.url == "about:blank"] or [self.context.new_page()])[
                0
            ]
            self.page.set_default_timeout(5000)
            if not valid:
                self.page.goto("https://www.messenger.com/", wait_until="domcontentloaded", timeout=30000)
            self.page.bring_to_front()
        except Exception:
            if self.context:
                try:
                    self.context.close()
                except Exception:
                    pass
            self.context = self.page = None
            raise ValueError(
                "Could not open Edge. Install Microsoft Edge, close any other Dekko Messenger window, then try again."
            ) from None
        return "Messenger opened. Sign in in Edge, then load chats."

    @staticmethod
    def _check_cancel(cancel):
        if cancel.is_set():
            raise ValueError("Stopped.")

    def _page(self):
        if self.page is None or self.page.is_closed():
            raise ValueError("Open Messenger first.")
        return self.page

    def current_chat(self):
        page = self._page()
        title = page.title().replace("| Messenger", "").replace("Messenger |", "").strip()
        return normalize_chat(page.url, title)

    def discover(self, cancel):
        page = self._page()
        found, stale = {}, 0
        for _ in range(80):
            self._check_cancel(cancel)
            previous = len(found)
            links = page.locator('a[href*="/t/"]')
            for item in links.evaluate_all(
                '(els) => els.map(el => ({url: el.href, name: (el.innerText || el.textContent || "").trim().split("\\n")[0]}))'
            ):
                try:
                    chat = normalize_chat(item["url"], item["name"])
                    found.setdefault(chat.key, chat)
                except ValueError:
                    continue
                if len(found) >= 30:
                    return tuple(found.values())
            stale = stale + 1 if len(found) == previous else 0
            if stale >= 7 or links.count() == 0:
                break
            links.last.scroll_into_view_if_needed(timeout=3000)
            links.first.evaluate("""el => {
                let node = el.parentElement;
                while (node && node !== document.body) {
                    if (node.scrollHeight > node.clientHeight + 100 && node.clientHeight > 200) {
                        node.scrollTop += Math.max(350, node.clientHeight * .75); return;
                    }
                    node = node.parentElement;
                }
            }""")
            page.wait_for_timeout(700)
        return tuple(found.values())

    def _verify(self, chat):
        if normalize_chat(self.page.url, "").key != chat.key:
            raise ValueError("Conversation changed. Nothing else will be sent.")

    def _scope(self):
        return dom.conversation_scope(self._page())

    def _send_control(self):
        return dom.send_control(self._scope())

    def _discard_prepared(self):
        state, self._prepared_state = self._prepared_state, None
        self._prepared = None
        if state is not None:
            try:
                state.dispose()
            except Exception:
                pass

    def prepare(self, chat, message, attachment, cancel):
        self._discard_prepared()
        self._check_cancel(cancel)
        page = self._page()
        page.goto(chat.url, wait_until="domcontentloaded", timeout=30000)
        deadline = time.monotonic() + 15
        while True:
            self._check_cancel(cancel)
            self._verify(chat)
            try:
                box = dom.composer(self._scope())
                break
            except ValueError:
                if time.monotonic() >= deadline:
                    raise
                page.wait_for_timeout(250)
        scope = self._scope()
        if box.inner_text().strip() or not dom.attachment_clear(scope):
            raise ValueError("This conversation already has a draft. Review it in Edge first.")
        if message:
            box.fill(message, timeout=5000)
        self._had_attachment = attachment is not None
        if attachment:
            dom.attachment_input(scope).set_input_files(
                {"name": attachment.name, "mimeType": attachment.mime, "buffer": attachment.data},
                timeout=15000,
            )
            deadline = time.monotonic() + 15
            while not dom.attachment_ready(self._scope()):
                self._check_cancel(cancel)
                self._verify(chat)
                if time.monotonic() >= deadline:
                    raise ValueError("Image preview did not appear. Nothing was sent.")
                page.wait_for_timeout(250)
        self._check_cancel(cancel)
        self._verify(chat)
        scope = self._scope()
        expected_href = page.url
        self._verify(chat)
        self._prepared_state = page.evaluate_handle(
            CAPTURE,
            [
                dom.composer(scope).element_handle(),
                self._send_control().element_handle(),
                dom.composer_region(scope).element_handle(),
                dom.attachment_input(scope).element_handle() if attachment else None,
                dict(href=expected_href, message=message, image=attachment is not None,
                     digest=sha256(attachment.data).hexdigest() if attachment else ""),
            ],
        )
        self._prepared = chat.key

    def submit_once(self, chat):
        try:
            if self._prepared != chat.key or self._prepared_state is None:
                raise SubmissionRejected("Conversation was not prepared or was already attempted.")
            self._prepared = None
            try:
                self._verify(chat)
            except Exception as error:
                # The guarded script has not been invoked, so no click is possible.
                raise SubmissionRejected("Could not verify the prepared conversation.") from error
            if not self._prepared_state.evaluate(GUARDED_SUBMIT):
                raise SubmissionRejected("Prepared conversation or reviewed payload changed. Nothing was sent.")
        finally:
            self._discard_prepared()

    def observe_submission(self, chat, cancel):
        deadline, stable = time.monotonic() + 25, 0
        while time.monotonic() < deadline:
            self._verify(chat)
            scope = self._scope()
            clear = not dom.composer(scope).inner_text().strip()
            clear = clear and dom.attachment_clear(scope)
            stable = stable + 1 if clear else 0
            if stable >= 3:
                return True
            self.page.wait_for_timeout(300)
        return False

    def close(self):
        self._discard_prepared()
        try:
            if self.context:
                self.context.close()
        finally:
            self.context = self.page = None
            if self.playwright:
                self.playwright.stop()
                self.playwright = None
