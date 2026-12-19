"""A hard spend cap per project, checked BEFORE each paid call is sent.

    b = Budget("ledger.json", project="video-42", cap=2.50)   # in any currency unit you choose
    b.check(estimated_cost)      # raises BudgetExceeded once spent + estimate would pass the cap
    ... make the call ...
    b.record(actual_cost, note="judge round 3")

The ledger is a JSON file, locked while it is updated, so several processes can share it. Price your calls from the
provider's published rates and round UP: a cap that under-counts is not a cap.
"""
from __future__ import annotations

import fcntl
import json
import time
from contextlib import contextmanager
from pathlib import Path


class BudgetExceeded(RuntimeError):
    pass


def tokens_cost(tokens_in: int, tokens_out: int, price_in_per_m: float, price_out_per_m: float) -> float:
    """Cost from token counts and per-million-token prices."""
    return tokens_in / 1e6 * price_in_per_m + tokens_out / 1e6 * price_out_per_m


class Budget:
    def __init__(self, ledger: str | Path, project: str, cap: float):
        if cap <= 0:
            raise ValueError("cap must be positive")
        self.path, self.project, self.cap = Path(ledger), project, float(cap)

    @contextmanager
    def _locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path.with_suffix(self.path.suffix + ".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = json.loads(self.path.read_text()) if self.path.exists() else {}
            yield data
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=1))
            tmp.replace(self.path)

    def spent(self) -> float:
        if not self.path.exists():
            return 0.0
        return float(json.loads(self.path.read_text()).get(self.project, {}).get("spent", 0.0))

    def left(self) -> float:
        return round(self.cap - self.spent(), 6)

    def check(self, estimate: float = 0.0) -> None:
        s = self.spent()
        if s + estimate > self.cap:
            raise BudgetExceeded(f"{self.project}: spent {s:.4f} + {estimate:.4f} would pass the cap {self.cap:.4f}")

    def record(self, cost: float, note: str = "") -> float:
        with self._locked() as data:
            p = data.setdefault(self.project, {"spent": 0.0, "calls": 0, "log": []})
            p["spent"] = round(p["spent"] + float(cost), 6)
            p["calls"] += 1
            p["log"] = (p["log"] + [{"t": int(time.time()), "cost": cost, "note": note}])[-500:]
            return p["spent"]
