"""Local generated browser checks. All requests are intercepted; no real messages."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import base64
from .services.messenger_browser import MessengerBrowser
from .services.messenger_models import Attachment, normalize_chat
from .services.messenger_service import MessengerService
from .services import messenger_selectors as dom

HTML = """<!doctype html><html><body>
<a href="https://www.messenger.com/t/1">Fixture one</a>
<a href="https://www.facebook.com/messages/t/1">Same fixture</a>
<a href="https://www.messenger.com/t/2">Fixture two</a>
<main role="main"><div id="compose">
<div role="textbox" contenteditable="true"></div>
<input id="upload" type="file" accept="image/*">
<div id="preview"></div>
<button aria-label="Send" onclick="window.sends=(window.sends||0)+1;document.querySelector('[role=textbox]').textContent='';document.getElementById('preview').innerHTML=''">Send</button>
</div></main><script>
document.getElementById('upload').onchange = () => {
 const button = document.createElement('button');
 button.setAttribute('aria-label', 'Remove attachment');
 document.getElementById('preview').appendChild(button);
};
</script></body></html>"""


def fixture_handler(html):
    def handle(route, request=None):
        route.fulfill(status=200, content_type="text/html", body=html)

    return handle


def run_check(channel="msedge"):
    from playwright.sync_api import sync_playwright

    with TemporaryDirectory(prefix="dekko-messenger-fixture-") as temp, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel, headless=True)
        try:
            page = browser.new_page()
            page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html", body=HTML))
            page.set_default_timeout(1000)
            adapter = MessengerBrowser(Path(temp))
            adapter.page = page
            chat = normalize_chat("https://www.messenger.com/t/1", "Fixture one")
            cancel = Event()
            adapter.prepare(chat, "hello\nworld", None, cancel)
            assert page.locator('[role="textbox"]').inner_text() == "hello\nworld"
            adapter.submit_once(chat)
            assert adapter.observe_submission(chat, cancel)
            assert page.evaluate("window.sends") == 1
            try:
                adapter.submit_once(chat)
            except ValueError:
                pass
            else:
                raise AssertionError("Repeated submission admitted")
            # A message-history blob is never attachment readiness.
            page.evaluate("""() => {
                const img = document.createElement('img');
                img.src = URL.createObjectURL(new Blob(['foreign']));
                document.querySelector('main').prepend(img);
            }""")
            assert not dom.attachment_ready(adapter._scope())
            image = Attachment(
                "fixture.png",
                "image/png",
                base64.b64decode(
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/lXcAAAAASUVORK5CYII="
                ),
            )
            service = MessengerService(adapter)
            batch = service.review((chat,), "image message", image, 0)
            results = service.execute(batch, cancel, lambda r: None)
            assert results[0].status == "submitted"
            assert page.evaluate("window.sends") == 1
            # A timeout after the real fixture click never retries or advances.
            original_submit = adapter.submit_once

            def click_then_timeout(chat):
                original_submit(chat)
                raise TimeoutError("Synthetic timeout after click")

            adapter.submit_once = click_then_timeout
            second = normalize_chat("https://www.messenger.com/t/2", "Fixture two")
            batch = service.review((chat, second), "timeout", None, 1)
            results = service.execute(batch, cancel, lambda r: None)
            assert [r.status for r in results] == ["uncertain", "not started"]
            assert page.evaluate("window.sends") == 1
            adapter.submit_once = original_submit
            # Changes after preparation must produce zero clicks, even if text matches.
            mutations = (
                "history.pushState({}, '', '/t/2')",
                "document.querySelector('[role=textbox]').outerHTML = '<div role=\"textbox\" contenteditable=\"true\">reviewed</div>'",
                "document.querySelector('[aria-label=Send]').outerHTML = '<button aria-label=\"Send\" onclick=\"window.sends=99\">Send</button>'",
                "const transfer = new DataTransfer(); transfer.items.add(new File(['other'], 'other.png', {type:'image/png'})); document.getElementById('upload').files = transfer.files;",
                "document.getElementById('preview').appendChild(document.querySelector('[aria-label=\"Remove attachment\"]').cloneNode())",
            )
            for mutation in mutations:
                adapter.prepare(chat, "reviewed", image, cancel)
                page.evaluate("() => {" + mutation + "}")
                try:
                    adapter.submit_once(chat)
                except ValueError:
                    pass
                else:
                    raise AssertionError("Changed prepared conversation/payload admitted")
                assert page.evaluate("window.sends || 0") == 0
            # Existing drafts and ambiguous composers are rejected before any click.
            for html in (
                HTML.replace('contenteditable="true"></div>', 'contenteditable="true">existing draft</div>'),
                HTML.replace(
                    '<input id="upload" type="file"',
                    '<div role="textbox" contenteditable="true"></div><input id="upload" type="file"',
                ),
            ):
                page.unroute("**/*")
                page.route(
                    "**/*",
                    fixture_handler(html),
                )
                try:
                    adapter.prepare(chat, "new", None, cancel)
                except ValueError:
                    pass
                else:
                    raise AssertionError("Draft/ambiguous composer admitted")
                assert page.evaluate("window.sends || 0") == 0
        finally:
            browser.close()
    return 0
