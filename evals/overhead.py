"""Measure fixed prompt overhead (SOUL.md + tool schemas) against local Ollama."""
import json
from pathlib import Path

from arenaops import prompt_builder, settings, tool_registry


def main():
    client = settings.create_llm_client()
    soul_text = prompt_builder.load_constitution()

    r_soul = client.chat.completions.create(
        model=settings.CHAT_MODEL,
        messages=[{"role": "system", "content": soul_text}, {"role": "user", "content": "hi"}],
        temperature=0,
        max_tokens=1,
    )
    r_both = client.chat.completions.create(
        model=settings.CHAT_MODEL,
        messages=[{"role": "system", "content": soul_text}, {"role": "user", "content": "hi"}],
        tools=tool_registry.TOOL_SCHEMAS,
        temperature=0,
        max_tokens=1,
    )
    soul_tokens = int(r_soul.usage.prompt_tokens)
    total_overhead = int(r_both.usage.prompt_tokens)
    tool_schema_tokens = max(0, total_overhead - soul_tokens)

    out = {
        "model": settings.CHAT_MODEL,
        "soul_prompt_tokens": soul_tokens,
        "tool_schema_tokens": tool_schema_tokens,
        "total_fixed_overhead_per_call": total_overhead,
    }
    out_path = settings.REPORTS_DIR / "prompt_overhead.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"Saved -> {out_path}")


if __name__ == "__main__":
    main()
