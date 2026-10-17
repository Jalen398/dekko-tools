from threading import get_ident
from dekko_tools.core.messenger_worker import MessengerWorker


def test_owned_service_closes_on_worker_and_next_job_is_admitted(qtbot):
    calls = []

    class Service:
        def __init__(self):
            calls.append(get_ident())

        def close(self):
            calls.append(get_ident())

    worker = MessengerWorker(Service)
    values = []

    def done(task, result):
        values.append(result)
        if len(values) == 1:
            worker.submit(lambda *args: get_ident())

    worker.finished.connect(done)
    try:
        worker.submit(lambda *args: get_ident())
        qtbot.waitUntil(lambda: len(values) == 2)
    finally:
        worker.shutdown()
    assert calls[0] == calls[1] == values[0] == values[1]
    assert calls[0] != get_ident()
