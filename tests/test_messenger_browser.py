from pathlib import Path
from threading import Event
import pytest
from dekko_tools.services.messenger_browser import MessengerBrowser
from dekko_tools.services.messenger_models import normalize_chat


class Control:
    def __init__(self):
        self.clicks = 0

    def click(self, **kw):
        self.clicks += 1
        raise TimeoutError("may already have sent")


def test_submission_attempt_is_never_repeated(monkeypatch):
    browser = MessengerBrowser(Path("unused"))
    chat = normalize_chat("https://messenger.com/t/1", "one")
    button = Control()
    monkeypatch.setattr(browser, "_verify", lambda chat: None)
    monkeypatch.setattr(browser, "_send_control", lambda: button)
    browser._prepared = chat.key
    monkeypatch.setattr(browser, "_validate_payload", lambda: None)
    with pytest.raises(TimeoutError):
        browser.submit_once(chat)
    with pytest.raises(ValueError):
        browser.submit_once(chat)
    assert button.clicks == 1


def test_wrong_chat_blocks_submission(monkeypatch):
    browser = MessengerBrowser(Path("unused"))
    browser.page = type("Page", (), {"url": "https://messenger.com/t/2"})()
    browser._prepared = "1"
    with pytest.raises(ValueError):
        browser.submit_once(normalize_chat("https://messenger.com/t/1", "one"))


def test_cancel_before_prepare_does_not_navigate():
    browser = MessengerBrowser(Path("unused"))
    cancel = Event()
    cancel.set()
    with pytest.raises(ValueError):
        browser.prepare(normalize_chat("https://messenger.com/t/1", "one"), "x", None, cancel)


def test_edited_draft_blocks_click(monkeypatch):
    from dekko_tools.services import messenger_selectors as dom

    browser = MessengerBrowser(Path("unused"))
    chat = normalize_chat("https://messenger.com/t/1", "one")
    browser._prepared = chat.key
    browser._expected_message = "reviewed"
    browser._had_attachment = False
    monkeypatch.setattr(browser, "_verify", lambda chat: None)
    monkeypatch.setattr(browser, "_scope", lambda: object())
    monkeypatch.setattr(
        dom, "composer", lambda scope: type("Box", (), {"inner_text": lambda self: "changed"})()
    )
    button = Control()
    monkeypatch.setattr(browser, "_send_control", lambda: button)
    with pytest.raises(ValueError):
        browser.submit_once(chat)
    assert button.clicks == 0
