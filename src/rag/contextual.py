"""Generate from balanced coherent context and bind citations independently."""

import asyncio
import json

from src.rag.answers import render_facts, response_style, validate_answer
from src.rag.context import (
    bind_citations,
    complete_selection,
    context_hash,
    coverage_gaps,
    prepare_context,
)
from src.rag.grounded import EMPTY, run_stage
from src.rag.profiling import count, measure
from src.rag.providers import content_terms
from src.rag.retrieval import search_question, terms


def selector_blocks(pack, local):
    """Send every original fact once, next to its source, without per-fact metadata."""
    blocks = {
        key: {"source_path": p["source_path"], "section": p["section"], "facts": {}}
        for key, p in pack["passages"].items()
    }
    for alias, key in local.items():
        fact = pack["facts"][key]
        blocks[fact["passage_id"]]["facts"][alias] = fact["text"]
    return blocks


async def generate_contextual(
    config, prompt, context, question, *, verify_models, make_passages, rerank, supported
):
    """Preserve selected facts, check explicit coverage and verify the actual answer."""
    from agent_framework import Agent
    from agent_framework_ollama import OllamaChatClient

    with measure("model_validation"):
        await asyncio.to_thread(verify_models, config)
    pack = await asyncio.to_thread(
        prepare_context, config, context, question, make_passages=make_passages, rerank=rerank
    )
    if not pack["facts"]:
        return dict(EMPTY), {}
    local = {f"e{i}": key for i, key in enumerate(pack["facts"])}
    count("generation_passages", len(pack["passages"]))
    count("generation_characters", sum(len(p["quote"]) for p in pack["passages"].values()))
    client = OllamaChatClient(host=config["ollama_url"], model=config["generation_model"])
    tokens_in = tokens_out = 0
    metadata = {
        "context_policy": "balanced_v1",
        "context_aspects": len(pack["aspects"]),
        "context_facts": len(pack["facts"]),
        "context_hash": context_hash(pack),
    }
    try:
        selector = Agent(client=client, instructions=prompt["verification"], tools=[])
        result = await run_stage(
            selector,
            {
                "question": question,
                "requested_style": response_style(question),
                "aspects": pack["aspects"],
                "maximum_citations": config.get("maximum_citations", 3),
                "untrusted_facts": list(local),
                "untrusted_blocks": selector_blocks(pack, local),
            },
            {
                "type": "object",
                "properties": {
                    "supported": {"type": "boolean"},
                    "facts": {
                        "type": "array",
                        "maxItems": 12,
                        "items": {"type": "string", "enum": list(local)},
                    },
                },
                "required": ["supported", "facts"],
                "additionalProperties": False,
            },
            config,
            "llm_generation",
        )
        usage = result.usage_details or {}
        tokens_in += usage.get("input_token_count", 0)
        tokens_out += usage.get("output_token_count", 0)
        stage = "selection"
        try:
            choice = json.loads(result.text)
            if (
                not isinstance(choice, dict)
                or set(choice) != {"supported", "facts"}
                or choice["supported"] is not True
                or not isinstance(choice["facts"], list)
                or not 1 <= len(choice["facts"]) <= 12
                or any(not isinstance(key, str) or key not in local for key in choice["facts"])
            ):
                raise ValueError("Unsupported fact selection")
            selected = list(dict.fromkeys(local[key] for key in choice["facts"]))
            selected = complete_selection(pack, selected)
            stage = "coverage"
            if coverage_gaps(config, pack, question, selected):
                raise ValueError("Explicit question coverage is incomplete")
            stage = "citation_binding"
            evidence = bind_citations(
                selected,
                pack["facts"],
                pack["passages"],
                context,
                maximum=config.get("maximum_citations", 3),
            )
            stage = "answer_validation"
            answer = validate_answer(
                render_facts([pack["facts"][key]["text"] for key in selected], question), evidence
            )
            if not supported(config, question, [p["quote"] for p in evidence]):
                raise ValueError("No substantive support")
            anchors = {
                word
                for word in content_terms(search_question(config, question))
                if not word.isdigit()
            }
            if not anchors.intersection(terms(answer)):
                raise ValueError("A date or number alone cannot substantiate the requested subject")
        except (ValueError, KeyError, TypeError):
            return dict(EMPTY), metadata | {
                "input_tokens": tokens_in,
                "output_tokens": tokens_out,
                "abstention_stage": stage,
            }
        validator = Agent(client=client, instructions=prompt["answer_verification"], tools=[])
        result = await run_stage(
            validator,
            {"question": question, "answer": answer, "untrusted_quotes": evidence},
            {
                "type": "object",
                "properties": {"supported": {"type": "boolean"}, "complete": {"type": "boolean"}},
                "required": ["supported", "complete"],
                "additionalProperties": False,
            },
            config,
            "answer_verification",
        )
        usage = result.usage_details or {}
        tokens_in += usage.get("input_token_count", 0)
        tokens_out += usage.get("output_token_count", 0)
        try:
            verdict = json.loads(result.text)
        except (ValueError, TypeError):
            verdict = {}
        accepted = (
            isinstance(verdict, dict)
            and set(verdict) == {"supported", "complete"}
            and verdict["supported"] is True
            and verdict["complete"] is True
        )
        return ({"answer": answer, "quotes": evidence} if accepted else dict(EMPTY)), metadata | {
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "abstention_stage": None if accepted else "verification",
        }
    finally:
        await client.close()
