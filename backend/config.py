from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
DATA_DIR = BACKEND_DIR / "data"

load_dotenv(BACKEND_DIR / ".env")

MODEL = "claude-sonnet-5-5"
PLANNER = "claude-opus-5-5"
JUDGE = "claude-opus-5-5"
HUNTER = "claude-sonnet-5-5"
PARSER = "claude-haiku-5-5"

API_TIMEOUT_SECONDS = 30.0
TOOL_TIMEOUT_SECONDS = 25.0
AGENT_TIMEOUT_SECONDS = 120.0
AGENT_MAX_TOOL_CALLS = 12
DEFAULT_TAX_RATE = 0.02


def get_anthropic_api_key() -> str:
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set in backend/.env or environment.")
    return key


def get_tavily_api_key() -> str:
    key = os.getenv("TAVILY_API_KEY", "").strip()
    if not key:
        raise RuntimeError("TAVILY_API_KEY is not set in backend/.env or environment.")
    return key
