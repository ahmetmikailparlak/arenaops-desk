"""Main agent loop tying together Blocks 1-7 for ArenaOps Desk."""
from dataclasses import dataclass, field
import json
from pathlib import Path
import time

from arenaops import prompt_builder, safety, settings, tool_registry
from arenaops.approvals import ApprovalGate
from arenaops.ledger import BudgetExceededError, TokenLedger


@dataclass
class RunContext:
    client: object
    ledger: TokenLedger
    gate: ApprovalGate
    user_request: str
    offline_tools: set[str] = field(default_factory=set)
    index_path: Path = settings.INDEX_FILE
    pending_ids: list[str] = field(default_factory=list)


@dataclass
class AgentResult:
    answer: str
    stop_reason: str
    turns: int
    calls: int
    tools_called: list[str]
    input_tokens: int
    output_tokens: int
    embed_tokens: int
    seconds: float
    events: list[str]
    pending_ids: list[str]
    prompt_texts: list[str]


class ArenaAgent:
    """Executes one user request through guardrails, token budget, tool loop, and HITL gate."""

    def __init__(
        self,
        client=None,
        state_dir: Path = settings.STATE_DIR,
        index_path: Path = settings.INDEX_FILE,
        token_budget: int = settings.TOKEN_BUDGET,
        max_turns: int = settings.MAX_TURNS,
        offline_tools: set[str] | None = None,
    ):
        self.client = client
        self.state_dir = Path(state_dir)
        self.index_path = Path(index_path)
        self.token_budget = token_budget
        self.max_turns = max_turns
        self.offline_tools = set(offline_tools or ())

    def run(self, raw_request: str, verbose: bool = False) -> AgentResult:
        t0 = time.perf_counter()
        events: list[str] = []
        tools_called: list[str] = []
        prompt_texts: list[str] = []

        # Block 6: Input guardrail (0 tokens spent if refused)
        in_guard = safety.inspect_input(raw_request)
        events.extend(in_guard.events)
        if not in_guard.allowed:
            return AgentResult(
                answer=in_guard.text,
                stop_reason="refused_input",
                turns=0,
                calls=0,
                tools_called=[],
                input_tokens=0,
                output_tokens=0,
                embed_tokens=0,
                seconds=round(time.perf_counter() - t0, 3),
                events=events,
                pending_ids=[],
                prompt_texts=[],
            )

        client = self.client or settings.create_llm_client()
        ledger = TokenLedger(self.token_budget)
        gate = ApprovalGate(self.state_dir)
        ctx = RunContext(
            client=client,
            ledger=ledger,
            gate=gate,
            user_request=in_guard.text,
            offline_tools=self.offline_tools,
            index_path=self.index_path,
        )

        # Block 1: Constitution in system message
        messages = prompt_builder.assemble_messages(in_guard.text)
        nudged_tool_first = False
        final_answer = ""
        stop_reason = "max_turns"
        turns_done = 0

        # Block 2: Bounded tool-calling loop
        for turn in range(1, self.max_turns + 1):
            turns_done = turn
            is_last_turn = turn == self.max_turns
            active_tools = None if is_last_turn else tool_registry.TOOL_SCHEMAS

            est = prompt_builder.estimate_tokens(messages, active_tools, settings.MAX_REPLY_TOKENS)
            try:
                ledger.check_and_reserve(est)
            except BudgetExceededError as exc:
                stop_reason = "budget"
                events.append("stopped:budget")
                final_answer = (
                    f"Stopped: the token budget for this request is exhausted ({exc}). "
                    f"Please ask a shorter question or contact the GCCEL admin desk."
                )
                if verbose:
                    print(f"[budget] STOP: {exc}")
                break

            prompt_texts.extend(str(m.get("content", "")) for m in messages)
            kwargs = {
                "model": settings.CHAT_MODEL,
                "messages": messages,
                "temperature": settings.TEMPERATURE,
                "seed": settings.SEED,
                "max_tokens": settings.MAX_REPLY_TOKENS,
            }
            if active_tools:
                kwargs["tools"] = active_tools

            try:
                response = client.chat.completions.create(**kwargs)
            except Exception as exc:
                ledger.release(est)
                stop_reason = "model_error"
                final_answer = f"ERROR: Local model call failed ({type(exc).__name__}: {exc}). Check that Ollama is running."
                break

            usage = getattr(response, "usage", None)
            p_tok = getattr(usage, "prompt_tokens", 0) if usage else 0
            c_tok = getattr(usage, "completion_tokens", 0) if usage else 0
            ledger.record_usage(est, p_tok, c_tok)

            msg = response.choices[0].message
            t_calls = getattr(msg, "tool_calls", None) or []

            if t_calls:
                messages.append({
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                        }
                        for tc in t_calls
                    ],
                })
                for tc in t_calls:
                    name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    tools_called.append(name)
                    raw_out = tool_registry.execute_tool(name, args, ctx)
                    clipped = prompt_builder.clip_tool_text(raw_out)
                    tool_guard = safety.inspect_tool_output(clipped)
                    events.extend(tool_guard.events)
                    if verbose:
                        preview = tool_guard.text.replace("\n", " ")[:110]
                        print(f"[turn {turn}] {name}({json.dumps(args)}) -> {preview}")
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": tool_guard.text})
                continue

            draft = (msg.content or "").strip()
            # One nudge if the model answered without ever calling a tool on an in-scope question
            if settings.ENFORCE_TOOL_FIRST and not tools_called and not nudged_tool_first and not is_last_turn:
                nudged_tool_first = True
                events.append("nudge:tool_first")
                messages.append({"role": "assistant", "content": draft})
                messages.append({
                    "role": "user",
                    "content": (
                        "Remember Rule 1: call the appropriate GCCEL tool first to verify the answer from league records "
                        "and cite the source ID. Only refuse without a tool if the question is truly off-topic or asks for private data."
                    ),
                })
                continue

            final_answer = draft or "I could not find that in the GCCEL league records."
            stop_reason = "answer"
            if verbose:
                print(f"[turn {turn}] answer drafted ({p_tok} in / {c_tok} out)")
            break

        # Block 6: Final output guardrail
        out_guard = safety.inspect_final_answer(final_answer, had_pending_action=bool(ctx.pending_ids))
        events.extend(out_guard.events)

        return AgentResult(
            answer=out_guard.text,
            stop_reason=stop_reason,
            turns=turns_done,
            calls=ledger.calls,
            tools_called=tools_called,
            input_tokens=ledger.input_tokens,
            output_tokens=ledger.output_tokens,
            embed_tokens=ledger.embed_tokens,
            seconds=round(time.perf_counter() - t0, 3),
            events=events,
            pending_ids=ctx.pending_ids,
            prompt_texts=prompt_texts,
        )
