"""Token usage -> dollars. Prices are USD per million tokens (Anthropic list prices, Nov 2026)."""
from dataclasses import dataclass

PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0

    def add(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.calls += 1

    def dollars(self, model: str) -> float:
        if model not in PRICES:
            raise KeyError(f"no price on file for {model}; add it to PRICES")
        inp, out = PRICES[model]
        return self.input_tokens / 1e6 * inp + self.output_tokens / 1e6 * out
