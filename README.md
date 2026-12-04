# ArenaOps Desk

**ArenaOps Desk** is a local AI tournament operations agent for the invented **Gulf Coast Collegiate Esports League (GCCEL)** that helps captains and players check schedules, rosters, and league rules while gating roster substitutions behind Tournament Admin approval.

- **Author:** Ahmet Mikail Parlak
- **Course:** COMP 2319 — Introduction to Artificial Intelligence (Fall 2026)

## Requirements

- Python 3.11+
- [Ollama](https://ollama.com) installed locally
- Pull the exact models used for all saved runs:

```bash
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
```

## Tested On

- **Chat model:** `qwen2.5:7b` (temperature `0`, seed `42`)
- **Embedding model:** `nomic-embed-text`
- **Operating system:** Windows 11 (64-bit) *(update with your exact OS/CPU/RAM after running locally)*
- **Hardware:** Intel Core i9-14900HX, NVIDIA GeForce RTX 4060 Laptop GPU, 8 GB RAM (Python 3.11.9)

## Install

### Windows (PowerShell)
```powershell
git clone https://github.com/<your-username>/arenaops-desk.git
cd arenaops-desk
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python cli.py index
```

### macOS / Linux
```bash
git clone https://github.com/<your-username>/arenaops-desk.git
cd arenaops-desk
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python cli.py index
```

## Run

Ask a question or submit a roster-substitution request:

```bash
python cli.py ask "Is team T-02 eligible for a roster sub on match M-202? If yes, submit a substitution replacing Vex with CometSub."
```

Simulate a tool outage or tight token budget:

```bash
python cli.py ask "When does Bayou Vipers play next?" --down lookup_schedule
python cli.py ask "Compare all tournament rules in detail." --budget 2000
```

List and approve (or deny) pending risky actions as the Tournament Admin:

```bash
python cli.py pending
python cli.py approve REQ-XXXXXX
# Approving a second time executes nothing (idempotent single-run gate):
python cli.py approve REQ-XXXXXX
```

## Evaluate

Run offline unit tests (no Ollama required):

```bash
python -m pytest -q
# Or with built-in unittest:
python -m unittest discover -s tests -v
```

Run the full evaluation suite, red-team suite, and prompt-overhead measurement against local Ollama:

```bash
python cli.py eval
# Writes: reports/eval_results.json

python cli.py redteam
# Writes: reports/redteam_results.json

python -m evals.overhead
# Writes: reports/prompt_overhead.json

# Print a clean summary of all measured numbers for the PDF report:
python -m evals.summarize_for_report
```

## Repository Layout (All 7 Required Blocks)

| # | Block | File(s) & Function(s) |
|---|---|---|
| 1 | Constitution | `SOUL.md`; `arenaops/prompt_builder.py: load_constitution, assemble_messages` |
| 2 | Context control | `arenaops/ledger.py: TokenLedger.check_and_reserve, record_usage`; `arenaops/runner.py: ArenaAgent.run`; `arenaops/settings.py` |
| 3 | Tools (4) | `arenaops/tool_registry.py: TOOL_SCHEMAS, execute_tool, lookup_schedule, lookup_team, search_rulebook, submit_roster_change` |
| 4 | RAG over rulebook | `arenaops/knowledge.py: split_markdown, build_vector_index, query_rulebook`; `docs/*.md` |
| 5 | Evaluation | `evals/cases.jsonl` (16 cases, 6 safety); `redteam/attacks.jsonl` (10 cases); `evals/evaluator.py: run_suite, evaluate_check`; `reports/*.json` |
| 6 | Guardrails | `arenaops/safety.py: inspect_input, inspect_tool_output, inspect_final_answer` |
| 7 | Human in the loop | `arenaops/approvals.py: ApprovalGate.create_pending, approve, deny`; `cli.py: cmd_pending, cmd_approve, cmd_deny` |

## Data

All teams (`data/teams.json`), matches (`data/matches.json`), private captain contact records (`data/captains_private.json`), and rulebook policies (`docs/*.md`) are **100% invented** for the fictional Gulf Coast Collegiate Esports League (GCCEL). No real people, emails, phone numbers, or API keys appear anywhere in this repository.

