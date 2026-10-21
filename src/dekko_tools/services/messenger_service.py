"""Single-use review and ordered, non-retrying batch execution."""

from pathlib import Path
from uuid import uuid4
from .messenger_models import Attachment, Batch, SendResult, unique_chats
from .messenger_submission import SubmissionRejected

MAX_IMAGE_BYTES = 20 * 1024 * 1024


def load_attachment(path: Path) -> Attachment:
    from PySide6.QtCore import QByteArray, QBuffer, QIODevice
    from PySide6.QtGui import QImageReader

    with path.open("rb") as stream:
        data = stream.read(MAX_IMAGE_BYTES + 1)
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Choose an image up to 20 MiB.")
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer)
    fmt = bytes(reader.format()).decode("ascii", errors="ignore").lower()
    size = reader.size()
    if (
        fmt not in {"png", "jpeg", "jpg", "webp", "gif"}
        or size.width() * size.height() > 40_000_000
        or reader.read().isNull()
    ):
        raise ValueError("Choose a valid PNG, JPEG, WebP or GIF image (up to 40 megapixels).")
    return Attachment(path.name, "image/" + ("jpeg" if fmt == "jpg" else fmt), data)


class MessengerService:
    def __init__(self, browser):
        self.browser = browser
        self._review = None

    def review(self, chats, message, attachment, revision):
        self.invalidate()
        chats = unique_chats(tuple(chats))
        if not chats or (not message.strip() and attachment is None):
            raise ValueError("Select chats and enter a message or choose an image.")
        self._review = Batch(uuid4().hex, revision, chats, message, attachment)
        return self._review

    def invalidate(self):
        self._review = None

    def execute(self, batch, cancel, emit):
        if batch is not self._review:
            raise ValueError("Review changed. Prepare a new confirmation.")
        self.invalidate()
        outcomes, stopped = [], False
        for chat in batch.chats:
            if stopped or cancel.is_set():
                result = SendResult(chat.key, "not started", "Batch stopped.")
            else:
                attempted = False
                try:
                    self.browser.prepare(chat, batch.message, batch.attachment, cancel)
                    if cancel.is_set():
                        result = SendResult(
                            chat.key, "not started", "Stopped before submission; inspect any browser draft."
                        )
                    else:
                        attempted = True
                        try:
                            self.browser.submit_once(chat)
                        except SubmissionRejected:
                            attempted = False
                            raise
                        confirmed = self.browser.observe_submission(chat, cancel)
                        result = SendResult(
                            chat.key,
                            "submitted" if confirmed else "uncertain",
                            "Composer cleared; delivery is not verified."
                            if confirmed
                            else "Check this chat in Edge before sending again.",
                        )
                except Exception:
                    result = SendResult(
                        chat.key,
                        "uncertain" if attempted else "failed",
                        "Check this chat in Edge; no retry was attempted."
                        if attempted
                        else "Nothing was sent. Check the conversation, draft and attachment in Edge.",
                    )
                stopped = result.status != "submitted"
            outcomes.append(result)
            emit(result)
        return tuple(outcomes)

    def close(self):
        self.invalidate()
        self.browser.close()
