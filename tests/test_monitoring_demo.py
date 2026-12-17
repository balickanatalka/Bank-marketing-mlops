"""Monitoring driver boundaries and both JSON/text readiness responses."""

import io
import json
from email.message import Message
from types import SimpleNamespace

import pytest

from scripts.demo_lesson11 import Demo, http
from src.config import ROOT


@pytest.mark.parametrize(
    "content_type,body,expected",
    [
        ("text/plain", b"Prometheus Server is Ready.\n", "Prometheus Server is Ready.\n"),
        ("application/json", b'{"status":"ready"}', {"status": "ready"}),
    ],
)
def test_http_readiness_supports_plain_text_and_json(monkeypatch, content_type, body, expected):
    stream = io.BytesIO(body)
    stream.status = 200
    stream.headers = Message()
    stream.headers["Content-Type"] = content_type
    monkeypatch.setattr(
        "urllib.request.build_opener",
        lambda *args: SimpleNamespace(open=lambda request, timeout: stream),
    )
    status, actual, elapsed = http("http://127.0.0.1:9091/-/ready")
    assert status == 200 and actual == expected and elapsed >= 0


@pytest.mark.parametrize("fault", ["remote_engine", "mutable_api", "mutable_prometheus"])
def test_demo_rejects_remote_engines_and_unpinned_images(tmp_path, fault):
    host = "npipe:////./pipe/dockerDesktopLinuxEngine"
    api = "sha256:" + "a" * 64
    prometheus = "prom/prometheus@sha256:" + "b" * 64
    if fault == "remote_engine":
        host = "tcp://example.invalid:2375"
    if fault == "mutable_api":
        api = "bank-marketing-api:latest"
    if fault == "mutable_prometheus":
        prometheus = "prom/prometheus:latest"
    with pytest.raises(ValueError):
        Demo(tmp_path, host, None, api, prometheus)
    assert not list(tmp_path.iterdir())


def test_operator_window_report_cli_produces_aggregate_evidence(tmp_path, monkeypatch, capsys):
    from scripts import report_monitoring
    from tests.test_observability import reference, window

    inputs = tmp_path / "inputs"
    inputs.mkdir()
    for name, value in (("window", window(labelled=False)), ("reference", reference())):
        (inputs / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    # Keep a portable isolated root and exercise the real CLI, without workstation state.
    monkeypatch.setattr(report_monitoring, "ROOT", tmp_path)
    output = tmp_path / "artifacts/lesson11/result"
    monkeypatch.setattr(
        "sys.argv",
        [
            "report_monitoring",
            "--window",
            str(inputs / "window.json"),
            "--reference",
            str(inputs / "reference.json"),
            "--output",
            str(output),
            "--policy",
            str(ROOT / "configs/monitoring.yaml"),
        ],
    )
    report_monitoring.main()
    result = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert result["metrics"]["average_precision"] is None
    assert "records" not in result
    assert (output / "report.md").is_file()
    assert json.loads(capsys.readouterr().out)["status"] == "PASS"
