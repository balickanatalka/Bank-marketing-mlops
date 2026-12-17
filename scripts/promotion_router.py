"""Container factory extending the stage-3 router with a read-only release control mount."""

import os

from promotion_state import RouteReader
from shadow_router import create_app as base_app


def create_app():
    """No HTTP administrative endpoint; only the host promotion controller writes routing."""
    reader = RouteReader(
        "/release", os.environ["BANK_RELEASE_ID"], os.environ["BANK_RELEASE_SHA256"]
    )
    reader.snapshot()
    return base_app(routing=reader)
