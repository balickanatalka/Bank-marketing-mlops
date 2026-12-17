"""Detect failures of committed GREEN and restore the verified BLUE release, fail closed."""

import math
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml

from scripts.prepare_lesson10 import read_json
from scripts.promotion_state import writer_lock
from src.serving_contract import PredictResponse


@dataclass(frozen=True)
class RollbackPolicy:
    """Require consecutive bad probes; a successful probe resets the streak."""

    consecutive_failures: int = 3
    maximum_prediction_ms: float = 500.0
    probe_interval_seconds: float = 1.0

    def __post_init__(self):
        if type(self.consecutive_failures) is not int or not 1 <= self.consecutive_failures <= 100:
            raise ValueError("Invalid consecutive failure threshold")
        for value in (self.maximum_prediction_ms, self.probe_interval_seconds):
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError("Rollback timing must be finite and positive")

    @classmethod
    def load(cls, path):
        """Load an explicit operator policy; unknown fields fail rather than being ignored."""
        return cls(**yaml.safe_load(path.read_text(encoding="utf-8")))


class Watchdog:
    """Use a stage-4 Controller, its writer lock and receipt; never use stage-4 recover()."""

    def __init__(self, controller, policy):
        self.controller = controller
        self.policy = policy

    def _history(self):
        c = self.controller
        events = c.events()
        commits = [e for e in events if e["phase"] == "committed"]
        if len(commits) != 1 or any(e["phase"] == "rollback_committed" for e in events):
            raise ValueError("Exactly one committed GREEN, without a completed rollback, required")
        if any(
            e["phase"] in {"rollback_sample", "rollback_intent"}
            and e["policy"] != asdict(self.policy)
            for e in events
        ):
            raise ValueError("Cannot change rollback policy during monitoring or recovery")
        return events, commits[0]

    def sample(self):
        """Persist one bounded transport probe; automatically roll back at the threshold.

        Transport implements confirm(version), blue_ready() and quiesce(). It must
        enforce an I/O timeout. Only response metadata is persisted, never input records.
        """
        c = self.controller
        with writer_lock(c.directory):
            events, commit = self._history()
            if any(e["phase"] == "rollback_intent" for e in events):
                raise ValueError("Interrupted rollback requires explicit resume")
            state = c.reader.snapshot()
            if (
                state != commit["result"]["routing"]
                or state["slot"] != "green"
                or state["phase"] != "active"
                or c.store.aliases() != {"champion": "2", "challenger": "2"}
            ):
                raise ValueError("Committed alias/routing identity mismatch")
            # Integrity errors require diagnosis; they must not be disguised as an HTTP outage.
            c.identity(("blue",))
            reason, elapsed = None, None
            try:
                reply = c.io.confirm("2")
                parsed = PredictResponse.model_validate(reply["body"])
                elapsed = reply["elapsed_ms"]
                if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
                    reason, elapsed = "invalid_latency", None
                elif (
                    reply["status"] != 200
                    or parsed.model_version != "2"
                    or parsed.model_name != c.store.name
                    or reply["request_id"] != parsed.request_id
                ):
                    reason = "prediction_identity"
                elif elapsed > self.policy.maximum_prediction_ms:
                    reason = "prediction_latency"
            except (OSError, ValueError, RuntimeError, KeyError, TypeError):
                reason, elapsed = "prediction_unavailable", None
            streak = 0
            for event in reversed(events):
                if event["phase"] == "rollback_sample":
                    if event["healthy"]:
                        break
                    streak += 1
            streak = streak + 1 if reason else 0
            sample = c.event(
                "rollback_sample",
                policy=asdict(self.policy),
                healthy=reason is None,
                reason=reason,
                prediction_ms=elapsed,
                consecutive_failures=streak,
                observed_at=datetime.now(UTC).isoformat(),
            )
            if streak < self.policy.consecutive_failures:
                return {"status": "healthy" if reason is None else "observing", "sample": sample}
            detected = time.monotonic()
            c.event(
                "rollback_intent",
                policy=asdict(self.policy),
                expected_generation=state["generation"],
                alert_sequence=sample["sequence"],
                detected_at=sample["observed_at"],
            )
            return self._restore(detected, resumed=False)

    def resume(self):
        """Retry only a verifiable interrupted stage-5 rollback; keep unknown state blocked."""
        c = self.controller
        with writer_lock(c.directory):
            events, _ = self._history()
            if len([e for e in events if e["phase"] == "rollback_intent"]) != 1:
                raise ValueError("No unique interrupted stage-5 rollback")
            return self._restore(time.monotonic(), resumed=True)

    def _restore(self, started, *, resumed):
        c = self.controller
        state = c.reader.snapshot(allow_expired=True)
        intents = [e for e in c.events() if e["phase"] == "rollback_intent"]
        if len(intents) != 1:
            raise ValueError("No unique rollback intent")
        expected = intents[0]["expected_generation"]
        if (
            (not resumed and state["generation"] != expected)
            or state["generation"] < expected
            or (state["slot"] == "green" and state["generation"] != expected)
            or (state["slot"] == "blue" and state["generation"] <= expected)
            or (state["slot"], state["phase"])
            not in {("green", "active"), ("blue", "blocked"), ("blue", "active")}
        ):
            raise ValueError("Unexpected rollback routing state")
        # Stop new traffic before checking dependencies. Failure always leaves a blocked route.
        state = c.reader.replace(state["generation"], "blue", "blocked")
        try:
            c.identity(("blue",))
            aliases = c.store.aliases()
            if aliases not in (
                {"champion": "2", "challenger": "2"},
                {"champion": "1", "challenger": "2"},
            ):
                raise ValueError("Unknown alias state")
            c.io.quiesce()
            c.io.blue_ready()
            events = c.events()
            receipts = [e["receipt"] for e in events if e["phase"] == "registry_green"]
            if len(receipts) != 1:
                raise ValueError("No unique promotion receipt")
            receipt = receipts[0]
            name = receipt["event"]
            if Path(name).name != name or not name.startswith("transition-"):
                raise ValueError("Invalid promotion receipt path")
            original = read_json(c.store.directory / name)
            if original != {
                "action": "promote",
                "previous": "1",
                "target": "2",
                "status": "applied",
            }:
                raise ValueError("Promotion receipt mismatch")
            if receipt != {**original, "event": name}:
                raise ValueError("Journal and registry receipt disagree")
            if aliases["champion"] == "2":
                restored = c.store.rollback(name, expected="2", approved=True)
                c.event("rollback_registry_blue", receipt=restored)
            else:
                applied = [
                    read_json(p)
                    for p in c.store.directory.glob("transition-*.json")
                    if read_json(p).get("action") == "rollback"
                ]
                if applied != [
                    {"action": "rollback", "previous": "2", "target": "1", "status": "applied"}
                ]:
                    raise ValueError("No unique applied rollback receipt")
            if c.store.aliases() != {"champion": "1", "challenger": "2"}:
                raise ValueError("BLUE alias not confirmed")
            c.io.blue_ready()
            c.reader.replace(state["generation"], "blue", "active")
            c.io.confirm("1")
            if c.store.aliases() != {"champion": "1", "challenger": "2"}:
                raise ValueError("Alias changed during BLUE verification")
            result = {
                "status": "rolled_back",
                "aliases": c.store.aliases(),
                "routing": c.reader.snapshot(),
                "attempt_seconds": time.monotonic() - started,
                "resumed": resumed,
                "restored_at": datetime.now(UTC).isoformat(),
            }
            c.event("rollback_committed", result=result)
            return result
        except Exception as exc:
            current = c.reader.snapshot(allow_expired=True)
            c.reader.replace(current["generation"], "blue", "blocked")
            c.event("rollback_failed", reason=type(exc).__name__)
            raise
