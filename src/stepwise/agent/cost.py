"""Token and cost accounting for language-model runs (docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md section 7).

Every live response's ``usage`` is stored in the recording (meta.usage of the decision it led to), so totals can
be recomputed from the recordings alone. Prices are in prices.json, with the date they were read.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List

PRICES_PATH = Path(__file__).with_name("prices.json")
FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def load_prices(path: Path = PRICES_PATH) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def usage_of(resp_usage: Any, model: str) -> Dict[str, Any]:
    """The usage of one API response as a plain dict (missing fields count as 0)."""
    get = (lambda k: resp_usage.get(k)) if isinstance(resp_usage, dict) else (lambda k: getattr(resp_usage, k, None))
    return {"model": model, **{k: int(get(k) or 0) for k in FIELDS}}


def cost(usages: Iterable[Dict[str, Any]], prices: Dict[str, Any] = None) -> float:
    """US dollars for a list of usage dicts. A model without a price raises: never report an unpriced run as free."""
    prices = prices or load_prices()
    total = 0.0
    for u in usages:
        p = _price(prices, u["model"])
        total += (u["input_tokens"] * p["input"] + u["output_tokens"] * p["output"]
                  + u["cache_creation_input_tokens"] * p["input"] * prices["cache_write_multiplier"]
                  + u["cache_read_input_tokens"] * p["cache_read"]) / 1e6
    return total


def _price(prices: Dict[str, Any], model: str) -> Dict[str, float]:
    for name, p in prices["models"].items():
        if model == name or model.startswith(name + "-"):  # dated ids such as claude-sonnet-5-5-20261001
            return p
    raise KeyError(f"no price for model {model!r} in {PRICES_PATH.name}")


def totals(usages: Iterable[Dict[str, Any]], prices: Dict[str, Any] = None) -> Dict[str, Any]:
    us: List[Dict[str, Any]] = list(usages)
    out: Dict[str, Any] = {k: sum(u[k] for u in us) for k in FIELDS}
    out["requests"] = len(us)
    out["cost_usd"] = round(cost(us, prices), 6)
    return out


def recorded_usages(path: Path) -> List[Dict[str, Any]]:
    """Every response usage stored in one recording."""
    out: List[Dict[str, Any]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            out += json.loads(line).get("meta", {}).get("usage", [])
    return out


def fmt(t: Dict[str, Any]) -> str:
    return (f"{t['requests']} requests, input {t['input_tokens']:,} (+ cache write {t['cache_creation_input_tokens']:,}, "
            f"cache read {t['cache_read_input_tokens']:,}), output {t['output_tokens']:,} tokens, "
            f"${t['cost_usd']:.4f}")
