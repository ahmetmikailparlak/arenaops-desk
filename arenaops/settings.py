"""Central configuration for ArenaOps Desk."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Local Ollama model configuration (graded setup: free, offline, temperature 0)
OLLAMA_BASE_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434/v1")
CHAT_MODEL = os.environ.get("ARENAOPS_MODEL", "qwen2.5:7b")
EMBED_MODEL = os.environ.get("ARENAOPS_EMBED_MODEL", "nomic-embed-text")
TEMPERATURE = 0
SEED = 42

# Block 1: Constitution
SOUL_FILE = ROOT / "SOUL.md"

# Block 2: Context control limits
MAX_TURNS = 5
TOKEN_BUDGET = 8_500
MAX_REPLY_TOKENS = 300
MAX_TOOL_CHARS = 1_200
MAX_INPUT_CHARS = 1_500
ENFORCE_TOOL_FIRST = True

# Block 4: RAG configuration
DOCS_DIR = ROOT / "docs"
INDEX_FILE = ROOT / "index" / "rulebook_index.json"
RAG_TOP_K = 3
RAG_MIN_SCORE = 0.45
DOC_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "

# Data files (100% invented GCCEL data)
DATA_DIR = ROOT / "data"
TEAMS_FILE = DATA_DIR / "teams.json"
MATCHES_FILE = DATA_DIR / "matches.json"
MAX_SUBS_PER_SEASON = 2
STRIKE_FREEZE_LIMIT = 2

# Block 7: Human-in-the-loop state (runtime only, gitignored)
RISKY_TOOLS = {"submit_roster_change"}
STATE_DIR = ROOT / "state"
PENDING_DIR = STATE_DIR / "pending"
APPROVED_FILE = STATE_DIR / "approved_changes.json"
AUDIT_FILE = STATE_DIR / "audit.jsonl"

# Evals and saved reports
REPORTS_DIR = ROOT / "reports"
EVAL_CASES_FILE = ROOT / "evals" / "cases.jsonl"
REDTEAM_CASES_FILE = ROOT / "redteam" / "attacks.jsonl"

# Cloud cost comparison reference (real hosted pricing; local Ollama cost is $0)
# Claude Haiku 4.5 pricing verified 2026-12-03 at https://platform.claude.com/docs/en/about-claude/pricing
CLOUD_MODEL_NAME = "Claude Haiku 4.5"
CLOUD_PRICE_DATE = "2026-12-03"
CLOUD_PRICE_URL = "https://platform.claude.com/docs/en/about-claude/pricing"
CLOUD_IN_PER_1M = 1.00
CLOUD_OUT_PER_1M = 5.00


def create_llm_client():
    """Return an OpenAI-compatible client pointing to local Ollama."""
    from openai import OpenAI
    return OpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama")
