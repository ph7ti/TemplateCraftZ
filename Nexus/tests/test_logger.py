import os
import threading

from core import logger as logger_module
from core.logger import log_event, read_logs, FIELDS


def test_log_event_writes_header_and_row(isolated_logdir):
    log_event({"status": 200, "outcome": "ok", "message": "tudo certo", "attempts": 1, "webhook_ok": ""})

    rows = read_logs()
    assert len(rows) == 1
    assert rows[0]["status"] == "200"
    assert rows[0]["outcome"] == "ok"
    assert rows[0]["message"] == "tudo certo"


def test_read_logs_empty(isolated_logdir):
    assert read_logs() == []


def test_read_logs_limit(isolated_logdir):
    for i in range(5):
        log_event({"status": 200, "outcome": "ok", "message": f"m{i}", "attempts": 1, "webhook_ok": ""})

    assert len(read_logs(limit=2)) == 2


def test_log_event_concurrent_writes(isolated_logdir):
    n_threads = 8
    per_thread = 5

    def writer():
        for i in range(per_thread):
            log_event({"status": 200, "outcome": "ok", "message": "x", "attempts": 1, "webhook_ok": ""})

    threads = [threading.Thread(target=writer) for _ in range(n_threads)]

    for t in threads:
        t.start()

    for t in threads:
        t.join()

    rows = read_logs()
    assert len(rows) == n_threads * per_thread


def test_log_event_registers_failure(isolated_logdir):
    log_event({"status": "", "outcome": "falha", "message": "erro captcha", "attempts": 0, "webhook_ok": ""})

    rows = read_logs()
    assert rows[0]["outcome"] == "falha"
    assert rows[0]["status"] == ""


def test_fields_schema():
    assert FIELDS == ["timestamp_utc", "local_time", "status", "outcome", "message", "attempts", "webhook_ok"]
