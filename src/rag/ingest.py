"""Allowlisted Markdown snapshots and deterministic, content-addressed Qdrant indexes."""

import hashlib
import json
import math
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import httpx
import yaml

from src.rag.profiling import count, remember_vectors, request_vectors, timed

ROOT = Path(__file__).resolve().parents[2]


def evaluation_files(root: Path, config_path: Path | None = None) -> list[Path]:
    """Include executable source and runtime/configuration pins in every evaluation snapshot."""
    paths = [
        *sorted((root / "src").rglob("*.py")),
        *[
            root / name
            for name in (
                "scripts/evaluate_rag.py",
                "scripts/review_rag.py",
                "uv.lock",
                "pyproject.toml",
                ".python-version",
                "configs/rag.yaml",
            )
        ],
    ]
    if config_path is not None and config_path not in paths:
        paths.append(config_path)
    return paths


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def strip_frontmatter(text: str) -> str:
    """Remove leading document metadata from answer content while preserving source line numbers."""
    match = re.match(r"\A---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", text, re.S)
    return "\n" * match.group().count("\n") + text[match.end() :] if match else text


def load_config(path: Path | None = None) -> dict:
    """Load repo-owned configuration; service URLs must remain loopback-only."""
    from urllib.parse import urlparse

    config = yaml.safe_load((path or ROOT / "configs/rag.yaml").read_text(encoding="utf-8"))
    if config.get("answer_policy", "legacy_v1") not in {"legacy_v1", "evidence_v2"}:
        raise ValueError("Invalid answer policy")
    for key, default, low, high in (
        ("maximum_citations", 3, 1, 3),
        ("generation_fact_limit", 24, 12, 32),
    ):
        value = config.get(key, default)
        if type(value) is not int or not low <= value <= high:
            raise ValueError("Invalid evidence budget")
    for key in ("query_aliases", "source_hints"):
        values = config.get(key, {})
        if not isinstance(values, dict) or any(
            not isinstance(name, str)
            or not isinstance(aliases, list)
            or not aliases
            or any(not isinstance(alias, str) or not alias.strip() for alias in aliases)
            for name, aliases in values.items()
        ):
            raise ValueError("Invalid query aliases or source hints")
    for key in ("ollama_url", "qdrant_url"):
        url = urlparse(config[key])
        if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1"}:
            raise ValueError("RAG providers must be local HTTP services")
    if not 1000 <= config["chunk_characters"] <= 4000:
        raise ValueError("Invalid chunk size")
    if not 0 <= config["overlap_characters"] < config["chunk_characters"] // 2:
        raise ValueError("Invalid overlap")
    if (
        type(config["top_k"]) is not int
        or not 1 <= config["top_k"] <= 5
        or type(config.get("context_characters")) is not int
        or not config["top_k"] * config["chunk_characters"] <= config["context_characters"] <= 24000
    ):
        raise ValueError("Invalid retrieval context budget")
    policy = config["evaluation_policy"]
    if (
        policy["version"] != "rag_acceptance_v1"
        or type(policy["maximum_p95_seconds"]) not in (int, float)
        or not math.isfinite(policy["maximum_p95_seconds"])
        or policy["maximum_p95_seconds"] <= 0
        or policy["minimum_groundedness"] != 0.9
        or policy["minimum_relevance"] != 0.9
    ):
        raise ValueError("Invalid RAG acceptance policy")
    for path, aliases in config.get("source_hints", {}).items():
        if (
            path not in config["documents"]
            or not aliases
            or any(not isinstance(alias, str) or not alias.strip() for alias in aliases)
        ):
            raise ValueError("Source hints must refer to allowlisted documents")
    return config


def source_file(root: Path, relative: str) -> Path:
    """Reject traversal, symlinks, non-Markdown and oversized documents before reading."""
    candidate = root / relative
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("Invalid source path")
    if any(part.is_symlink() for part in [candidate, *candidate.parents] if part != root):
        raise ValueError("Symlink source forbidden")
    path = candidate.resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or path.suffix != ".md":
        raise ValueError("Source outside Markdown allowlist")
    if path.stat().st_size > 512_000:
        raise ValueError("Oversized source")
    return path


@timed("snapshot")
def snapshot(config: dict, root: Path = ROOT) -> tuple[str, list[dict]]:
    """Preserve section, hash, version and mtime; index identity excludes unstable mtimes."""
    chunks, manifest = [], []
    size, overlap = config["chunk_characters"], config["overlap_characters"]
    for relative in sorted(set(config["documents"])):
        path = source_file(root, relative)
        raw = path.read_bytes()
        digest = sha256(raw)
        manifest.append((relative, digest))
        text = strip_frontmatter(raw.decode("utf-8-sig").replace("\r\n", "\n"))
        section, section_start, buffer = "Document", 1, []

        def append_section(heading, lines, start_line, relative=relative, digest=digest, path=path):
            content = "\n".join(lines).strip()
            offset = 0
            while offset < len(content):
                end = min(offset + size, len(content))
                if end < len(content):
                    boundary = content.rfind("\n\n", offset + size // 2, end)
                    if boundary < 0:
                        boundary = content.rfind(" ", offset + size // 2, end)
                    if boundary > offset:
                        end = boundary
                value = content[offset:end]
                if not value.strip():
                    break
                identity = f"{relative}:{digest}:{start_line}:{heading}:{offset}"
                chunks.append(
                    {
                        "chunk_id": str(uuid5(NAMESPACE_URL, identity)),
                        "document_id": relative,
                        "source_path": relative,
                        "document_hash": digest,
                        "document_version": digest,
                        "modified_at": datetime.fromtimestamp(
                            path.stat().st_mtime, UTC
                        ).isoformat(),
                        "section": heading,
                        "section_start_line": start_line,
                        "offset": offset,
                        "status": "current",
                        "scope": "public",
                        "text": value,
                        "text_hash": sha256(value.encode()),
                    }
                )
                if end == len(content):
                    break
                next_offset = max(offset + 1, end - overlap)
                if next_offset > 0 and not content[next_offset - 1].isspace():
                    boundary = content.find(" ", next_offset, end)
                    if boundary >= 0:
                        next_offset = boundary + 1
                offset = next_offset

        for line_number, line in enumerate(text.splitlines(), 1):
            if re.match(r"^#{1,6} ", line):
                append_section(section, buffer, section_start)
                section, section_start, buffer = line.lstrip("# "), line_number, [line]
            else:
                buffer.append(line)
        append_section(section, buffer, section_start)
    identity = {"sources": manifest, "config": config, "chunk_schema": 3}
    version = sha256(json.dumps(identity, sort_keys=True).encode())
    return version, chunks


def verify_models(config: dict) -> None:
    """Reject mutable Ollama tags whose installed digest differs from the declared weights."""
    with httpx.Client(timeout=15, trust_env=False) as client:
        response = client.get(config["ollama_url"] + "/api/tags")
        response.raise_for_status()
        models = {item["name"]: item["digest"] for item in response.json()["models"]}
    for role in ("embedding", "generation"):
        if models.get(config[f"{role}_model"]) != config[f"{role}_digest"]:
            raise ValueError(f"Pinned {role} model unavailable")


@timed("embedding")
def embed(config: dict, texts: list[str]) -> list[list[float]]:
    """Reuse duplicate embeddings only inside this request; never persist user queries."""
    cache = request_vectors()
    keys = [(config["embedding_digest"], sha256(text.encode())) for text in texts]
    missing = list(dict.fromkeys(key for key in keys if cache is None or key not in cache))
    if cache is not None:
        count("embedding_cache_hits", sum(key in cache for key in keys))
    if not missing:
        return [cache[key] for key in keys]
    unique = dict(zip(keys, texts, strict=True))
    count("embedding_calls", 1)
    with httpx.Client(timeout=180, trust_env=False) as client:
        response = client.post(
            config["ollama_url"] + "/api/embed",
            json={
                "model": config["embedding_model"],
                "input": [unique[key] for key in missing],
                "truncate": False,
            },
        )
        response.raise_for_status()
        vectors = response.json()["embeddings"]
    if len(vectors) != len(missing) or not vectors or not all(vectors):
        raise ValueError("Invalid embedding response")
    values = dict(zip(missing, vectors, strict=True))
    if cache is not None:
        remember_vectors(values)
        cache.update(values)
        return [cache[key] for key in keys]
    return [values[key] for key in keys]


def build_index(config: dict, root: Path = ROOT) -> dict:
    """Upsert only this content-addressed collection; never delete existing collections."""
    from qdrant_client import QdrantClient, models

    verify_models(config)
    version, chunks = snapshot(config, root)
    if not chunks:
        raise ValueError("Empty knowledge base")
    client = QdrantClient(url=config["qdrant_url"], timeout=30, trust_env=False)
    collection = "bank_rag_" + version
    # Embedding deduplication retains every source's independent provenance.
    unique = {chunk["text_hash"]: chunk["text"] for chunk in chunks}
    vectors = {}
    items = list(unique.items())
    for start in range(0, len(items), 16):
        batch = items[start : start + 16]
        vectors.update(
            zip([key for key, _ in batch], embed(config, [text for _, text in batch]), strict=True)
        )
    if not client.collection_exists(collection):
        client.create_collection(
            collection,
            vectors_config=models.VectorParams(
                size=len(next(iter(vectors.values()))), distance=models.Distance.COSINE
            ),
        )
    for start in range(0, len(chunks), 32):
        client.upsert(
            collection,
            points=[
                models.PointStruct(id=c["chunk_id"], vector=vectors[c["text_hash"]], payload=c)
                for c in chunks[start : start + 32]
            ],
            wait=True,
        )
    count = client.count(collection, exact=True).count
    client.close()
    if count != len(chunks):
        raise ValueError("Index point count mismatch")
    return {"index_version": version, "collection": collection, "chunks": count}
