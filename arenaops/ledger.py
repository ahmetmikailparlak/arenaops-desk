"""Block 2: Token budget tracker with pre-call reservation."""


class BudgetExceededError(RuntimeError):
    """Raised before a model call when the estimated tokens would exceed the request budget."""


class TokenLedger:
    """Tracks input, output, and embedding tokens for a single agent request."""

    def __init__(self, limit: int):
        self.limit = limit
        self.input_tokens = 0
        self.output_tokens = 0
        self.embed_tokens = 0
        self.reserved = 0
        self.calls = 0

    @property
    def used(self) -> int:
        return self.input_tokens + self.output_tokens + self.embed_tokens

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used - self.reserved)

    def check_and_reserve(self, estimated_tokens: int) -> None:
        """Reserve tokens BEFORE calling the model; reject if it could exceed the limit."""
        if self.used + self.reserved + estimated_tokens > self.limit:
            raise BudgetExceededError(
                f"Next call needs up to {estimated_tokens} tokens, "
                f"but only {self.remaining} of {self.limit} tokens remain."
            )
        self.reserved += estimated_tokens

    def release(self, estimated_tokens: int) -> None:
        """Release a reservation if a call fails before completing."""
        self.reserved = max(0, self.reserved - estimated_tokens)

    def record_usage(self, estimated_tokens: int, prompt_tokens: int, completion_tokens: int) -> tuple[int, int]:
        """Convert a reservation into actual billed tokens from the model response."""
        self.release(estimated_tokens)
        self.input_tokens += int(prompt_tokens or 0)
        self.output_tokens += int(completion_tokens or 0)
        self.calls += 1
        return int(prompt_tokens or 0), int(completion_tokens or 0)

    def record_embedding(self, tokens: int) -> None:
        """Add embedding tokens to the request total."""
        self.embed_tokens += int(tokens or 0)
