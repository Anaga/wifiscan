import threading

from ingest.stats import Snapshot, Stats, summary_line


def test_counters_and_last_error():
    stats = Stats()
    stats.stored()
    stats.stored()
    stats.invalid()
    stats.dropped()
    stats.error("database: connection refused")
    assert stats.snapshot() == Snapshot(2, 1, 1, "database: connection refused")


def test_counters_are_thread_safe():
    stats = Stats()
    threads = [
        threading.Thread(target=lambda: [stats.invalid() for _ in range(10_000)])
        for _ in range(4)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert stats.snapshot().invalid == 40_000


def test_summary_line():
    line = summary_line(Snapshot(12, 3, 0, None), Snapshot(10, 1, 0, None), 0, 60)
    assert line == (
        "summary | stored 12 (+2 in 60 s) | invalid 3 (+2) | dropped 0 | queued 0"
        " | last error: none"
    )
    assert "last error: broker: refused" in summary_line(
        Snapshot(last_error="broker: refused"), Snapshot(), 5, 60
    )
