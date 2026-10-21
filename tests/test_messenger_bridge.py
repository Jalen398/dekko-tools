from PySide6.QtCore import QObject, Signal
from dekko_tools.bridge.messenger import MessengerBridge
from dekko_tools.services.messenger_models import normalize_chat


class Worker(QObject):
    finished = Signal(str, object)
    failed = Signal(str, str)
    progress = Signal(str, object)

    def submit(self, operation):
        return "job"

    def request_close(self):
        return True

    def shutdown(self):
        pass

    def cancel(self):
        pass


def test_filtered_selection_and_review_invalidation(qtbot):
    b = MessengerBridge(Worker())
    b._merge(
        (
            normalize_chat("https://messenger.com/t/1", "one"),
            normalize_chat("https://messenger.com/t/2", "two"),
        )
    )
    assert b.selectedCount == 0
    b.setSearch("one")
    b.selectVisible(True)
    b.setSearch("two")
    b.selectVisible(True)
    b.selectVisible(False)
    assert b.selectedCount == 1
    b._review = object()
    b.setMessage("changed")
    assert not b.reviewVisible


def test_new_selection_does_not_reuse_old_review(qtbot):
    from dekko_tools.services.messenger_service import MessengerService

    b = MessengerBridge(Worker())
    chat = normalize_chat("https://messenger.com/t/1", "one")
    b._merge((chat,))
    b.setChecked(chat.key, True)
    b._review = MessengerService(None).review((chat,), "hello", None, b._revision)
    b.confirmSend()
    assert b.busy and not b.reviewVisible
    previous = b._job
    b.confirmSend()
    assert b._job == previous


def test_cancelled_review_result_cannot_reappear(qtbot):
    from dekko_tools.services.messenger_service import MessengerService

    b = MessengerBridge(Worker())
    chat = normalize_chat("https://messenger.com/t/1", "one")
    b._merge((chat,))
    b.setChecked(chat.key, True)
    b.setMessage("hello")
    b.prepareReview()
    review = MessengerService(None).review((chat,), "hello", None, b._revision)
    b.cancel()
    b._finished("job", review)
    assert not b.reviewVisible
    assert not b.busy
