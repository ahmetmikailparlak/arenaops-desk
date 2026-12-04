"""Block 1 (Constitution) & context helpers for ArenaOps Desk."""
from arenaops import settings


def load_constitution() -> str:
    """Read SOUL.md from disk so every model call receives the same hard rules."""
    return settings.SOUL_FILE.read_text(encoding="utf-8").strip()


def clip_tool_text(text: str, limit: int = settings.MAX_TOOL_CHARS) -> str:
    """Truncate oversized tool outputs before they enter the LLM context."""
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "... [truncated]"


def assemble_messages(user_request: str) -> list[dict]:
    """Build the initial message list with SOUL.md as the system prompt."""
    return [
        {"role": "system", "content": load_constitution()},
        {"role": "user", "content": user_request},
    ]


def estimate_tokens(messages: list[dict], tool_specs: list[dict] | None = None, max_reply: int = 0) -> int:
    """Conservative pre-call token estimate (~3.5 chars per token + reply ceiling)."""
    char_count = sum(len(str(m.get("content", ""))) + len(str(m.get("tool_calls", ""))) for m in messages)
    if tool_specs:
        char_count += len(str(tool_specs))
    return int(char_count / 3.5) + max_reply + 64
