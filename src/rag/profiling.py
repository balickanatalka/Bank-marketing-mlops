"""Request-local timings and vector reuse; no question or embedding survives the request."""

import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from threading import Lock

STAGES = frozenset(
    {
        "snapshot",
        "embedding",
        "qdrant_search",
        "context_validation",
        "context_expansion",
        "passage_preparation",
        "passage_rerank",
        "llm_generation",
        "llm_verification",
        "answer_verification",
        "citation_validation",
        "model_validation",
        "context_preparation",
    }
)


@dataclass
class RequestProfile:
    """Keep numeric measurements and ephemeral vectors isolated across concurrent requests."""

    tracer: object
    seconds: dict = field(default_factory=dict)
    counts: dict = field(default_factory=dict)
    vectors: dict = field(default_factory=dict, repr=False)
    closed: bool = False
    lock: object = field(default_factory=Lock, repr=False)

    def metadata(self):
        return {"timings_seconds": dict(self.seconds), "measurements": dict(self.counts)}


_CURRENT = ContextVar("rag_request_profile", default=None)


@contextmanager
def request_profile(tracer):
    """Clear request vectors on success, abstention and error, including asynchronous calls."""
    profile = RequestProfile(tracer)
    token = _CURRENT.set(profile)
    try:
        yield profile
    finally:
        with profile.lock:
            profile.closed = True
            profile.vectors.clear()
        _CURRENT.reset(token)


@contextmanager
def measure(stage):
    """Emit bounded child spans without question, answer, exception or provider payloads."""
    if stage not in STAGES:
        raise ValueError("Unknown RAG stage")
    profile = _CURRENT.get()
    if profile is None:
        yield
        return
    started = time.perf_counter()
    try:
        with profile.tracer.start_as_current_span(
            "rag." + stage, record_exception=False, set_status_on_exception=False
        ):
            yield
    finally:
        profile.seconds[stage] = profile.seconds.get(stage, 0) + time.perf_counter() - started


def count(name, value):
    """Record only repo-controlled numeric sizes and operation counts."""
    if name not in {
        "embedding_calls",
        "embedding_cache_hits",
        "context_chunks",
        "context_characters",
        "generation_passages",
        "generation_characters",
    }:
        raise ValueError("Unknown RAG measurement")
    if type(value) is not int or value < 0:
        raise ValueError("Invalid measurement")
    profile = _CURRENT.get()
    if profile is not None:
        profile.counts[name] = profile.counts.get(name, 0) + value


def request_vectors():
    """Return a snapshot; an uncancellable worker must not retain a mutable cache handle."""
    profile = _CURRENT.get()
    if profile is None:
        return None
    with profile.lock:
        return {} if profile.closed else dict(profile.vectors)


def remember_vectors(values):
    """Do not repopulate the request cache after cancellation or request completion."""
    profile = _CURRENT.get()
    if profile is not None:
        with profile.lock:
            if not profile.closed:
                profile.vectors.update(values)


def timed(stage):
    """Measure synchronous stages without changing their public call signature."""

    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            with measure(stage):
                return function(*args, **kwargs)

        return wrapped

    return decorate
