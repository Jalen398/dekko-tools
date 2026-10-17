"""Qt-owned selection and review state, independent of browser thread."""

import base64
from pathlib import Path
from PySide6.QtCore import QObject, Property, Signal, Slot, QUrl
from .app_list import RowModel
from ..services.messenger_service import load_attachment


class MessengerBridge(QObject):
    changed = Signal()

    def __init__(self, worker, parent=None):
        super().__init__(parent)
        self.worker = worker
        self._chats, self._checked = {}, set()
        self._search = self._message = ""
        self._attachment = self._review = self._job = None
        self._revision = 0
        self._closed = False
        self._cancelled = False
        self._notice = "Open Messenger, sign in in Edge, then load chats. Select only the conversations you intend to message."
        self._state = "READY"
        self._results = {}
        self._chat_model = RowModel(("key", "name", "url", "checked"), self)
        self._review_model = RowModel(("key", "name", "url"), self)
        self._result_model = RowModel(("name", "url", "status", "reason"), self)
        worker.finished.connect(self._finished)
        worker.failed.connect(self._failed)
        worker.progress.connect(self._progress)

    @Property(QObject, constant=True)
    def chatModel(self):
        return self._chat_model

    @Property(QObject, constant=True)
    def reviewModel(self):
        return self._review_model

    @Property(QObject, constant=True)
    def resultModel(self):
        return self._result_model

    @Property(bool, notify=changed)
    def busy(self):
        return self._job is not None

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def notice(self):
        return self._notice

    @Property(int, notify=changed)
    def selectedCount(self):
        return len(self._checked)

    @Property(str, notify=changed)
    def message(self):
        return self._message

    @Property(str, notify=changed)
    def imageName(self):
        return self._attachment.name if self._attachment else ""

    @Property(str, notify=changed)
    def imagePreview(self):
        return (
            "data:" + self._attachment.mime + ";base64," + base64.b64encode(self._attachment.data).decode()
            if self._attachment
            else ""
        )

    @Property(bool, notify=changed)
    def reviewVisible(self):
        return self._review is not None

    @Property(str, notify=changed)
    def reviewMessage(self):
        return self._review.message if self._review else ""

    @Property(int, notify=changed)
    def reviewCount(self):
        return len(self._review.chats) if self._review else 0

    def _invalidate(self):
        self._review = None
        self._review_model.replace(())
        self._revision += 1

    def _visible(self, chat):
        return self._search in (chat.name + " " + chat.url).casefold()

    def _rows(self):
        self._chat_model.replace(
            tuple(
                dict(key=c.key, name=c.name, url=c.url, checked=c.key in self._checked)
                for c in self._chats.values()
                if self._visible(c)
            )
        )
        self.changed.emit()

    def _merge(self, chats):
        self._invalidate()
        for chat in chats:
            self._chats.setdefault(chat.key, chat)
        self._rows()

    def _submit(self, kind, operation):
        if self.busy or self._closed:
            return
        try:
            self._cancelled = False
            self._job = (self.worker.submit(operation), kind)
            self._state = "SENDING" if kind == "send" else "WORKING"
        except RuntimeError:
            self._notice = "Finish the current operation first."
        self.changed.emit()

    @Slot()
    def openMessenger(self):
        if not self.busy:
            self._invalidate()
            self._submit("open", lambda s, c, e: s.browser.open(c))

    @Slot()
    def loadChats(self):
        if not self.busy:
            self._invalidate()
            self._submit("discover", lambda s, c, e: s.browser.discover(c))

    @Slot()
    def addCurrentChat(self):
        if not self.busy:
            self._invalidate()
            self._submit("discover", lambda s, c, e: (s.browser.current_chat(),))

    @Slot(str)
    def setSearch(self, text):
        self._search = text.casefold()
        self._rows()

    @Slot(str, bool)
    def setChecked(self, key, checked):
        if not self.busy and key in self._chats:
            self._invalidate()
            self._checked.add(key) if checked else self._checked.discard(key)
            self._rows()

    @Slot(bool)
    def selectVisible(self, checked):
        if not self.busy:
            self._invalidate()
            for chat in self._chats.values():
                if self._visible(chat):
                    self._checked.add(chat.key) if checked else self._checked.discard(chat.key)
            self._rows()

    @Slot(str)
    def setMessage(self, text):
        if not self.busy:
            self._invalidate()
            self._message = text
            self.changed.emit()

    @Slot(QUrl)
    def setImage(self, url):
        if not self.busy and url.isLocalFile():
            self._invalidate()
            path = Path(url.toLocalFile())
            self._submit("image", lambda s, c, e: load_attachment(path))

    @Slot()
    def clearImage(self):
        if not self.busy:
            self._invalidate()
            self._attachment = None
            self.changed.emit()

    @Slot()
    def prepareReview(self):
        if self.busy:
            return
        self._invalidate()
        chats = tuple(c for c in self._chats.values() if c.key in self._checked)
        message, attachment, revision = self._message, self._attachment, self._revision
        if not chats or (not message.strip() and attachment is None):
            self._notice = "Select chats and enter a message or choose an image."
            self.changed.emit()
            return
        self._submit("review", lambda s, c, e: s.review(chats, message, attachment, revision))

    @Slot()
    def cancelReview(self):
        if not self.busy:
            self._invalidate()
            self.changed.emit()

    @Slot()
    def confirmSend(self):
        if self.busy or self._review is None or self._review.revision != self._revision:
            return
        batch = self._review
        self._review = None
        self._review_model.replace(())
        self._results = {}
        self._result_model.replace(())
        self._submit("send", lambda s, c, e: s.execute(batch, c, e))

    @Slot()
    def cancel(self):
        self._cancelled = True
        self._invalidate()
        self.worker.cancel()
        self._notice = "Stopping remaining chats; an attempted message cannot be retracted."
        self.changed.emit()

    def _show_results(self):
        self._result_model.replace(
            tuple(
                dict(
                    name=self._chats[r.key].name, url=self._chats[r.key].url, status=r.status, reason=r.reason
                )
                for r in self._results.values()
            )
        )
        self.changed.emit()

    def _progress(self, task, result):
        if self._job and self._job[0] == task and self._job[1] == "send":
            self._results[result.key] = result
            self._notice = f"{len(self._results)} chats processed. Delivery is not verified."
            self._show_results()

    def _finished(self, task, result):
        if not self._job or self._job[0] != task:
            return
        kind = self._job[1]
        self._job = None
        self._state = "READY"
        if kind != "send" and (self._cancelled or self._closed):
            self._notice = "Operation stopped. Review any changes in Edge before continuing."
            self.changed.emit()
            return
        if kind == "discover":
            self._merge(result)
            self._notice = f"{len(self._chats)} chats listed. Discovery may be partial; group membership is not verified."
        elif kind == "open":
            self._notice = result
        elif kind == "image":
            self._attachment = result
        elif kind == "review" and not self._closed:
            self._review = result
            self._review_model.replace(tuple(dict(key=c.key, name=c.name, url=c.url) for c in result.chats))
        elif kind == "send":
            self._results = {r.key: r for r in result}
            self._show_results()
            self._checked.clear()
            self._rows()
            self._notice = "Batch finished. Review each result; submitted does not mean delivered. Uncertain messages were not retried."
        self.changed.emit()

    def _failed(self, task, reason):
        if self._job and self._job[0] == task:
            self._job = None
            self._invalidate()
            self._notice, self._state = reason, "UNAVAILABLE"
            self.changed.emit()

    def request_close(self):
        self._closed = True
        self._invalidate()
        return self.worker.request_close()

    def shutdown(self):
        self.request_close()
        self.worker.shutdown()
