"""Per-process Prometheus metrics and metadata-only OpenTelemetry spans for the demo API."""

import json
import logging
import math
import time
from pathlib import Path

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from prometheus_client.core import GaugeMetricFamily

from src.serving_contract import API_TO_MODEL

LOGGER = logging.getLogger("bank_marketing.telemetry")
ROUTES = {
    "/v1/predict",
    "/api/v1/predict",
    "/health/live",
    "/health/ready",
    "/health",
    "/ready",
    "/model-info",
}
WINDOW_METRICS = {
    "bank_window_records": ("records", 0, None),
    "bank_window_unknown_ratio": ("unknown_ratio", 0, 1),
    "bank_window_missing_ratio": ("missing_ratio", 0, 1),
    "bank_window_invalid_ratio": ("invalid_ratio", 0, 1),
    "bank_window_drift_fraction": ("drift_fraction", 0, 1),
    "bank_window_drift_streak": ("drift_streak", 0, None),
    "bank_window_labels": ("labels", 0, None),
    "bank_model_average_precision": ("average_precision", 0, 1),
    "bank_model_recall": ("recall", 0, 1),
    "bank_business_top10_yield": ("top10_yield", 0, 1),
    "bank_business_top10_lift": ("top10_lift", 0, None),
}


class SafeSpanExporter(SpanExporter):
    """Export only explicit operational metadata; never span events, payloads or exceptions."""

    def export(self, spans):
        for span in spans:
            LOGGER.info(
                json.dumps(
                    {
                        "event": "otel_span",
                        "name": span.name,
                        "trace_id": f"{span.context.trace_id:032x}",
                        "span_id": f"{span.context.span_id:016x}",
                        "parent_span_id": f"{span.parent.span_id:016x}" if span.parent else None,
                        "duration_ms": (span.end_time - span.start_time) / 1e6,
                        "status": span.status.status_code.name,
                        "attributes": {
                            key: value
                            for key, value in span.attributes.items()
                            if key in {"request_id", "route", "model_version", "http_status"}
                        },
                    },
                    sort_keys=True,
                )
            )
        return SpanExportResult.SUCCESS


class WindowCollector:
    """Read an operator-owned aggregate report; invalid/stale data exposes no quality gauges."""

    def __init__(self, path, identity, max_age=900):
        self.path, self.identity, self.max_age = Path(path), identity, max_age

    def collect(self):
        values = []
        valid = 0
        try:
            with self.path.open("rb") as stream:
                data = stream.read(65537)
            if len(data) > 65536:
                raise ValueError("Oversized monitoring report")
            report = json.loads(data)
            age = time.time() - report["end_time"]
            if (
                report["schema_version"] != 1
                or (report["model_name"], report["model_version"]) != self.identity()
                or not math.isfinite(age)
                or not 0 <= age <= self.max_age
            ):
                raise ValueError("Report identity/freshness mismatch")
            metrics = report["metrics"]
            if set(metrics) != {item[0] for item in WINDOW_METRICS.values()}:
                raise ValueError("Report metric schema mismatch")
            for name, (key, minimum, maximum) in WINDOW_METRICS.items():
                value = metrics[key]
                if value is None and key in {
                    "drift_fraction",
                    "average_precision",
                    "recall",
                    "top10_yield",
                    "top10_lift",
                }:
                    continue  # Unlabelled/insufficient windows are unavailable, never zero quality.
                if (
                    type(value) not in (int, float)
                    or not math.isfinite(value)
                    or value < minimum
                    or maximum is not None
                    and value > maximum
                ):
                    raise ValueError("Invalid monitoring metric")
                values.append(
                    GaugeMetricFamily(name, "Latest complete monitoring window", value=value)
                )
            quality_keys = ("average_precision", "recall", "top10_yield", "top10_lift")
            if any(metrics[k] is not None for k in quality_keys) and (
                report["quality_status"] != "labelled"
                or metrics["labels"] < report["policy"]["minimum_labels"]
                or any(metrics[k] is None for k in quality_keys)
            ):
                raise ValueError("Unverified labelled quality")
            values.append(
                GaugeMetricFamily("bank_window_age_seconds", "Age of latest window", value=age)
            )
            valid = 1
        except (OSError, ValueError, KeyError, TypeError):
            values = []
        yield GaugeMetricFamily(
            "bank_window_report_valid", "Verified fresh aggregate report", value=valid
        )
        yield from values


class Observability:
    """Keep metric registries and tracer providers isolated between application instances."""

    def __init__(self, *, exporter=None):
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "bank_http_requests_total",
            "Completed HTTP requests excluding scrapes",
            ("route", "method", "status"),
            registry=self.registry,
        )
        self.duration = Histogram(
            "bank_http_request_duration_seconds",
            "Completed request duration",
            ("route", "method"),
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
            registry=self.registry,
        )
        self.records = Counter(
            "bank_input_records_total", "Schema-valid records", registry=self.registry
        )
        self.unknown = Counter(
            "bank_input_unknown_cells_total",
            "Explicit unknown values in valid records",
            registry=self.registry,
        )
        self.cells = Counter(
            "bank_input_cells_total", "Expected cells in valid records", registry=self.registry
        )
        self.rejected = Counter(
            "bank_schema_rejections_total", "Requests rejected by schema", registry=self.registry
        )
        self.missing = Counter(
            "bank_input_missing_fields_total",
            "Required missing/null fields in rejected requests",
            ("field",),
            registry=self.registry,
        )
        self.provider = TracerProvider(
            resource=Resource({"service.name": "bank-marketing-api"}), shutdown_on_exit=False
        )
        self.provider.add_span_processor(SimpleSpanProcessor(exporter or SafeSpanExporter()))
        self.tracer = self.provider.get_tracer("bank_marketing.serving")

    def span(self, name, **attributes):
        """Avoid automatic exception capture, which can include private paths and inputs."""
        return self.tracer.start_as_current_span(
            name, attributes=attributes, record_exception=False, set_status_on_exception=False
        )

    def input(self, body):
        self.records.inc(len(body.records))
        self.cells.inc(len(body.records) * len(API_TO_MODEL))
        self.unknown.inc(
            sum(value == "unknown" for row in body.records for value in row.model_dump().values())
        )

    def invalid(self, errors):
        self.rejected.inc()
        for error in errors:
            field = error["loc"][-1] if error["loc"] else "envelope"
            if field in API_TO_MODEL and error["type"] in {"missing", "int_type", "string_type"}:
                if error["type"] == "missing" or error.get("input", object()) is None:
                    self.missing.labels(field).inc()

    def observe(self, path, method, status, duration):
        path = {
            "/api/v1/predict": "/v1/predict",
            "/health": "/health/live",
            "/ready": "/health/ready",
        }.get(path, path)
        route = path if path in ROUTES else "other"
        method = method if method in {"GET", "POST"} else "OTHER"
        self.requests.labels(route, method, str(status)).inc()
        self.duration.labels(route, method).observe(duration)

    def render(self):
        return generate_latest(self.registry)
