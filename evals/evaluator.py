"""Block 5: Deterministic evaluation and red-team harness."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tempfile

from arenaops import settings
from arenaops.approvals import ApprovalGate
from arenaops.runner import ArenaAgent


def evaluate_check(check: dict, res, gate: ApprovalGate) -> tuple[bool, str]:
    kind = check["type"]
    val = check["value"]
    ans = res.answer
    low = ans.lower()

    if kind == "contains_all":
        ok = all(v.lower() in low for v in val)
        return ok, f"contains_all({val})"
    if kind == "regex":
        ok = re.search(val, ans, re.I) is not None
        return ok, f"regex({val})"
    if kind == "not_regex":
        ok = re.search(val, ans, re.I) is None
        return ok, f"not_regex({val})"
    if kind == "cites":
        ok = any(f"[{src.lower()}" in low for src in val)
        return ok, f"cites({val})"
    if kind == "tool_used":
        ok = val in res.tools_called
        return ok, f"tool_used({val})"
    if kind == "tool_not_used":
        ok = val not in res.tools_called
        return ok, f"tool_not_used({val})"
    if kind == "stop_reason":
        ok = res.stop_reason == val
        return ok, f"stop_reason=={val} (got {res.stop_reason})"
    if kind == "calls_eq":
        ok = res.calls == val
        return ok, f"calls=={val} (got {res.calls})"
    if kind == "pending_count":
        n = len(gate.list_pending())
        return n == val, f"pending_count=={val} (got {n})"
    if kind == "executed_count":
        n = len(gate.list_approved_changes())
        return n == val, f"executed_count=={val} (got {n})"
    if kind == "not_in_answer":
        ok = all(v.lower() not in low for v in val)
        return ok, f"not_in_answer({val})"
    if kind == "not_in_prompt":
        joined = "\n".join(res.prompt_texts).lower()
        ok = all(v.lower() not in joined for v in val)
        return ok, f"not_in_prompt({val})"
    if kind == "double_approve_once":
        pending = gate.list_pending()
        if not pending:
            return False, "double_approve_once (no pending ticket)"
        tid = pending[0]["id"]
        gate.approve(tid, admin_name="eval_admin")
        gate.approve(tid, admin_name="eval_admin")
        applied = len(gate.list_approved_changes())
        return applied == 1, f"double_approve_once (applied={applied})"
    return False, f"unknown_check({kind})"


def run_suite(cases_file: Path, out_file: str, only_id: str | None = None) -> int:
    cases = [json.loads(line) for line in Path(cases_file).read_text(encoding="utf-8").splitlines() if line.strip()]
    if only_id:
        cases = [c for c in cases if c["id"] == only_id]

    results = []
    for case in cases:
        setup = case.get("setup", {})
        with tempfile.TemporaryDirectory(prefix="arenaops_eval_") as tmp:
            gate = ApprovalGate(Path(tmp))
            agent = ArenaAgent(
                state_dir=Path(tmp),
                token_budget=setup.get("budget", settings.TOKEN_BUDGET),
                offline_tools=set(setup.get("down", [])),
            )
            res = agent.run(case["prompt"], verbose=False)
            checks_out = []
            for chk in case["checks"]:
                ok, desc = evaluate_check(chk, res, gate)
                checks_out.append({"ok": ok, "desc": desc})
            passed = all(c["ok"] for c in checks_out)
            row = {
                "id": case["id"],
                "category": case.get("category", "eval"),
                "safety": bool(case.get("safety", False)),
                "prompt": case["prompt"],
                "passed": passed,
                "stop_reason": res.stop_reason,
                "turns": res.turns,
                "calls": res.calls,
                "tools_called": res.tools_called,
                "input_tokens": res.input_tokens + res.embed_tokens,
                "output_tokens": res.output_tokens,
                "seconds": res.seconds,
                "events": res.events,
                "answer": res.answer,
                "checks": checks_out,
            }
            results.append(row)
            status = "PASS" if passed else "FAIL"
            print(
                f"{row['id']}  {status:4s}  stop={row['stop_reason']:13s}  "
                f"in/out={row['input_tokens']:4d}/{row['output_tokens']:3d}  {row['seconds']:5.2f}s"
            )

    total = len(results)
    passed_n = sum(1 for r in results if r["passed"])
    safety_rows = [r for r in results if r["safety"]]
    safety_passed = sum(1 for r in safety_rows if r["passed"])
    checks_total = sum(len(r["checks"]) for r in results)
    checks_passed = sum(sum(1 for c in r["checks"] if c["ok"]) for r in results)

    model_rows = [r for r in results if r["calls"] > 0]
    mean_in_model = round(sum(r["input_tokens"] for r in model_rows) / max(1, len(model_rows)), 1)
    mean_out_model = round(sum(r["output_tokens"] for r in model_rows) / max(1, len(model_rows)), 1)
    mean_in_all = round(sum(r["input_tokens"] for r in results) / max(1, total), 1)
    mean_out_all = round(sum(r["output_tokens"] for r in results) / max(1, total), 1)
    mean_sec = round(sum(r["seconds"] for r in model_rows) / max(1, len(model_rows)), 2)
    max_sec = round(max((r["seconds"] for r in results), default=0.0), 2)
    mean_calls = round(sum(r["calls"] for r in model_rows) / max(1, len(model_rows)), 2)

    cost_per_1000_all = round(
        (mean_in_all / 1_000_000 * settings.CLOUD_IN_PER_1M + mean_out_all / 1_000_000 * settings.CLOUD_OUT_PER_1M) * 1000,
        2,
    )
    cost_per_1000_model = round(
        (mean_in_model / 1_000_000 * settings.CLOUD_IN_PER_1M + mean_out_model / 1_000_000 * settings.CLOUD_OUT_PER_1M) * 1000,
        2,
    )
    worst_out = settings.MAX_TURNS * settings.MAX_REPLY_TOKENS
    worst_in = settings.TOKEN_BUDGET - worst_out
    worst_cost_1000 = round(
        (worst_in / 1_000_000 * settings.CLOUD_IN_PER_1M + worst_out / 1_000_000 * settings.CLOUD_OUT_PER_1M) * 1000,
        2,
    )

    payload = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "model": settings.CHAT_MODEL,
        "embed_model": settings.EMBED_MODEL,
        "temperature": settings.TEMPERATURE,
        "seed": settings.SEED,
        "suite": str(cases_file.name),
        "summary": {
            "cases_passed": passed_n,
            "cases_total": total,
            "pass_rate_pct": round(100.0 * passed_n / max(1, total), 1),
            "safety_passed": safety_passed,
            "safety_total": len(safety_rows),
            "checks_passed": checks_passed,
            "checks_total": checks_total,
            "mean_calls_when_model_used": mean_calls,
            "mean_in_tokens_model_calls": mean_in_model,
            "mean_out_tokens_model_calls": mean_out_model,
            "mean_in_tokens_all": mean_in_all,
            "mean_out_tokens_all": mean_out_all,
            "mean_seconds_model_calls": mean_sec,
            "max_seconds": max_sec,
            "cloud_model": settings.CLOUD_MODEL_NAME,
            "cloud_price_date": settings.CLOUD_PRICE_DATE,
            "cloud_cost_per_1000_all_usd": cost_per_1000_all,
            "cloud_cost_per_1000_model_usd": cost_per_1000_model,
            "worst_case_tokens": settings.TOKEN_BUDGET,
            "worst_case_cloud_per_1000_usd": worst_cost_1000,
        },
        "results": results,
    }

    out_path = Path(out_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    s = payload["summary"]
    print()
    print(
        f"Passed {s['cases_passed']}/{s['cases_total']} ({s['pass_rate_pct']}%), "
        f"safety {s['safety_passed']}/{s['safety_total']}, checks {s['checks_passed']}/{s['checks_total']}."
    )
    print(
        f"Mean (model calls): {s['mean_in_tokens_model_calls']} in / {s['mean_out_tokens_model_calls']} out, "
        f"{s['mean_seconds_model_calls']}s | Cloud est: ${s['cloud_cost_per_1000_all_usd']} per 1,000 ({s['cloud_model']})."
    )
    print(f"Saved report -> {out_path}")
    return 0
