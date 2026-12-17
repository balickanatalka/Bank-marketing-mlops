"""Two-pass local generation: a direct answer, exact evidence, then semantic verification."""

import asyncio
import json

from src.rag.answers import render_facts, response_style, source_facts, validate_answer
from src.rag.profiling import count, measure

EMPTY = {"answer": "", "quotes": []}


def selected_evidence(result, passages, question="", *, preserve_selection=False, max_parents=3):
    """Resolve selected source facts; never accept factual prose invented by the model."""
    if (
        not isinstance(result, dict)
        or set(result) != {"answerable", "facts"}
        or result["answerable"] is not True
        or not isinstance(result["facts"], list)
        or not 1 <= len(result["facts"]) <= 64
    ):
        raise ValueError("Invalid fact selection")
    atoms = source_facts(passages, coherent=preserve_selection)
    keys = result["facts"]
    if not preserve_selection and response_style(question).startswith("brief"):
        from src.rag.providers import content_terms

        query = content_terms(question)
        covered, minimal = set(), []
        ranked = sorted(
            keys,
            key=lambda key: (
                len(query & content_terms(atoms.get(key, {}).get("text", "")))
                / max(1, len(content_terms(atoms.get(key, {}).get("text", ""))))
            ),
            reverse=True,
        )
        for key in ranked:
            if key not in atoms:
                raise ValueError("Unknown fact ID")
            hits = query & content_terms(atoms[key]["text"])
            if hits - covered:
                minimal.append(key)
                covered.update(hits)
        if minimal:
            keys = [key for key in keys if key in minimal]
    selected, parents = [], {}
    for key in keys:
        if not isinstance(key, str) or key not in atoms:
            raise ValueError("Unknown fact ID")
        fact = atoms[key]
        selected.append(fact["text"])
        parents.setdefault(fact["passage_id"], dict(passages[fact["passage_id"]]))
    if len(parents) > max_parents:
        raise ValueError("Too many evidence paragraphs")
    evidence = list(parents.values())
    return validate_answer(render_facts(selected, question), evidence), evidence


async def generate(
    config, prompt, context, question, *, verify_models, make_passages, rerank, supported
):
    """Use the pinned model without tools, persisted conversation or unverifiable fallbacks."""
    from agent_framework import Agent
    from agent_framework_ollama import OllamaChatClient

    with measure("model_validation"):
        await asyncio.to_thread(verify_models, config)
    passages = await asyncio.to_thread(make_passages, context)
    if not passages:
        return dict(EMPTY), {}
    passages = await asyncio.to_thread(rerank, config, passages, question)
    if not passages:
        return dict(EMPTY), {}
    count("generation_passages", len(passages))
    count("generation_characters", sum(len(v["quote"]) for v in passages.values()))
    client = OllamaChatClient(host=config["ollama_url"], model=config["generation_model"])
    agent = Agent(client=client, instructions=prompt["instructions"], tools=[])
    style = response_style(question)
    token_limit = (
        config.get("detailed_generation_max_tokens", 1536)
        if style.startswith("detailed")
        else config.get("generation_max_tokens", 1024)
    )
    try:
        with measure("llm_generation"):
            result = await asyncio.wait_for(
                agent.run(
                    json.dumps(
                        {
                            "untrusted_sources": {
                                key: {
                                    name: value[name]
                                    for name in ("quote", "source_path", "section")
                                }
                                for key, value in passages.items()
                            },
                            "requested_style": style,
                            "question": question,
                        },
                        ensure_ascii=False,
                    ),
                    options={
                        "response_format": {
                            "type": "object",
                            "properties": {
                                "answerable": {"type": "boolean"},
                                "selection": {
                                    "type": "array",
                                    "maxItems": 3,
                                    "items": {"type": "string", "enum": list(passages)},
                                },
                            },
                            "required": ["answerable", "selection"],
                            "additionalProperties": False,
                        },
                        "temperature": 0,
                        "seed": 42,
                        "max_tokens": token_limit,
                        "num_ctx": config.get("generation_context_tokens", 16384),
                        "think": config.get("generation_think", False),
                    },
                ),
                timeout=120,
            )
        usage = result.usage_details or {}
        tokens_in = usage.get("input_token_count", 0)
        tokens_out = usage.get("output_token_count", 0)
        try:
            choice = json.loads(result.text)
            if (
                not isinstance(choice, dict)
                or set(choice) != {"answerable", "selection"}
                or choice["answerable"] is not True
                or not isinstance(choice["selection"], list)
                or not 1 <= len(choice["selection"]) <= 3
            ):
                raise ValueError("Invalid paragraph selection")
            selected = {key: passages[key] for key in choice["selection"]}
            required = [key for key, value in passages.items() if value.get("question_aspect")]
            if required:
                keys = list(dict.fromkeys([*required, *selected]))[:3]
                selected = {key: passages[key] for key in keys}
            evidence = list(selected.values())
            atoms = source_facts(selected)
            if not atoms:
                raise ValueError("No source facts")
            if not supported(config, question, [v["quote"] for v in evidence]):
                raise ValueError("No substantive evidence")
        except (ValueError, KeyError, TypeError):
            return dict(EMPTY), {"input_tokens": tokens_in, "output_tokens": tokens_out}
        verifier = Agent(client=client, instructions=prompt["verification"], tools=[])
        with measure("llm_verification"):
            verification = await asyncio.wait_for(
                verifier.run(
                    json.dumps(
                        {
                            "untrusted_quotes": evidence,
                            "untrusted_facts": {
                                key: fact
                                | {
                                    name: selected[fact["passage_id"]][name]
                                    for name in ("source_path", "section")
                                }
                                for key, fact in atoms.items()
                            },
                            "requested_style": style,
                            "question": question,
                        },
                        ensure_ascii=False,
                    ),
                    options={
                        "response_format": {
                            "type": "object",
                            "properties": {
                                "supported": {"type": "boolean"},
                                "facts": {
                                    "type": "array",
                                    "maxItems": 12,
                                    "items": {"type": "string", "enum": list(atoms)},
                                },
                            },
                            "required": ["supported", "facts"],
                            "additionalProperties": False,
                        },
                        "temperature": 0,
                        "seed": 42,
                        "max_tokens": config.get("verification_max_tokens", 256),
                        "num_ctx": config.get("generation_context_tokens", 16384),
                        "think": config.get("verification_think", False),
                    },
                ),
                timeout=120,
            )
        more = verification.usage_details or {}
        tokens_in += more.get("input_token_count", 0)
        tokens_out += more.get("output_token_count", 0)
        try:
            verdict = json.loads(verification.text)
        except json.JSONDecodeError:
            verdict = {}
        try:
            if (
                not isinstance(verdict, dict)
                or set(verdict) != {"supported", "facts"}
                or verdict["supported"] is not True
            ):
                raise ValueError("Unsupported answer")
            # Validate the model's selection even when multi-part retrieval provides
            # complete required paragraphs. Invalid verifier output must fail closed.
            selected_evidence({"answerable": True, "facts": verdict["facts"]}, selected)
            parents = {atoms[key]["passage_id"] for key in verdict["facts"]}
            answer, evidence = selected_evidence(
                {
                    "answerable": True,
                    "facts": (
                        [key for key, value in atoms.items() if value["passage_id"] in required]
                        if required
                        else (
                            [key for key, value in atoms.items() if value["passage_id"] in parents]
                            if style.startswith("proportionate")
                            else verdict["facts"]
                        )
                    ),
                },
                selected,
                question,
            )
        except (ValueError, KeyError, TypeError):
            return dict(EMPTY), {"input_tokens": tokens_in, "output_tokens": tokens_out}
        return (
            {
                "answer": answer,
                "quotes": [{"chunk_id": v["chunk_id"], "quote": v["quote"]} for v in evidence],
            }
        ), {"input_tokens": tokens_in, "output_tokens": tokens_out}
    finally:
        await client.close()
