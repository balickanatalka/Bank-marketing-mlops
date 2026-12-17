"""Isolated MLflow CT registry and recoverable local promotion simulator, never the legacy store."""

import json
from pathlib import Path
from uuid import uuid4

from mlflow import MlflowClient
from mlflow.entities import Metric

from scripts.promotion_state import atomic_json, writer_lock
from src.continuous_training import quality_gate
from src.lifecycle_artifacts import MODEL_NAME, export_model, load_model, sha256, write_new


class LifecycleRegistry:
    """One CT campaign with separate model versions, receipts and serialized alias transitions."""

    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=False)
        self.uri = "sqlite:///" + (self.directory / "registry.db").as_posix()
        self.client = MlflowClient(tracking_uri=self.uri, registry_uri=self.uri)
        self.experiment = self.client.create_experiment(
            "controlled-ct", artifact_location=(self.directory / "artifacts").as_uri()
        )
        self.client.create_registered_model(MODEL_NAME)
        self.versions = {}
        (self.directory / "journal").mkdir()

    def register(self, model, lineage, measurements):
        run = self.client.create_run(
            self.experiment,
            tags={
                "scope": "lesson12_synthetic_ct",
                "git_sha": lineage["git_sha"],
                "training_sha256": lineage["training_sha256"],
                "evaluation_sha256": lineage["evaluation_sha256"],
            },
        )
        number = str(len(self.versions) + 1)
        directory = self.directory / "bundles" / number
        digest = export_model(
            model,
            directory,
            model_version=number,
            run_id=run.info.run_id,
            lineage={**lineage, "measurements": measurements},
        )
        self.client.log_batch(
            run.info.run_id, metrics=[Metric(k, float(v), 0, 0) for k, v in measurements.items()]
        )
        self.client.log_artifacts(run.info.run_id, str(directory), artifact_path="bundle")
        registered = self.client.create_model_version(
            MODEL_NAME, directory.as_uri(), run_id=run.info.run_id, tags={"receipt_sha256": digest}
        )
        if str(registered.version) != number:
            raise ValueError("Unexpected CT registry version")
        self.client.set_terminated(run.info.run_id)
        self.versions[number] = {
            "directory": str(directory),
            "receipt_sha256": digest,
            "run_id": run.info.run_id,
        }
        if number == "1":
            self.client.set_registered_model_alias(MODEL_NAME, "champion", "1")
            atomic_json(
                self.directory / "state.json", {"champion": "1", "phase": "active", "generation": 0}
            )
        elif number == "2":
            self.client.set_registered_model_alias(MODEL_NAME, "challenger", "2")
        write_new(self.directory / ("version-" + number + ".json"), self.versions[number])
        self.verify(number)
        return self.versions[number]

    def verify(self, number):
        item = self.versions[number]
        model, metadata, receipt = load_model(item["directory"], item["receipt_sha256"])
        current = self.client.get_model_version(MODEL_NAME, number)
        run = self.client.get_run(current.run_id)
        if (
            current.run_id != item["run_id"]
            or receipt["run_id"] != current.run_id
            or receipt["model_version"] != number
            or current.tags["receipt_sha256"] != item["receipt_sha256"]
            or run.info.status != "FINISHED"
            or run.data.metrics != metadata["measurements"]
        ):
            raise ValueError("CT registry/receipt disagreement")
        return model, metadata, receipt

    def state(self):
        return json.loads((self.directory / "state.json").read_text())

    def event(self, phase, **details):
        paths = sorted((self.directory / "journal").glob("*.json"))
        previous = None
        for index, path in enumerate(paths):
            item = json.loads(path.read_text())
            if item["sequence"] != index or item["previous_sha256"] != previous:
                raise ValueError("CT journal integrity failure")
            previous = sha256(path)
        write_new(
            self.directory / "journal" / f"{len(paths):05d}-{phase}-{uuid4().hex[:8]}.json",
            {
                "sequence": len(paths),
                "previous_sha256": previous,
                "phase": phase,
                **details,
            },
        )

    def promote(self, evidence, policy, staging, *, expected_generation=0):
        """Verify live API before commit; a failed activation restores the prior alias and API."""
        with writer_lock(self.directory):
            state = self.state()
            if state != {"champion": "1", "phase": "active", "generation": expected_generation}:
                raise ValueError("CT state/generation conflict")
            if str(self.client.get_model_version_by_alias(MODEL_NAME, "champion").version) != "1":
                raise ValueError("CT champion alias conflict")
            for number in ("1", "2"):
                self.verify(number)
            for number, current_key, anchor_key in (
                ("1", "champion", "anchor_champion"),
                ("2", "challenger", "anchor_challenger"),
            ):
                _, metadata, _ = self.verify(number)
                recorded = metadata["measurements"]
                if any(
                    evidence[current_key][name] != recorded["current_" + name]
                    or evidence[anchor_key][name] != recorded["anchor_" + name]
                    for name in ("average_precision", "recall")
                ):
                    raise ValueError("Gate evidence differs from the immutable experiment")
                if (
                    evidence["dummy_ap"] != recorded["current_dummy_ap"]
                    or evidence["anchor_dummy_ap"] != recorded["anchor_dummy_ap"]
                ):
                    raise ValueError("Dummy evidence differs from the immutable experiment")
            gate = quality_gate(evidence, policy)
            if not gate["eligible"]:
                self.event("rejected", gate=gate)
                return {"status": "REJECT", "gate": gate, "state": state}
            self.event("intent", gate=gate)
            atomic_json(
                self.directory / "state.json",
                {"champion": "1", "phase": "blocked", "generation": state["generation"] + 1},
            )
            try:
                self.client.set_registered_model_alias(MODEL_NAME, "champion", "2")
                self.event("alias_green")
                atomic_json(
                    self.directory / "state.json",
                    {"champion": "2", "phase": "verifying", "generation": state["generation"] + 2},
                )
                staging.confirm("2")
                for number in ("1", "2"):
                    self.verify(number)
                if (
                    str(self.client.get_model_version_by_alias(MODEL_NAME, "champion").version)
                    != "2"
                ):
                    raise ValueError("CT alias changed during activation")
                atomic_json(
                    self.directory / "state.json",
                    {"champion": "2", "phase": "active", "generation": state["generation"] + 3},
                )
                staging.confirm("2")
                self.event("committed", evidence=evidence)
                return {"status": "PROMOTED", "gate": gate, "state": self.state()}
            except Exception as error:
                atomic_json(
                    self.directory / "state.json",
                    {"champion": "1", "phase": "blocked", "generation": state["generation"] + 3},
                )
                self.verify("1")
                if str(
                    self.client.get_model_version_by_alias(MODEL_NAME, "champion").version
                ) not in {
                    "1",
                    "2",
                }:
                    raise ValueError("Unknown CT alias; routing stays blocked") from error
                self.client.set_registered_model_alias(MODEL_NAME, "champion", "1")
                # Verify the retained BLUE directly before enabling it.
                staging.ready("1")
                atomic_json(
                    self.directory / "state.json",
                    {"champion": "1", "phase": "active", "generation": state["generation"] + 4},
                )
                try:
                    staging.confirm("1")
                except Exception:
                    atomic_json(
                        self.directory / "state.json",
                        {
                            "champion": "1",
                            "phase": "blocked",
                            "generation": state["generation"] + 5,
                        },
                    )
                    raise
                self.event("rolled_back", reason=type(error).__name__)
                return {"status": "ROLLED_BACK", "gate": gate, "state": self.state()}
