"""A short run or missing Prometheus evidence must never satisfy the full SLO."""

import pytest

from scripts.measure_slo import assess


def observations(count=1800, failures=0, latency=0.02):
    return [{"success": i >= failures, "elapsed_seconds": latency} for i in range(count)]


def test_full_window_passes_and_budget_boundary_is_inclusive():
    assert assess(observations(failures=18), 1800, 0.03)["status"] == "PASS"
    assert assess(observations(failures=19), 1800, 0.03)["status"] == "FAIL"


@pytest.mark.parametrize("seconds,count", [(1799, 1800), (1800, 1499), (0, 0)])
def test_short_window_and_missing_samples_are_unavailable(seconds, count):
    assert (
        assess(observations(count), seconds, 0.03)["status"] == "INSUFFICIENT_DURATION_OR_SAMPLES"
    )


@pytest.mark.parametrize("server_p95", [None, float("nan"), float("inf"), 0.5])
def test_missing_invalid_or_slow_prometheus_evidence_rejects(server_p95):
    assert assess(observations(), 1800, server_p95)["status"] == "FAIL"


def test_slow_client_rejects_even_when_server_is_fast():
    assert assess(observations(latency=0.5), 1800, 0.03)["status"] == "FAIL"
