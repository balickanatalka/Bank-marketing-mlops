"""Run an existing RAG factory with an explicit local candidate configuration."""

import argparse
from pathlib import Path

import uvicorn

from src.rag.agent import DocumentationAgent
from src.rag.api import create_app
from src.rag.ingest import ROOT, load_config


def main():
    """Leave existing listeners intact; an occupied port must fail rather than replace them."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8036)
    args = parser.parse_args()
    path = args.config.resolve()
    if not path.is_relative_to(ROOT / "configs") or not 1024 <= args.port <= 65535:
        parser.error("Use a repository configuration and an unprivileged local port")
    app = create_app(DocumentationAgent(load_config(path)))
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=args.port,
        access_log=False,
        log_config=str(ROOT / "configs/serving-logging.json"),
    )


if __name__ == "__main__":
    main()
