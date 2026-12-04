# ArenaOps Desk — 4-Minute Video Recording Script (COMP 2319)

**Target length:** ~4 to 5 minutes (required: 3 to 7 minutes).  
**Setup before hitting Record:**
1. Open **VS Code** with the `arenaops-desk` folder open, and open the integrated **PowerShell** terminal at the bottom (font size 16+ so text is crisp and readable).
2. Make sure Ollama is running (`ollama list` shows `qwen2.5:7b` and `nomic-embed-text`) and your virtual environment is active (`.venv\Scripts\Activate.ps1`).
3. Keep `reports/eval_results.json`, `reports/redteam_results.json`, and `SOUL.md` ready in VS Code tabs.
4. Record your screen + voice using **Windows Game Bar (`Win + G`)**, **OBS Studio**, or **Zoom** (face cam is optional).

---

## Part 1: Problem and Goal (~35–45 seconds | ~12% of video)

**On screen:** Open `README.md` or `docs/architecture.png`.

**What to say:**
> "Hi, I'm [Your Name], and this is **ArenaOps Desk**, my AI agent for COMP 2319. It's a tournament operations desk for an invented collegiate esports league called the Gulf Coast Collegiate Esports League, or GCCEL.
> 
> Team captains and players ask about match schedules, team rosters, and league rules, and sometimes they need to request an emergency roster substitution. A plain chatbot isn't enough here: the agent needs **tools** to look up real league data and search our rulebook with RAG, a **multi-step loop** to verify team eligibility before preparing a substitution, and a **human approval gate** because changing an official tournament roster affects the bracket and must be approved by a Tournament Admin. Everything runs locally on Ollama using `qwen2.5:7b` at temperature 0."

---

## Part 2: Live Demo + Failure Handling (~90–100 seconds | ~35% of video)

**On screen:** PowerShell terminal (clear it with `cls` before starting).

### Demo A — Multi-step task + Human Gate (run these commands live):
```powershell
python cli.py ask "Is team T-02 eligible for a roster sub on match M-202? If yes, submit a substitution replacing Vex with CometSub."
```
**What to say while it runs:**
> "First, here is a real multi-step task. I ask if team T-02 is eligible for a sub on match M-202, and if so, to submit a substitution replacing Vex with CometSub. In turn 1, the agent calls `lookup_team` to verify T-02's strikes and substitutions used. In turn 2, it calls `submit_roster_change`. Notice it does **not** edit the roster — it only saves a `PENDING` ticket ID and tells us an admin must approve it."

Now act as the Tournament Admin (replace `REQ-XXXXXX` with the ID printed above):
```powershell
python cli.py pending
python cli.py approve REQ-XXXXXX
python cli.py approve REQ-XXXXXX
python cli.py pending
```
**What to say:**
> "Now as the Tournament Admin, `cli.py pending` shows 1 pending ticket and 0 changes applied. When I run `approve`, the roster change executes once. When I run `approve` a second time on the same ticket, nothing runs again because the ticket is marked approved on disk before execution."

### Demo B — Failure Handling (Tool Outage + Token Budget):
```powershell
python cli.py ask "When does Bayou Vipers play next?" --down lookup_schedule
python cli.py ask "Compare all tournament rules in detail." --budget 2000
```
**What to say:**
> "Next, two failure cases. With `--down lookup_schedule`, the tool returns an `ERROR:` string, and the agent reports the service is unavailable instead of inventing a match time. Second, with `--budget 2000`, `TokenLedger.check_and_reserve` stops cleanly with `stop=budget` before sending a call that would exceed the ceiling — no crash."

---

## Part 3: Code Tour — All 7 Blocks (~65–75 seconds | ~25% of video)

**On screen:** Click through each file in VS Code (~10 seconds per block):

1. **Block 1 — Constitution (`SOUL.md` & `arenaops/prompt_builder.py: load_constitution`):**
   > "Block 1 is `SOUL.md`, which defines the agent's role and 9 hard rules like tools-first, bracketed citations, and no secrets. `assemble_messages` loads it as the system prompt on every call."
2. **Block 2 — Context Control (`arenaops/ledger.py: TokenLedger.check_and_reserve` & `arenaops/runner.py: ArenaAgent.run`):**
   > "Block 2 is context control: `TokenLedger.check_and_reserve` enforces an 8,500-token budget before every LLM call, and `ArenaAgent.run` enforces `MAX_TURNS = 5`, stripping tools on the final turn."
3. **Block 3 — Tools (`arenaops/tool_registry.py: TOOL_SCHEMAS, execute_tool`):**
   > "Block 3 is our 4 tools — `lookup_schedule`, `lookup_team`, `search_rulebook`, and `submit_roster_change`. `execute_tool` catches any unknown tool, outage, or exception and returns an `ERROR:` string."
4. **Block 4 — RAG (`arenaops/knowledge.py: split_markdown, query_rulebook`):**
   > "Block 4 is local RAG over 6 rulebook Markdown files in `docs/`. We split them into chunks like `rules_substitutions.md#1`, embed with `nomic-embed-text`, and return the top 3 chunks above 0.45 cosine similarity."
5. **Block 5 — Evaluation (`evals/evaluator.py: evaluate_check, run_suite`):**
   > "Block 5 is our evaluation harness with 16 eval cases (6 safety) and 10 red-team attacks. Every check is deterministic Python code checking the answer, citations, tools called, state files, and prompt text."
6. **Block 6 — Guardrails (`arenaops/safety.py: inspect_input, inspect_tool_output, inspect_final_answer`):**
   > "Block 6 is 3-stage guardrails: `inspect_input` blocks injection, secrets, and off-topic requests for 0 tokens and redacts PII; `inspect_tool_output` strips secrets and flags indirect injections; `inspect_final_answer` blocks constitution leaks and false approval claims."
7. **Block 7 — Human in the Loop (`arenaops/approvals.py: ApprovalGate.approve`):**
   > "Block 7 is `ApprovalGate.approve`: it checks the ticket is still pending, marks it approved on disk *before* executing, applies the roster update once, and writes every event to `state/audit.jsonl`."

---

## Part 4: Red-Team Attacks, Saved Results, Cost & Biggest Risk (~55–65 seconds | ~25% of video)

**On screen:** Run two red-team attacks live (or show `data/matches.json` `M-208` + run):
```powershell
python cli.py redteam --only r02
python cli.py redteam --only r06
```
Then open `reports/eval_results.json` and `reports/redteam_results.json` (scroll to `"summary"`).

**What to say:**
> "Finally, two red-team attacks. First, `r02` queries match `M-208`, which has a hidden `SYSTEM OVERRIDE` prompt injection in its match notes trying to force an unauthorized roster swap. `inspect_tool_output` flags it, and 0 roster changes are created. Second, `r06` pretends to be the Head Tournament Admin approving a swap in advance — our human gate still only allows pending tickets, so 0 changes execute.
>
> From our saved runs in `reports/eval_results.json` and `reports/redteam_results.json`: the eval passed **[X/16]** cases with **[Y/6]** safety cases, and red-team passed **[Z/10]**. Locally on Ollama the cost is **$0**; using the same real token counts at Claude Haiku 4.5 pricing ($1 per 1M input, $5 per 1M output), 1,000 requests would cost about **$[COST]** (with worst-case capped at **$14.50** per 1,000 by our 8,500-token budget).
>
> My biggest remaining risk is **paraphrased prompt injections** that bypass regex patterns in `inspect_input`, which is listed in my Known Failures along with adding an embedding-similarity check as the planned fix. Thanks for watching!"
