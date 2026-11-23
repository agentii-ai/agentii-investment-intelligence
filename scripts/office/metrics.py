"""Cost, cache and turn accounting per artifact (spec 073 FR-140–FR-146)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

METRICS_SUFFIX = ".metrics.json"

# USD per million tokens. Overridable with AGENTII_PRICE_<MODEL>__INPUT etc.
DEFAULT_PRICES = {
    "default": {"input": 3.00, "output": 15.00, "cache_read": 0.30, "cache_write": 3.75},
}


def _price_for(model: str, kind: str) -> float:
    env_key = f"AGENTII_PRICE_{model.upper().replace('-', '_').replace('.', '_')}__{kind.upper()}"
    if env_key in os.environ:
        return float(os.environ[env_key])
    table = DEFAULT_PRICES.get(model, DEFAULT_PRICES["default"])
    return float(table[kind])


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    turns: int = 0

    def merge(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
            turns=self.turns + other.turns,
        )

    @property
    def cache_hit_rate(self) -> float:
        prompt = self.input_tokens + self.cache_read_tokens + self.cache_write_tokens
        return round(self.cache_read_tokens / prompt, 4) if prompt else 0.0


@dataclass
class Metrics:
    artifact: str
    model: str = "default"
    usage: Usage = field(default_factory=Usage)
    wall_seconds: float = 0.0
    baseline: float | None = None
    baseline_cache_hit_rate: float | None = None
    baseline_turns: int | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def cost_usd(self) -> float:
        u = self.usage
        cost = (
            u.input_tokens * _price_for(self.model, "input")
            + u.output_tokens * _price_for(self.model, "output")
            + u.cache_read_tokens * _price_for(self.model, "cache_read")
            + u.cache_write_tokens * _price_for(self.model, "cache_write")
        ) / 1_000_000
        return round(cost, 4)

    @property
    def cache_hit_rate(self) -> float:
        return self.usage.cache_hit_rate

    def record_turn(self, *, input_tokens=0, output_tokens=0, cache_read_tokens=0, cache_write_tokens=0) -> None:
        self.usage = self.usage.merge(
            Usage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cache_read_tokens=cache_read_tokens,
                cache_write_tokens=cache_write_tokens,
                turns=1,
            )
        )

    def snapshot(self) -> dict:
        regression = self.regression()
        return {
            "artifact": self.artifact,
            "model": self.model,
            "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "tokens": asdict(self.usage),
            "cache_hit_rate": self.cache_hit_rate,
            "turns": self.usage.turns,
            "cost_usd": self.cost_usd,
            "wall_seconds": round(self.wall_seconds, 2),
            "baseline": {
                "cost_usd": self.baseline,
                "cache_hit_rate": self.baseline_cache_hit_rate,
                "turns": self.baseline_turns,
            }
            if self.baseline is not None or self.baseline_cache_hit_rate is not None or self.baseline_turns is not None
            else None,
            "regression": regression,
            "warnings": list(self.warnings),
        }

    def regression(self, *, cost_threshold: float = 0.10, cache_floor: float = 0.20) -> dict:
        """Compare with the declared baseline.

        `no_baseline` is an explicit state, never a silent pass.
        """
        if self.baseline is None and self.baseline_cache_hit_rate is None and self.baseline_turns is None:
            return {"status": "no_baseline", "reasons": []}
        reasons: list[str] = []
        if self.baseline is not None and self.baseline > 0:
            delta = (self.cost_usd - self.baseline) / self.baseline
            if delta > cost_threshold:
                reasons.append(f"cost {self.cost_usd:.4f} exceeds baseline {self.baseline:.4f} by {delta:.0%}")
        if self.baseline_cache_hit_rate is not None and self.cache_hit_rate + cache_floor < self.baseline_cache_hit_rate:
            reasons.append(
                f"cache hit rate {self.cache_hit_rate:.0%} below baseline {self.baseline_cache_hit_rate:.0%}"
            )
        if self.baseline_turns is not None and self.usage.turns > max(self.baseline_turns * 1.25, self.baseline_turns + 5):
            reasons.append(f"turns {self.usage.turns} above baseline {self.baseline_turns}")
        return {"status": "regressed" if reasons else "ok", "reasons": reasons}


def metrics_path(artifact_path: str | Path) -> Path:
    artifact = Path(artifact_path)
    return artifact.with_name(artifact.name + METRICS_SUFFIX)


def write_metrics(artifact_path: str | Path, metrics: Metrics) -> Path:
    path = metrics_path(artifact_path)
    path.write_text(json.dumps(metrics.snapshot(), indent=2) + "\n", encoding="utf-8")
    return path


def load_metrics(artifact_path: str | Path) -> dict | None:
    path = metrics_path(artifact_path)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def from_usage_dict(artifact: str, payload: Mapping) -> Metrics:
    usage = Usage(
        input_tokens=int(payload.get("input_tokens", 0)),
        output_tokens=int(payload.get("output_tokens", 0)),
        cache_read_tokens=int(payload.get("cache_read_tokens", 0)),
        cache_write_tokens=int(payload.get("cache_write_tokens", 0)),
        turns=int(payload.get("turns", 0)),
    )
    return Metrics(
        artifact=artifact,
        model=str(payload.get("model", "default")),
        usage=usage,
        wall_seconds=float(payload.get("wall_seconds", 0.0)),
        baseline=payload.get("baseline"),
        baseline_cache_hit_rate=payload.get("baseline_cache_hit_rate"),
        baseline_turns=payload.get("baseline_turns"),
    )


def aggregate(records: list[Mapping]) -> dict:
    total_cost = round(sum(float(r.get("cost_usd", 0)) for r in records), 4)
    total_turns = sum(int(r.get("turns", 0)) for r in records)
    rates = [float(r.get("cache_hit_rate", 0)) for r in records]
    return {
        "artifacts": len(records),
        "cost_usd": total_cost,
        "turns": total_turns,
        "cache_hit_rate": round(sum(rates) / len(rates), 4) if rates else 0.0,
    }
