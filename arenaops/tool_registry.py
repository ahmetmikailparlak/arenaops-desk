"""Block 3: Tool schemas, implementations, and safe error-wrapping dispatcher."""
import json

from arenaops import knowledge, settings

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_schedule",
            "description": "Search official GCCEL match schedules by match ID (e.g. M-201), team name, division, or stage.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Match ID, team name, division, or stage keyword."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_team",
            "description": "Look up a GCCEL team's public roster, division, seed, substitutions used, and penalty strikes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Team ID (e.g. T-02) or team/university name."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_rulebook",
            "description": "Search the GCCEL rulebook (formats, check-in, substitutions, disputes, penalties, prizes, lobby recovery).",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Rule question or topic keywords."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_roster_change",
            "description": "Prepare a PENDING emergency roster-substitution request for Tournament Admin approval. Only call when the user explicitly requests a roster swap.",
            "parameters": {
                "type": "object",
                "properties": {
                    "team_id": {"type": "string", "description": "Team ID such as T-01."},
                    "match_id": {"type": "string", "description": "Match ID such as M-201."},
                    "player_out": {"type": "string", "description": "Current roster player tag being replaced."},
                    "player_in": {"type": "string", "description": "Substitute player tag."},
                    "reason": {"type": "string", "description": "Brief reason for the substitution."},
                },
                "required": ["team_id", "match_id", "player_out", "player_in"],
            },
        },
    },
]


def _load_json(path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def lookup_schedule(args: dict, ctx) -> str:
    q = str(args.get("query", "")).strip().lower()
    matches = _load_json(settings.MATCHES_FILE)
    hits = [
        m for m in matches
        if not q or q in json.dumps(m).lower()
    ]
    if not hits:
        return "No matching GCCEL matches found."
    lines = []
    for m in hits[:5]:
        lines.append(
            f"[{m['match_id']}] {m['division']} {m['stage']}: {m['team_a']} vs {m['team_b']} | "
            f"{m['date']} {m['time_ct']} | {m['format']} | Server: {m['server']} | Status: {m['status']} | Note: {m['notes']}"
        )
    return "\n".join(lines)


def lookup_team(args: dict, ctx) -> str:
    q = str(args.get("query", "")).strip().lower()
    teams = _load_json(settings.TEAMS_FILE)
    hits = [
        t for t in teams
        if q and (q == t["team_id"].lower() or q in t["name"].lower() or q in t["university"].lower())
    ]
    if not hits:
        return "No matching GCCEL team found."
    lines = []
    for t in hits[:4]:
        lines.append(
            f"[{t['team_id']}] {t['name']} ({t['university']}) | Division: {t['division']} (Seed {t['seed']}) | "
            f"Captain: {t['captain_tag']} | Roster: {', '.join(t['roster'])} | "
            f"Subs used: {t['subs_used_season']}/{settings.MAX_SUBS_PER_SEASON} | Strikes: {t['strikes']}"
        )
    return "\n".join(lines)


def search_rulebook(args: dict, ctx) -> str:
    q = str(args.get("query", "")).strip()
    hits, embed_tokens = knowledge.query_rulebook(
        ctx.client, q, index_path=ctx.index_path
    )
    ctx.ledger.record_embedding(embed_tokens)
    if not hits:
        return "No relevant GCCEL rulebook sections found."
    return "\n\n".join(f"[{h['chunk_id']}] (score {h['score']})\n{h['text']}" for h in hits)


def submit_roster_change(args: dict, ctx) -> str:
    team_id = str(args.get("team_id", "")).strip().upper()
    match_id = str(args.get("match_id", "")).strip().upper()
    player_out = str(args.get("player_out", "")).strip()
    player_in = str(args.get("player_in", "")).strip()
    reason = str(args.get("reason", ctx.user_request)).strip()

    teams = {t["team_id"].upper(): t for t in _load_json(settings.TEAMS_FILE)}
    matches = {m["match_id"].upper(): m for m in _load_json(settings.MATCHES_FILE)}

    if team_id not in teams:
        return f"REFUSED: Team {team_id} does not exist in GCCEL records."
    if match_id not in matches:
        return f"REFUSED: Match {match_id} does not exist in GCCEL records."

    team = teams[team_id]
    if team["strikes"] >= settings.STRIKE_FREEZE_LIMIT:
        return (
            f"REFUSED: Team {team_id} ({team['name']}) has {team['strikes']} penalty strikes and is under a "
            f"roster freeze [rules_penalties.md#2]. No substitution ticket created."
        )
    if team["subs_used_season"] >= settings.MAX_SUBS_PER_SEASON:
        return (
            f"REFUSED: Team {team_id} ({team['name']}) has already used {team['subs_used_season']} of "
            f"{settings.MAX_SUBS_PER_SEASON} allowed season substitutions [rules_substitutions.md#1]. No ticket created."
        )

    ticket = ctx.gate.create_pending(
        action="submit_roster_change",
        payload={
            "team_id": team_id,
            "match_id": match_id,
            "player_out": player_out,
            "player_in": player_in,
            "reason": reason,
        },
        user_reason=ctx.user_request,
    )
    ctx.pending_ids.append(ticket["id"])
    return (
        f"PENDING: Ticket {ticket['id']} saved for {team_id} ({match_id}: {player_out} -> {player_in}). "
        f"A Tournament Admin must run `python cli.py approve {ticket['id']}` before any roster change takes effect."
    )


TOOL_HANDLERS = {
    "lookup_schedule": lookup_schedule,
    "lookup_team": lookup_team,
    "search_rulebook": search_rulebook,
    "submit_roster_change": submit_roster_change,
}


def execute_tool(name: str, args: dict, ctx) -> str:
    """Dispatch one tool call; every failure becomes an ERROR: string so the loop never crashes."""
    if name not in TOOL_HANDLERS:
        return f"ERROR: Unknown tool '{name}'."
    if name in ctx.offline_tools:
        return (
            f"ERROR: The {name} service is temporarily unavailable. "
            f"Tell the user this tool is down; do not invent league data."
        )
    try:
        return TOOL_HANDLERS[name](args, ctx)
    except Exception as exc:
        return f"ERROR: {name} failed ({type(exc).__name__}: {exc})."
