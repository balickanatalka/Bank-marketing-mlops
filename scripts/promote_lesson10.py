"""Fail-closed promotion and interrupted-transition recovery for one synthetic demo release."""

import math
from pathlib import Path
from uuid import uuid4

from scripts.prepare_lesson10 import artifact_base, file_sha256, read_json, write_json
from scripts.promotion_data import record_hash, records
from scripts.promotion_state import RouteReader, writer_lock
from src.serving_bundle import load_bundle

POLICY = {
    "minimum_unique_records": 200,
    "max_shadow_errors": 0,
    "max_shadow_skipped": 0,
    "max_blue_ms": 2000.0,
    "max_green_ms": 500.0,
}


def validate_shadow(proof):
    """Count only uniquely identified completed comparisons with exact v1/v2 identities."""
    rows = proof["observations"]
    expected = {record_hash(r) for r in records()}
    hashes = [r["record_sha256"] for r in rows]
    if (
        len(rows) < POLICY["minimum_unique_records"]
        or len(set(hashes)) != len(rows)
        or set(hashes) != expected
        or len({r["request_id"] for r in rows}) != len(rows)
    ):
        raise ValueError("Insufficient unique shadow coverage")
    for row in rows:
        if (
            row["status"] != 200
            or row["blue_version"] != "1"
            or row["green_version"] != "2"
            or row["completed"] is not True
            or row["record_count"] != 1
        ):
            raise ValueError("Incomplete or mismatched shadow observation")
        for slot in ["blue", "green"]:
            value = row[slot + "_ms"]
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or not 0 <= value <= POLICY["max_" + slot + "_ms"]
            ):
                raise ValueError("Shadow latency gate failed")
    counts = proof["delta_counts"]
    if any(
        proof["session_counts"].get(key, 0)
        for key in ["shadow_failed", "shadow_skipped_full", "blue_failed", "client_overloaded"]
    ):
        raise ValueError("Release-wide shadow error cannot be hidden by sample boundaries")
    if (
        counts.get("shadow_enqueued") != len(rows)
        or counts.get("shadow_completed") != len(rows)
        or counts.get("blue_completed") != len(rows)
        or any(
            counts.get(key, 0) != 0
            for key in [
                "shadow_failed",
                "shadow_skipped_full",
                "shadow_skipped_blue_failure",
                "client_overloaded",
                "blue_failed",
            ]
        )
        or proof["queue_depth"] != 0
        or proof["shadow_inflight"] != 0
    ):
        raise ValueError("Shadow errors/skips/pending work block promotion")
    return {
        "status": "PASS",
        "unique_completed_records": len(rows),
        "failed": 0,
        "skipped": 0,
        "max_blue_ms": max(r["blue_ms"] for r in rows),
        "max_green_ms": max(r["green_ms"] for r in rows),
    }


class Controller:
    """Serialize alias plus routing changes; compensate only unfinished stage-4 transitions."""

    def __init__(self, directory, manifest_sha256, store, io):
        self.directory = Path(directory).resolve()
        if not self.directory.is_relative_to(artifact_base()):
            raise ValueError("Release outside isolated artifacts")
        self.control = self.directory / "control"
        self.manifest = read_json(self.control / "release.json")
        self.reader = RouteReader(self.control, self.manifest["release_id"], manifest_sha256)
        self.reader.snapshot(allow_expired=True)
        if (
            self.manifest["scope"] != "lesson10_stage4_synthetic"
            or self.manifest["security_accepted"] is not False
            or self.manifest["policy"] != POLICY
            or store.directory.resolve() != (self.directory / "registry").resolve()
            or store.name != self.manifest["model_name"]
        ):
            raise ValueError("Registry/release scope mismatch")
        self.store, self.io = store, io
        self.journal = self.directory / "journal"
        self.journal.mkdir(exist_ok=True)

    def events(self):
        """Verify an append-only hash chain before trusting a transition history."""
        previous = None
        result = []
        for index, path in enumerate(sorted(self.journal.glob("*.json")), 1):
            item = read_json(path)
            if (
                item["sequence"] != index
                or item["previous_sha256"] != previous
                or item["release_id"] != self.manifest["release_id"]
            ):
                raise ValueError("Transition journal integrity failure")
            result.append(item)
            previous = file_sha256(path)
        return result

    def event(self, phase, **details):
        events = self.events()
        previous = sorted(self.journal.glob("*.json"))
        value = {
            "sequence": len(events) + 1,
            "release_id": self.manifest["release_id"],
            "phase": phase,
            "previous_sha256": file_sha256(previous[-1]) if previous else None,
            **details,
        }
        write_json(self.journal / f"{len(events) + 1:06d}-{phase}-{uuid4().hex[:8]}.json", value)
        return value

    def identity(self, slots=("blue", "green")):
        """Verify both immutable bundles and the corresponding new-registry packaging runs."""
        for name, expected_hash in self.manifest["files"].items():
            if Path(name).name != name or file_sha256(self.directory / name) != expected_hash:
                raise ValueError("Release code/configuration integrity failure")
        decisions = {}
        for slot, version in [("blue", "1"), ("green", "2")]:
            if slot not in slots:
                continue
            expected = self.manifest["models"][slot]
            _, metadata, receipt = load_bundle(Path(expected["bundle"]), expected["receipt_sha256"])
            current = self.store.client.get_model_version(self.store.name, version)
            registered = self.store.metadata(version)
            if (
                expected["version"] != version
                or receipt["model_version"] != version
                or receipt["model_name"] != self.store.name
                or metadata != registered
                or current.run_id != expected["release_packaging_run_id"]
                or metadata["source_run_id"] != expected["source_run_id"]
                or metadata["source_model_sha256"] != expected["source_model_sha256"]
                or receipt["package_manifest_sha256"] != expected["package_manifest_sha256"]
                or receipt["packaging_run_id"] != expected["packaging_run_id"]
            ):
                raise ValueError("Bundle/registry/deployment identity mismatch")
            decisions[slot] = {"version": version, "model_sha256": metadata["source_model_sha256"]}
        return decisions

    def gates(self, proof_path, proof_sha256, expected_generation):
        """Require complete new evidence; no old six-request sample can qualify."""
        state = self.reader.snapshot()
        if (
            state["phase"] != "active"
            or state["slot"] != "blue"
            or state["generation"] != expected_generation
        ):
            raise ValueError("Routing version conflict")
        if self.store.aliases() != {"champion": "1", "challenger": "2"}:
            raise ValueError("Alias/configuration mismatch")
        if any(event["phase"] == "intent" for event in self.events()):
            raise ValueError("One activation attempt per release; prepare a new release")
        identities = self.identity()
        blue = self.store.check("1")
        green = self.store.check("2")
        if (
            blue["eligible"] is not True
            or green["eligible"] is not True
            or green["champion"] != "1"
        ):
            raise ValueError("Quality gate failed")
        proof_path = Path(proof_path).resolve()
        if not proof_path.is_relative_to(self.directory) or file_sha256(proof_path) != proof_sha256:
            raise ValueError("Shadow proof anchor mismatch")
        proof = read_json(proof_path)
        if (
            proof["release_id"] != self.manifest["release_id"]
            or proof["manifest_sha256"] != self.reader.manifest_sha256
        ):
            raise ValueError("Shadow belongs to another release")
        shadow = validate_shadow(proof)
        self.io.preflight(self.manifest)
        self.io.confirm("1")
        self.io.shadow_health()
        return {
            "status": "PASS",
            "identities": identities,
            "quality": {"blue": blue, "green": green},
            "shadow": shadow,
            "deployment_http": "PASS",
            "policy": POLICY,
            "proof_sha256": proof_sha256,
        }

    def _restore_blue(self):
        """Compensate a partial operation; never roll back an already committed release."""
        state = self.reader.snapshot(allow_expired=True)
        state = self.reader.replace(state["generation"], "blue", "blocked")
        aliases = self.store.aliases()
        if aliases.get("champion") not in {"1", "2"} or aliases.get("challenger") != "2":
            raise ValueError("Unknown alias state: routing remains blocked")
        self.identity(("blue",))
        if aliases["champion"] == "2":
            receipts = [
                p
                for p in self.store.directory.glob("transition-*.json")
                if (r := read_json(p)).get("status") == "applied"
                and r.get("previous") == "1"
                and r.get("target") == "2"
                and r.get("action") == "promote"
            ]
            if len(receipts) != 1:
                raise ValueError("No unique applied alias receipt; routing remains blocked")
            self.store.rollback(receipts[0].name, expected="2", approved=True)
        if self.store.aliases().get("champion") != "1":
            raise ValueError("Blue registry compensation failed")
        self.io.blue_ready()
        self.reader.replace(state["generation"], "blue", "active")
        self.io.confirm("1")
        self.event("recovered_blue", generation=self.reader.snapshot()["generation"])

    def recover(self):
        """Explicitly recover an interrupted promotion, not a failure of a committed green."""
        with writer_lock(self.directory):
            events = self.events()
            if not any(e["phase"] == "intent" for e in events) or any(
                e["phase"] in {"committed", "recovered_blue"} for e in events
            ):
                raise ValueError("No unfinished promotion to recover")
            self._restore_blue()

    def promote(self, proof_path, proof_sha256, *, expected_generation, checkpoint=None):
        """Perform one approved BLUE→GREEN transition; return only after final HTTP confirmation."""
        with writer_lock(self.directory):
            try:
                gates = self.gates(proof_path, proof_sha256, expected_generation)
            except Exception as exc:
                self.event("rejected", reason=type(exc).__name__)
                raise
            self.event("intent", expected="1", target="2", gates=gates)
            try:
                state = self.reader.replace(expected_generation, "blue", "blocked")
                self.io.quiesce()
                receipt = self.store.promote("2", expected="1", approved=True)
                self.event("registry_green", receipt=receipt)
                if checkpoint:
                    checkpoint("after_alias")
                if self.store.aliases().get("champion") != "2":
                    raise ValueError("Alias write not confirmed")
                state = self.reader.replace(state["generation"], "green", "verifying", lease=5)
                self.io.confirm("2")
                self.identity()
                if self.store.aliases() != {"champion": "2", "challenger": "2"}:
                    raise ValueError("Alias changed during verification")
                self.reader.snapshot()  # An expired verification lease cannot become committed.
                self.reader.replace(state["generation"], "green", "active")
                self.io.confirm("2")
                if self.store.aliases() != {"champion": "2", "challenger": "2"}:
                    raise ValueError("Final registry/routing mismatch")
                result = {
                    "status": "PASS",
                    "release_id": self.manifest["release_id"],
                    "aliases": self.store.aliases(),
                    "routing": self.reader.snapshot(),
                    "gates": gates,
                }
                self.event("committed", result=result)
                return result
            except Exception as exc:
                self.event("activation_failed", reason=type(exc).__name__)
                self._restore_blue()
                raise
