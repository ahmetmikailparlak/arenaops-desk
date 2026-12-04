"""Block 4: Local RAG over GCCEL rulebook markdown files."""
import json
import math
from pathlib import Path

from arenaops import settings


def split_markdown(docs_dir: Path = settings.DOCS_DIR) -> list[dict]:
    """Split markdown docs by '##' sections into citable chunks like rules_format.md#1."""
    chunks = []
    for md_file in sorted(docs_dir.glob("*.md")):
        raw = md_file.read_text(encoding="utf-8").strip()
        sections = [s.strip() for s in raw.split("\n## ") if s.strip()]
        title = sections[0].splitlines()[0].lstrip("# ").strip() if sections else md_file.stem
        idx = 1
        for sec in sections:
            lines = [ln for ln in sec.splitlines() if ln.strip()]
            if len(lines) == 1 and lines[0].startswith("# "):
                continue
            text = sec if sec.startswith("#") else f"{title} — ## {sec}"
            chunks.append({"chunk_id": f"{md_file.name}#{idx}", "source": md_file.name, "text": text})
            idx += 1
    return chunks


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return (dot / (na * nb)) if (na > 0 and nb > 0) else 0.0


def _embed_text(client, text: str) -> tuple[list[float], int]:
    resp = client.embeddings.create(model=settings.EMBED_MODEL, input=text)
    vec = resp.data[0].embedding
    toks = getattr(resp.usage, "total_tokens", 0) or getattr(resp.usage, "prompt_tokens", 0) or 0
    return vec, int(toks)


def build_vector_index(client=None, docs_dir: Path = settings.DOCS_DIR, index_path: Path = settings.INDEX_FILE) -> int:
    """Embed all rulebook chunks using local Ollama nomic-embed-text and save JSON index."""
    client = client or settings.create_llm_client()
    chunks = split_markdown(docs_dir)
    records = []
    for ch in chunks:
        vec, _ = _embed_text(client, settings.DOC_PREFIX + ch["text"])
        records.append({**ch, "vector": vec})
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
    return len(records)


def query_rulebook(
    client,
    query: str,
    top_k: int = settings.RAG_TOP_K,
    min_score: float = settings.RAG_MIN_SCORE,
    index_path: Path = settings.INDEX_FILE,
) -> tuple[list[dict], int]:
    """Retrieve top-k rulebook chunks above similarity threshold."""
    if not index_path.exists():
        build_vector_index(client=client, index_path=index_path)
    records = json.loads(index_path.read_text(encoding="utf-8"))
    qvec, tokens_used = _embed_text(client, settings.QUERY_PREFIX + query)
    scored = []
    for rec in records:
        score = cosine_similarity(qvec, rec["vector"])
        if score >= min_score:
            scored.append({"chunk_id": rec["chunk_id"], "score": round(score, 3), "text": rec["text"]})
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k], tokens_used
