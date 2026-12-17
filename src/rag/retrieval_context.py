"""Merge independently authorized aspect retrievals under one unchanged text budget."""

from src.rag.context import question_aspects


def retrieve_balanced(config, question, search):
    """Reserve a relevant source window for each clause before parent expansion."""
    queries = list(dict.fromkeys([question, *question_aspects(question)]))
    results = [search(query) for query in queries]
    versions = {version for version, _ in results}
    if len(versions) != 1:
        raise ValueError("Sources changed during multi-aspect retrieval")
    selected, used = {}, 0
    for rank in range(max((len(chunks) for _, chunks in results), default=0)):
        for _, chunks in results:
            if rank >= len(chunks):
                continue
            chunk = chunks[rank]
            size = len(chunk["text"])
            if chunk["chunk_id"] not in selected and used + size <= config["context_characters"]:
                selected[chunk["chunk_id"]] = chunk
                used += size
    return next(iter(versions)), list(selected.values())
