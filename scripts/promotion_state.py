"""Atomic routing state and process-safe writer lock for a local synthetic release."""

import hashlib
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_limited(path, maximum=65536):
    with Path(path).open("rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("Oversized control document")
    return json.loads(data)


@contextmanager
def writer_lock(directory):
    """Nonblocking OS lock: process death releases ownership, not a stale lock file."""
    with (Path(directory) / "promotion.lock").open("a+b") as stream:
        stream.seek(0, 2)
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def atomic_json(path, value):
    """Replace a whole new-release document; readers never observe a partial JSON file."""
    path = Path(path)
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    with temporary.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


class RouteReader:
    """Bind routing to a trusted release digest; missing/expired state never defaults to green."""

    def __init__(self, directory, release_id, manifest_sha256):
        self.directory = Path(directory)
        self.release_id = release_id
        self.manifest_sha256 = manifest_sha256

    def snapshot(self, *, allow_expired=False):
        if digest(self.directory / "release.json") != self.manifest_sha256:
            raise ValueError("Release manifest integrity failure")
        manifest = read_limited(self.directory / "release.json")
        state = read_limited(self.directory / "route.json", 8192)
        if (
            manifest["release_id"] != self.release_id
            or state["release_id"] != self.release_id
            or state["manifest_sha256"] != self.manifest_sha256
            or type(state["generation"]) is not int
            or state["generation"] < 0
            or state["slot"] not in {"blue", "green"}
            or state["version"] != {"blue": "1", "green": "2"}[state["slot"]]
            or state["phase"] not in {"active", "blocked", "verifying"}
        ):
            raise ValueError("Routing identity mismatch")
        if (
            not allow_expired
            and state["phase"] == "verifying"
            and (
                state["slot"] != "green"
                or type(state.get("valid_until")) not in (float, int)
                or not time.time() < state["valid_until"] <= time.time() + 10
            )
        ):
            raise ValueError("Unfinished activation expired")
        return state

    def __call__(self):
        state = self.snapshot()
        if state["phase"] == "blocked":
            raise ValueError("Promotion transition is blocked")
        return state["slot"]

    def replace(self, expected, slot, phase, *, lease=0):
        """Caller holds writer_lock; expected generation provides compare-and-swap semantics."""
        previous = self.snapshot(allow_expired=True)
        if previous["generation"] != expected:
            raise ValueError("Routing generation conflict")
        state = {
            **previous,
            "generation": expected + 1,
            "slot": slot,
            "version": {"blue": "1", "green": "2"}[slot],
            "phase": phase,
            "valid_until": time.time() + lease if lease else None,
        }
        atomic_json(self.directory / "route.json", state)
        return state
