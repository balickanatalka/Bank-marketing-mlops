"""Select coherent source facts, then check the exact rendered answer; no free prose."""

import asyncio
import json

from src.rag.answers import response_style, source_facts
from src.rag.generation import selected_evidence
from src.rag.profiling import count, measure

EMPTY = {"answer": "", "quotes": []}


async def run_stage(agent, payload, schema, config, stage):
    """Use bounded local calls and never attach request contents to operational spans."""
    with measure(stage):
        return await asyncio.wait_for(
            agent.run(
                json.dumps(payload, ensure_ascii=False),
                options={
                    "response_format": schema,
                    "temperature": 0,
                    "seed": 42,
                    "max_tokens": config.get("generation_max_tokens", 1024),
                    "num_ctx": config.get("generation_context_tokens", 16384),
                    "think": config.get("generation_think", False),
                },
            ),
            timeout=120,
        )


async def generate_grounded(
    config, prompt, context, question, *, verify_models, make_passages, rerank, supported
):
    """Rank sentence/table facts before the LLM instead of discarding whole relevant passages."""
    from agent_framework import Agent
    from agent_framework_ollama import OllamaChatClient

    with measure("model_validation"):
        await asyncio.to_thread(verify_models, config)
    passages = await asyncio.to_thread(make_passages, context)
    atoms = source_facts(passages, coherent=True)
    fact_passages = {
        key: {
            "quote": fact["text"],
            **{
                name: passages[fact["passage_id"]][name]
                for name in ("chunk_id", "source_path", "section")
            },
        }
        for key, fact in atoms.items()
    }
    ranked = (
        await asyncio.to_thread(rerank, config | {"_fact_ranking": True}, fact_passages, question)
        if atoms
        else {}
    )
    if not ranked:
        return dict(EMPTY), {}
    parents = []
    for key in ranked:
        parent = atoms[key]["passage_id"]
        if parent not in parents and len(parents) < config.get("maximum_citations", 3):
            parents.append(parent)
    ranked = {key: value for key, value in ranked.items() if atoms[key]["passage_id"] in parents}
    local_ids = {f"e{i}": key for i, key in enumerate(ranked)}
    count("generation_passages", len({atoms[k]["passage_id"] for k in ranked}))
    count("generation_characters", sum(len(atoms[k]["text"]) for k in ranked))
    client = OllamaChatClient(host=config["ollama_url"], model=config["generation_model"])
    tokens_in = tokens_out = 0
    try:
        selector = Agent(client=client, instructions=prompt["verification"], tools=[])
        candidate = await run_stage(
            selector,
            {
                "untrusted_facts": {
                    local: atoms[key]
                    | {name: ranked[key][name] for name in ("source_path", "section")}
                    for local, key in local_ids.items()
                },
                "requested_style": response_style(question),
                "question": question,
            },
            {
                "type": "object",
                "properties": {
                    "supported": {"type": "boolean"},
                    "facts": {
                        "type": "array",
                        "maxItems": 12,
                        "items": {"type": "string", "enum": list(local_ids)},
                    },
                },
                "required": ["supported", "facts"],
                "additionalProperties": False,
            },
            config,
            "llm_generation",
        )
        usage = candidate.usage_details or {}
        tokens_in += usage.get("input_token_count", 0)
        tokens_out += usage.get("output_token_count", 0)
        try:
            choice = json.loads(candidate.text)
            if (
                not isinstance(choice, dict)
                or set(choice) != {"supported", "facts"}
                or choice["supported"] is not True
                or not isinstance(choice["facts"], list)
                or any(not isinstance(key, str) or key not in local_ids for key in choice["facts"])
            ):
                raise ValueError("Unsupported selection")
            answer, evidence = selected_evidence(
                {"answerable": True, "facts": [local_ids[key] for key in choice["facts"]]},
                passages,
                question,
                preserve_selection=True,
                max_parents=config.get("maximum_citations", 3),
            )
            if not supported(config, question, [value["quote"] for value in evidence]):
                raise ValueError("No substantive evidence")
        except (ValueError, KeyError, TypeError):
            return dict(EMPTY), {"input_tokens": tokens_in, "output_tokens": tokens_out}
        validator = Agent(client=client, instructions=prompt["answer_verification"], tools=[])
        result = await run_stage(
            validator,
            {
                "untrusted_quotes": evidence,
                "answer": answer,
                "requested_style": response_style(question),
                "question": question,
            },
            {
                "type": "object",
                "properties": {"supported": {"type": "boolean"}, "complete": {"type": "boolean"}},
                "required": ["supported", "complete"],
                "additionalProperties": False,
            },
            config,
            "answer_verification",
        )
        extra = result.usage_details or {}
        tokens_in += extra.get("input_token_count", 0)
        tokens_out += extra.get("output_token_count", 0)
        try:
            verdict = json.loads(result.text)
        except (json.JSONDecodeError, TypeError):
            verdict = {}
        if (
            not isinstance(verdict, dict)
            or set(verdict) != {"supported", "complete"}
            or verdict["supported"] is not True
            or verdict["complete"] is not True
        ):
            return dict(EMPTY), {"input_tokens": tokens_in, "output_tokens": tokens_out}
        return {
            "answer": answer,
            "quotes": [{"chunk_id": item["chunk_id"], "quote": item["quote"]} for item in evidence],
        }, {"input_tokens": tokens_in, "output_tokens": tokens_out}
    finally:
        await client.close()
