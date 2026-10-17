"""Reuse proven serial ownership/admission for a separate browser service."""

from contextlib import contextmanager
from .recovery_worker import RecoveryWorker


class MessengerWorker(RecoveryWorker):
    error_message = "Messenger operation failed. Check Edge, login and the current conversation; no send was retried. If Edge cannot open, check that it is installed and close other Dekko Messenger windows."

    def __init__(self, factory, parent=None):
        @contextmanager
        def owned():
            service = factory()
            try:
                yield service
            finally:
                service.close()

        super().__init__(owned, parent)
        self.thread.name = "DekkoMessenger"
