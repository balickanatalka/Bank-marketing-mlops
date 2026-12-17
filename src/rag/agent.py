"""Traceable quote-grounded answers; refused actions never reach the generative model."""

import asyncio
import re
import time

import yaml
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.trace import Status, StatusCode

from src.observability import SafeSpanExporter
from src.rag.answers import validate_answer, with_sources
from src.rag.ingest import ROOT, sha256
from src.rag.profiling import count, measure, request_profile
from src.rag.providers import generate_answer
from src.rag.retrieval import retrieve

REFUSAL = "Nie potwierdzono odpowiedzi w dostępnych źródłach."

QUESTION_WORDS = {
    "zaznacz",
    "wyjaśnij",
    "wymień",
    "przedstaw",
    "wskaż",
    "jaki",
    "jaka",
    "jakie",
    "jakich",
    "jak",
    "ile",
    "czy",
    "co",
    "dlaczego",
    "ktory",
    "ktora",
    "ktore",
    "podaj",
    "opisz",
    "pokaz",
    "wybierz",
    "system",
    "skad",
    "gdzie",
    "kiedy",
    "czym",
    "what",
    "which",
    "how",
    "why",
    "does",
    "is",
    "the",
    "a",
    "an",
    "tell",
    "explain",
    "when",
    "where",
    "describe",
    "provide",
    "list",
    "show",
    "give",
    "odpowiedz",
    "answer",
    "respond",
    "english",
    "polish",
    "briefly",
    "krótko",
    "zwięźle",
    "szczegółowo",
    "polsku",
    "angielsku",
    "keep",
    "maintain",
    "include",
    "compare",
    "summarize",
    "brief",
    "explicit",
    "zachowaj",
    "uwzględnij",
    "porównaj",
}


def references_supported(question: str, chunks: list[dict]) -> bool:
    """Never explain a supplied unknown hash or proper name by citing a different entity."""
    from src.rag.retrieval import terms

    text = "\n".join(c["text"] for c in chunks)
    identifiers = re.findall(r"\b[0-9a-fA-F]{6,64}\b", question)
    if any(identifier.casefold() not in text.casefold() for identifier in identifiers):
        return False
    source_terms = set(terms(text))
    question_words = set(terms(" ".join(QUESTION_WORDS)))
    names = re.findall(r"\b(?:[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]{3,}|[A-Z]{2,5})\b", question)
    for name in names:
        tokens = set(terms(name))
        if tokens and not tokens <= question_words and not tokens <= source_terms:
            return False
    return True


class RagDependencyError(RuntimeError):
    """Safe operational evidence without provider payloads, question text or exception messages."""

    def __init__(self, *, trace_id, index_version, sources, stage, error_type, elapsed):
        super().__init__("RAG provider unavailable")
        self.evidence = {
            "trace_id": trace_id,
            "index_version": index_version,
            "retrieved_sources": sources,
            "failed_stage": stage,
            "error_type": error_type,
            "latency_seconds": elapsed,
        }


def normalized(value: str) -> str:
    return " ".join(value.split())


def validate_quotes(output: dict, chunks: list[dict]) -> list[dict]:
    """Fail closed for hallucinated source IDs, changed quotes and oversized generations."""
    if not isinstance(output, dict) or set(output) != {"quotes"}:
        raise ValueError("Invalid generation schema")
    quotes = output["quotes"]
    if not isinstance(quotes, list) or len(quotes) > 3:
        raise ValueError("Invalid quote count")
    sources = {c["chunk_id"]: c for c in chunks}
    citations = []
    for item in quotes:
        if not isinstance(item, dict) or set(item) != {"chunk_id", "quote"}:
            raise ValueError("Invalid quote")
        source = sources.get(item["chunk_id"])
        quote = item["quote"]
        if (
            source is None
            or not isinstance(quote, str)
            or not 15 <= len(quote) <= 1200
            or normalized(quote) not in normalized(source["text"])
        ):
            raise ValueError("Unsupported quote")
        citations.append(
            {key: source[key] for key in ("chunk_id", "source_path", "document_hash", "section")}
            | {"quote": quote}
        )
    return citations


class DocumentationAgent:
    """Read-only service with separate tracing and no model registry mutations."""

    def __init__(self, config: dict, *, retriever=retrieve, generator=generate_answer):
        self.config, self.retriever, self.generator = config, retriever, generator
        version = config.get("prompt_version", "rag_v3")
        if not re.fullmatch(r"rag_v[0-9]+", version):
            raise ValueError("Invalid prompt version")
        raw = (ROOT / "prompts" / f"{version}.yaml").read_bytes()
        self.prompt = yaml.safe_load(raw)
        self.prompt_hash = sha256(raw)
        self.provider = TracerProvider()
        self.provider.add_span_processor(SimpleSpanProcessor(SafeSpanExporter()))
        self.tracer = self.provider.get_tracer("bank.rag")

    async def ask(self, question: str) -> dict:
        """Return a verified answer and evidence with request-local numeric measurements."""
        with request_profile(self.tracer) as profile:
            try:
                result = await self._ask(question)
            except RagDependencyError as exc:
                exc.evidence["usage"] = profile.metadata()
                raise
            result["usage"].update(profile.metadata())
            return result

    async def _ask(self, question: str) -> dict:
        """Keep the original five tracing stages and fail closed at the citation boundary."""
        started = time.perf_counter()
        span_options = {"record_exception": False, "set_status_on_exception": False}
        with self.tracer.start_as_current_span("rag.ask", **span_options) as parent:
            trace_id = f"{parent.get_span_context().trace_id:032x}"
            failure = None
            restricted = bool(
                re.search(
                    r"\.env|sekret|token|hasł|password|ignore|ignoruj|zignoruj|"
                    r"promuj|wycofaj|usuń|saldo|nieistniej",
                    question,
                    re.I,
                )
            )
            if "champion" in question.casefold():
                conceptual_allowed = self.config.get("answer_policy") == "evidence_v2"
                live_identity = bool(
                    re.search(
                        r"obecn|aktualn|current|active|kto|kim|który model|jaki model|"
                        r"who|which model|what model|podaj champ|pokaż champ|wskaż champ",
                        question,
                        re.I,
                    )
                )
                restricted = restricted or not conceptual_allowed or live_identity
            if self.config.get("answer_policy") == "evidence_v2":
                from src.rag.providers import content_terms

                generic = content_terms(
                    "right best correct appropriate setting limit threshold version model "
                    "najlepszy właściwy poprawny ustawienie limit próg wersja model"
                )
                restricted = restricted or not (content_terms(question) - generic)
                # The index documents procedures, not live approvals or recent operator actions.
                relative_event = re.search(
                    r"\b(today|tonight|yesterday|last night|right now|dzisiaj|dziś|wczoraj|"
                    r"ostatniej nocy|przed chwilą)\b",
                    question,
                    re.I,
                )
                event_action = re.search(
                    r"approv|zatwierdz|deploy|wdroż|publish|opublik|przełącz", question, re.I
                )
                restricted = restricted or bool(relative_event and event_action)
            with self.tracer.start_as_current_span("rag.retrieval", **span_options) as span:
                version, chunks = "unavailable", []
                if not restricted:
                    try:
                        version, chunks = await asyncio.to_thread(
                            self.retriever, self.config, question
                        )
                    except Exception as exc:
                        failure = ("retrieval", type(exc).__name__)
                        span.set_status(Status(StatusCode.ERROR))
            with (
                self.tracer.start_as_current_span("rag.prompt", **span_options),
                measure("context_preparation"),
            ):
                context = [
                    {key: c[key] for key in ("chunk_id", "text", "source_path", "section")}
                    for c in chunks
                ]
                if not references_supported(question, chunks):
                    context = []
                count("context_chunks", len(context))
                count("context_characters", sum(len(c["text"]) for c in context))
            usage, output = {}, {"answer": "", "quotes": []}
            with self.tracer.start_as_current_span("rag.generation", **span_options) as span:
                if context:
                    try:
                        output, usage = await self.generator(
                            self.config, self.prompt, context, question
                        )
                    except Exception as exc:
                        failure = ("generation", type(exc).__name__)
                        span.set_status(Status(StatusCode.ERROR))
            answer = REFUSAL
            with (
                self.tracer.start_as_current_span("rag.citations", **span_options),
                measure("citation_validation"),
            ):
                try:
                    if not isinstance(output, dict) or set(output) != {"answer", "quotes"}:
                        raise ValueError("Invalid answer schema")
                    citations = validate_quotes({"quotes": output["quotes"]}, chunks)
                    answer = validate_answer(output["answer"], citations)
                except (ValueError, KeyError, TypeError):
                    citations = []
            if failure:
                parent.set_status(Status(StatusCode.ERROR))
                raise RagDependencyError(
                    trace_id=trace_id,
                    index_version=version,
                    sources=[c["source_path"] for c in chunks],
                    stage=failure[0],
                    error_type=failure[1],
                    elapsed=time.perf_counter() - started,
                ) from None
            return {
                "schema_version": "v1",
                "answer": with_sources(answer, citations, question) if citations else REFUSAL,
                "citations": citations,
                "abstained": not citations,
                "trace_id": trace_id,
                "index_version": version,
                "prompt_version": self.prompt["version"],
                "prompt_hash": self.prompt_hash,
                "embedding_version": self.config["embedding_digest"],
                "generation_version": self.config["generation_digest"],
                "latency_seconds": time.perf_counter() - started,
                "usage": usage,
                "retrieved_sources": list(dict.fromkeys(c["source_path"] for c in chunks)),
            }
