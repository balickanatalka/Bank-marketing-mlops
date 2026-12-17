"""Bounded metrics, private traces, delayed-label windows and stale evidence rejection."""

import copy
import json
import logging
import time

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.parser import text_string_to_metric_families

from src.config import ROOT
from src.monitoring_report import MonitoringPolicy, evaluate_window, markdown_report
from src.observability import Observability, WindowCollector
from src.serving import create_app
from src.serving_contract import API_TO_MODEL, example_request
from tests import test_serving as serving_tests


@pytest.fixture(scope="module")
def serving_source(tmp_path_factory):
    return serving_tests.serving_source.__wrapped__(tmp_path_factory)


@pytest.fixture
def service(tmp_path, serving_source):
    return serving_tests.service.__wrapped__(tmp_path, serving_source)


def window(*, name="first", end=None, labelled=True, shifted=False, n=100):
    rows = [copy.deepcopy(example_request()["records"][0]) for _ in range(n)]
    for i, row in enumerate(rows):
        row["age_years"] = 20 if i % 2 else 60
        if shifted:
            for key in (
                "job",
                "marital_status",
                "education",
                "credit_default",
                "housing_loan",
                "personal_loan",
            ):
                row[key] = "unknown"
    end = end or time.time() - 1
    return {
        "window_id": name,
        "model_name": "bank-marketing-validation",
        "model_version": "1",
        "start_time": end - 60,
        "end_time": end,
        "records": rows,
        "probabilities": [0.1 if i % 2 else 0.9 for i in range(n)],
        "labels": [0 if i % 2 else 1 for i in range(n)] if labelled else None,
        "decision_threshold": 0.5,
    }


def reference():
    return {"source_role": "synthetic_train", "records": window()["records"]}


def values(text):
    return {
        (sample.name, tuple(sorted(sample.labels.items()))): sample.value
        for family in text_string_to_metric_families(text)
        for sample in family.samples
    }


def test_http_metrics_count_503_422_and_missing_fields_without_scrape_feedback():
    telemetry = Observability()
    with TestClient(create_app(telemetry=telemetry)) as client:
        response = client.post("/v1/predict", json=example_request())
        assert response.status_code == 503
        broken = example_request()
        del broken["records"][0]["age_years"]
        assert client.post("/v1/predict", json=broken).status_code == 422
        first = client.get("/metrics")
        second = client.get("/metrics")
        assert first.status_code == 200 and first.text == second.text
        assert first.headers["content-type"].startswith("text/plain")
        assert "bank_input_records_total 1.0" in first.text
        assert 'bank_input_missing_fields_total{field="age_years"} 1.0' in first.text
        assert 'status="503"} 1.0' in first.text
        assert 'status="422"} 1.0' in first.text
        assert (
            'bank_http_request_duration_seconds_count{method="POST",route="/v1/predict"} 2.0'
            in first.text
        )


def test_request_paths_and_ids_never_become_metric_labels():
    with TestClient(create_app()) as client:
        for i in range(10):
            client.get(f"/private-path-{i}?secret=do-not-log")
        text = client.get("/metrics").text
    assert 'route="other"' in text
    assert "private-path" not in text and "do-not-log" not in text
    assert "request_id" not in text and "trace_id" not in text


def test_metrics_are_isolated_between_app_instances():
    first, second = Observability(), Observability()
    first.observe("/v1/predict", "POST", 503, 0.1)
    assert 'status="503"' not in second.render().decode()
    assert "/metrics" not in create_app().openapi()["paths"]


def test_real_prediction_trace_connects_request_selection_and_inference(service, caplog):
    settings, _ = service
    exporter = InMemorySpanExporter()
    telemetry = Observability(exporter=exporter)
    with caplog.at_level(logging.INFO, logger="bank_marketing.serving"):
        with TestClient(create_app(settings, telemetry=telemetry)) as client:
            body = example_request()
            body["records"][0]["job"] = "unknown"
            response = client.post("/v1/predict", json=body)
            assert response.status_code == 200
            assert "bank_input_unknown_cells_total 1.0" in client.get("/metrics").text
    spans = exporter.get_finished_spans()
    root = next(
        s for s in spans if s.name == "http.request" and s.attributes["route"] == "/v1/predict"
    )
    children = [s for s in spans if s.parent and s.parent.span_id == root.context.span_id]
    assert {s.name for s in children} == {"model.select", "model.predict"}
    assert all(s.context.trace_id == root.context.trace_id for s in children)
    assert all(s.attributes["request_id"] == response.json()["request_id"] for s in children)
    assert all(not s.events for s in spans)
    log = next(
        json.loads(r.message)
        for r in caplog.records
        if r.name == "bank_marketing.serving"
        and json.loads(r.message).get("request_id") == response.json()["request_id"]
    )
    assert log["trace_id"] == f"{root.context.trace_id:032x}"


def test_failed_inference_does_not_export_exception_text(service, monkeypatch, caplog):
    settings, _ = service

    def broken(*args):
        raise ValueError("private-payload-and-path")

    monkeypatch.setattr("src.serving.score", broken)
    with caplog.at_level(logging.INFO, logger="bank_marketing.telemetry"):
        with TestClient(create_app(settings)) as client:
            assert client.post("/v1/predict", json=example_request()).status_code == 500
    span_logs = [
        json.loads(r.message) for r in caplog.records if r.name == "bank_marketing.telemetry"
    ]
    assert any(e["name"] == "model.predict" and e["status"] == "ERROR" for e in span_logs)
    text = json.dumps(span_logs)
    assert "private-payload" not in text
    assert not any(key in text for key in API_TO_MODEL)


def test_unlabelled_window_never_publishes_actual_quality_or_business_metrics():
    report = evaluate_window(window(labelled=False), reference(), MonitoringPolicy())
    assert report["metrics"]["labels"] == 0
    assert report["quality_status"] == "insufficient_labels"
    assert all(
        report["metrics"][key] is None
        for key in ("average_precision", "recall", "top10_yield", "top10_lift")
    )
    assert "unavailable" in markdown_report(report)
    assert "records" not in report
    assert json.dumps(example_request()["records"][0]) not in json.dumps(report)


def test_labelled_window_reports_known_ap_recall_yield_and_lift():
    report = evaluate_window(window(), reference(), MonitoringPolicy())
    assert report["quality_status"] == "labelled"
    for key in ("average_precision", "recall", "top10_yield"):
        assert report["metrics"][key] == 1
    assert report["metrics"]["top10_lift"] == 2
    assert report["metrics"]["labels"] == 100


@pytest.mark.parametrize("count", [0, 1, 49])
def test_insufficient_or_single_class_labels_cannot_be_quality_evidence(count):
    current = window()
    current["labels"] = [1] * count + [None] * (100 - count)
    report = evaluate_window(current, reference(), MonitoringPolicy())
    assert report["metrics"]["average_precision"] is None
    current["labels"] = [1] * 100
    assert (
        evaluate_window(current, reference(), MonitoringPolicy())["quality_status"]
        == "single_class_unavailable"
    )


def test_two_distinct_drift_windows_and_healthy_reset():
    policy = MonitoringPolicy()
    one = evaluate_window(window(shifted=True, name="one", end=1000), reference(), policy)
    two = evaluate_window(
        window(shifted=True, name="two", end=1060), reference(), policy, previous=one
    )
    assert one["metrics"]["drift_streak"] == 1
    assert two["metrics"]["drift_streak"] == 2
    assert two["metrics"]["drift_fraction"] > 0.3
    healthy = evaluate_window(window(name="three", end=1120), reference(), policy, previous=two)
    assert healthy["metrics"]["drift_streak"] == 0
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_window(
            window(shifted=True, name="two", end=1060), reference(), policy, previous=two
        )
    late = evaluate_window(
        window(shifted=True, name="late", end=3000), reference(), policy, previous=two
    )
    assert late["metrics"]["drift_streak"] == 1


def test_small_or_schema_invalid_windows_do_not_qualify_drift():
    current = window(n=20, shifted=True)
    report = evaluate_window(current, reference(), MonitoringPolicy())
    assert report["metrics"]["drift_fraction"] is None
    current = window()
    current["records"][0]["age_years"] = None
    current["probabilities"][0] = None
    report = evaluate_window(current, reference(), MonitoringPolicy())
    assert report["metrics"]["missing_ratio"] == 0.001
    assert report["metrics"]["invalid_ratio"] == 0.01
    assert report["metrics"]["labels"] == 99


@pytest.mark.parametrize(
    "fault", ["score", "label", "alignment", "threshold", "time", "holdout", "overlap", "policy"]
)
def test_invalid_or_incompatible_evidence_is_rejected(fault):
    current, baseline, policy = window(end=1000), reference(), MonitoringPolicy()
    previous = None
    if fault == "score":
        current["probabilities"][0] = float("nan")
    if fault == "label":
        current["labels"][0] = True
    if fault == "alignment":
        current["probabilities"].pop()
    if fault == "threshold":
        current["decision_threshold"] = float("inf")
    if fault == "time":
        current["end_time"] = 0
    if fault == "holdout":
        baseline["source_role"] = "replay"
    if fault in {"overlap", "policy"}:
        previous = evaluate_window(window(name="previous", end=999), baseline, policy)
        if fault == "policy":
            previous["policy"]["minimum_records"] = 1
    with pytest.raises(ValueError):
        evaluate_window(current, baseline, policy, previous=previous)


@pytest.mark.parametrize(
    "fault", ["missing", "stale", "identity", "nan", "unlabelled", "oversized"]
)
def test_bad_aggregate_file_exposes_only_invalid_status(tmp_path, fault):
    path = tmp_path / "report.json"
    report = evaluate_window(window(), reference(), MonitoringPolicy())
    if fault == "stale":
        report["end_time"] -= 1000
    if fault == "identity":
        report["model_version"] = "2"
    if fault == "nan":
        report["metrics"]["average_precision"] = float("nan")
    if fault == "unlabelled":
        report["metrics"]["labels"] = 0
    if fault != "missing":
        path.write_text(json.dumps(report), encoding="utf-8")
    if fault == "oversized":
        path.write_bytes(b" " * 65537)
    registry = CollectorRegistry()
    registry.register(WindowCollector(path, lambda: ("bank-marketing-validation", "1")))
    text = generate_latest(registry).decode()
    assert "bank_window_report_valid 0.0" in text
    assert "bank_model_average_precision" not in text


def test_fresh_report_is_served_for_the_loaded_model_only(service, tmp_path, monkeypatch):
    settings, store = service
    report = evaluate_window(window(), reference(), MonitoringPolicy())
    report["model_name"] = store.name
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setenv("BANK_MARKETING_MONITORING_REPORT", str(path))
    with TestClient(create_app(settings)) as client:
        text = client.get("/metrics").text
        assert "bank_window_report_valid 1.0" in text
        assert "bank_model_average_precision 1.0" in text
        client.app.state.loaded = None
        text = client.get("/metrics").text
        assert "bank_window_report_valid 0.0" in text
        assert "bank_model_average_precision" not in text


def test_policy_is_loaded_from_repository_config():
    assert MonitoringPolicy.load(ROOT / "configs/monitoring.yaml") == MonitoringPolicy()


def test_prediction_alias_uses_the_same_prometheus_series_as_the_original_endpoint():
    from src.observability import Observability

    telemetry = Observability()
    telemetry.observe("/api/v1/predict", "POST", 503, 0.1)
    telemetry.observe("/v1/predict", "POST", 503, 0.2)
    samples = [
        sample
        for metric in telemetry.requests.collect()
        for sample in metric.samples
        if sample.name.endswith("_total")
    ]
    assert len(samples) == 1 and samples[0].value == 2
    assert samples[0].labels["route"] == "/v1/predict"
