from threading import Event
import pytest
from dekko_tools.services.messenger_models import normalize_chat
from dekko_tools.services.messenger_service import MessengerService, load_attachment


class Browser:
    def __init__(self, failure=""):
        self.calls, self.failure = [], failure

    def prepare(self, chat, *args):
        self.calls.append(("prepare", chat.key))
        if self.failure == "prepare":
            raise ValueError("draft exists")

    def submit_once(self, chat):
        self.calls.append(("submit", chat.key))
        if self.failure == "submit":
            raise TimeoutError()

    def observe_submission(self, *args):
        return self.failure != "observe"

    def close(self):
        pass


def reviewed(service):
    chats = tuple(normalize_chat("https://messenger.com/t/" + str(i), str(i)) for i in range(2))
    return service.review(chats + chats, "hello\nworld", None, 0)


def test_single_use_ordered_batch():
    browser = Browser()
    service = MessengerService(browser)
    batch = reviewed(service)
    assert [r.status for r in service.execute(batch, Event(), lambda r: None)] == ["submitted"] * 2
    assert browser.calls == [("prepare", "0"), ("submit", "0"), ("prepare", "1"), ("submit", "1")]
    with pytest.raises(ValueError):
        service.execute(batch, Event(), lambda r: None)


@pytest.mark.parametrize(
    "failure,status", [("prepare", "failed"), ("submit", "uncertain"), ("observe", "uncertain")]
)
def test_failure_stops_without_retry(failure, status):
    browser = Browser(failure)
    service = MessengerService(browser)
    result = service.execute(reviewed(service), Event(), lambda r: None)
    assert [r.status for r in result] == [status, "not started"]
    assert sum(c[0] == "submit" for c in browser.calls) <= 1


def test_cancel_and_stale_review():
    service = MessengerService(Browser())
    batch = reviewed(service)
    service.invalidate()
    with pytest.raises(ValueError):
        service.execute(batch, Event(), lambda r: None)
    cancel = Event()
    cancel.set()
    assert all(r.status == "not started" for r in service.execute(reviewed(service), cancel, lambda r: None))


def test_attachment_freezes_bytes(tmp_path):
    from PySide6.QtGui import QImage

    image = QImage(2, 2, QImage.Format_RGB32)
    image.fill(0)
    path = tmp_path / "image.png"
    assert image.save(str(path))
    original = path.read_bytes()
    attachment = load_attachment(path)
    path.write_bytes(b"changed")
    assert attachment.data == original
    with pytest.raises(ValueError):
        load_attachment(path)


def test_cancel_after_click_still_observes_and_stops_next():
    cancel = Event()

    class Cancelling(Browser):
        def submit_once(self, chat):
            super().submit_once(chat)
            cancel.set()

    browser = Cancelling()
    service = MessengerService(browser)
    results = service.execute(reviewed(service), cancel, lambda r: None)
    assert [r.status for r in results] == ["submitted", "not started"]


@pytest.mark.parametrize("kind", ["missing", "empty", "oversized", "invalid"])
def test_invalid_attachment_rejected(tmp_path, kind):
    from dekko_tools.services.messenger_service import MAX_IMAGE_BYTES

    path = tmp_path / "image.png"
    if kind != "missing":
        with path.open("wb") as stream:
            if kind == "oversized":
                stream.truncate(MAX_IMAGE_BYTES + 1)
            elif kind == "invalid":
                stream.write(b"not an image")
    with pytest.raises((OSError, ValueError)):
        load_attachment(path)


@pytest.mark.parametrize("chats,message", [((), "hello"), ((normalize_chat("https://messenger.com/t/1", "one"),), "  ")])
def test_empty_review_rejected(chats, message):
    with pytest.raises(ValueError):
        MessengerService(None).review(chats, message, None, 0)
