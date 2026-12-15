"""ASGI entry point: ``uv run uvicorn msa_backend.app:app --reload``.

Settings are read from the environment at import time.
"""

from msa_backend.factory import create_app

app = create_app()
