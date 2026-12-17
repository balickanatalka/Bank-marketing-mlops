"""Build a fresh content-addressed index from the explicit public Markdown allowlist."""

import argparse
import json
from pathlib import Path

from src.rag.ingest import ROOT, build_index, load_config

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs/rag.yaml")
    args = parser.parse_args()
    config_path = args.config.resolve()
    if not config_path.is_relative_to(ROOT / "configs"):
        parser.error("Use a repository configuration")
    print(json.dumps(build_index(load_config(config_path)), indent=2))
