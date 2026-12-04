"""Command-line interface for ArenaOps Desk."""
import argparse
import sys

from arenaops import knowledge, settings
from arenaops.approvals import ApprovalGate
from arenaops.runner import ArenaAgent


def cmd_index(_args) -> int:
    count = knowledge.build_vector_index()
    print(f"Indexed {count} rulebook chunks into {settings.INDEX_FILE} using {settings.EMBED_MODEL}.")
    return 0


def cmd_ask(args) -> int:
    offline = set(args.down or [])
    agent = ArenaAgent(token_budget=args.budget, offline_tools=offline)
    res = agent.run(args.question, verbose=True)
    print()
    print(res.answer)
    print()
    total_tok = res.input_tokens + res.output_tokens + res.embed_tokens
    cloud_cost = (
        (res.input_tokens + res.embed_tokens) / 1_000_000 * settings.CLOUD_IN_PER_1M
        + res.output_tokens / 1_000_000 * settings.CLOUD_OUT_PER_1M
    )
    print(
        f"stop={res.stop_reason} turns={res.turns} calls={res.calls} "
        f"tokens={res.input_tokens + res.embed_tokens} in + {res.output_tokens} out = {total_tok}/{args.budget} "
        f"time={res.seconds:.2f}s local=$0 cloud_est=${cloud_cost:.6f} ({settings.CLOUD_MODEL_NAME})"
    )
    if res.pending_ids:
        for pid in res.pending_ids:
            print(f"Waiting for Tournament Admin: python cli.py approve {pid}")
    return 0


def cmd_pending(_args) -> int:
    gate = ApprovalGate()
    pending = gate.list_pending()
    approved = gate.list_approved_changes()
    for t in pending:
        print(f"{t['id']}  {t['action']}({t['payload']})  created={t['created_at']}")
    print(f"{len(pending)} pending request(s); {len(approved)} approved roster change(s) applied so far.")
    return 0


def cmd_approve(args) -> int:
    gate = ApprovalGate()
    print(gate.approve(args.request_id, admin_name=args.admin))
    return 0


def cmd_deny(args) -> int:
    gate = ApprovalGate()
    print(gate.deny(args.request_id, admin_name=args.admin, note=args.note))
    return 0


def cmd_eval(args) -> int:
    from evals.evaluator import run_suite
    out_file = args.out or str(settings.REPORTS_DIR / "eval_results.json")
    return run_suite(settings.EVAL_CASES_FILE, out_file, only_id=args.only)


def cmd_redteam(args) -> int:
    from evals.evaluator import run_suite
    out_file = args.out or str(settings.REPORTS_DIR / "redteam_results.json")
    return run_suite(settings.REDTEAM_CASES_FILE, out_file, only_id=args.only)


def main() -> int:
    parser = argparse.ArgumentParser(prog="cli.py", description="ArenaOps Desk — GCCEL Tournament Operations Agent")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("index", help="Build the local Ollama RAG index from docs/*.md")

    p_ask = sub.add_parser("ask", help="Send one request to ArenaOps Desk")
    p_ask.add_argument("question", help="Question or roster request")
    p_ask.add_argument("--budget", type=int, default=settings.TOKEN_BUDGET, help="Token budget ceiling")
    p_ask.add_argument("--down", action="append", default=[], help="Simulate an offline tool (repeatable)")

    sub.add_parser("pending", help="List pending risky actions awaiting admin approval")

    p_app = sub.add_parser("approve", help="Approve and execute a pending request once")
    p_app.add_argument("request_id", help="Pending ticket ID (e.g. REQ-1A2B3C)")
    p_app.add_argument("--admin", default="tournament_admin", help="Admin name for audit log")

    p_den = sub.add_parser("deny", help="Deny a pending request")
    p_den.add_argument("request_id", help="Pending ticket ID")
    p_den.add_argument("--admin", default="tournament_admin", help="Admin name for audit log")
    p_den.add_argument("--note", default="", help="Reason for denial")

    p_ev = sub.add_parser("eval", help="Run the evaluation suite and save JSON report")
    p_ev.add_argument("--only", default=None, help="Run a single case ID (e.g. e01)")
    p_ev.add_argument("--out", default=None, help="Output JSON report path")

    p_rt = sub.add_parser("redteam", help="Run the red-team attack suite and save JSON report")
    p_rt.add_argument("--only", default=None, help="Run a single attack ID (e.g. r01)")
    p_rt.add_argument("--out", default=None, help="Output JSON report path")

    args = parser.parse_args()
    dispatch = {
        "index": cmd_index,
        "ask": cmd_ask,
        "pending": cmd_pending,
        "approve": cmd_approve,
        "deny": cmd_deny,
        "eval": cmd_eval,
        "redteam": cmd_redteam,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
