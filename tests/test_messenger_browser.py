from pathlib import Path
from threading import Event
import pytest
from dekko_tools.services.messenger_browser import MessengerBrowser
from dekko_tools.services.messenger_models import normalize_chat


class SubmissionState:
    def __init__(self, outcome=True):
        self.calls = 0
        self.outcome = outcome

    def evaluate(self, script):
        self.calls += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome

    def dispose(self):
        pass


def test_submission_attempt_is_never_repeated(monkeypatch):
    browser = MessengerBrowser(Path("unused"))
    chat = normalize_chat("https://messenger.com/t/1", "one")
    state = SubmissionState(TimeoutError("may already have sent"))
    monkeypatch.setattr(browser, "_verify", lambda chat: None)
    browser._prepared = chat.key
    browser._prepared_state = state
    with pytest.raises(TimeoutError):
        browser.submit_once(chat)
    with pytest.raises(ValueError):
        browser.submit_once(chat)
    assert state.calls == 1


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


def test_changed_prepared_state_is_rejected(monkeypatch):
    browser = MessengerBrowser(Path("unused"))
    chat = normalize_chat("https://messenger.com/t/1", "one")
    browser._prepared = chat.key
    state = browser._prepared_state = SubmissionState(False)
    monkeypatch.setattr(browser, "_verify", lambda chat: None)
    with pytest.raises(ValueError):
        browser.submit_once(chat)
    assert state.calls == 1
    assert browser._prepared_state is None


def test_open_failure_closes_owned_context(tmp_path, monkeypatch):
    class Page:
        url = "https://www.messenger.com/"

        def set_default_timeout(self, timeout):
            pass

        def bring_to_front(self):
            raise RuntimeError("closed during activation")

    class Context:
        pages = [Page()]
        closed = False

        def close(self):
            self.closed = True

    browser = MessengerBrowser(tmp_path)
    browser.playwright = object()
    context = browser.context = Context()
    with pytest.raises(ValueError):
        browser.open(Event())
    assert context.closed
    assert browser.context is None and browser.page is None


def test_missing_composer_is_not_submission_evidence(monkeypatch):
    browser = MessengerBrowser(Path("unused"))
    monkeypatch.setattr(browser, "_verify", lambda chat: None)

    def missing():
        raise ValueError("No conversation")

    monkeypatch.setattr(browser, "_scope", missing)
    with pytest.raises(ValueError):
        browser.observe_submission(normalize_chat("https://messenger.com/t/1", "one"), Event())


def test_closed_browser_reopens_in_owned_profile(tmp_path):
    from types import SimpleNamespace

    calls = []

    class Page:
        url = "about:blank"

        def set_default_timeout(self, timeout):
            pass

        def goto(self, url, **kwargs):
            self.url = url

        def bring_to_front(self):
            pass

    class Context:
        def __init__(self, pages):
            self.pages = pages

        def close(self):
            calls.append("close")

    new = Context([Page()])

    def launch(profile, **kwargs):
        calls.append((profile, kwargs))
        return new

    browser = MessengerBrowser(tmp_path / "profile")
    browser.context = Context([])
    browser.playwright = SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=launch))
    browser.open(Event())
    assert browser.context is new
    assert browser.page.url == "https://www.messenger.com/"
    assert calls[0] == "close"
    assert calls[1][1]["channel"] == "msedge"
    assert calls[1][1]["headless"] is False
