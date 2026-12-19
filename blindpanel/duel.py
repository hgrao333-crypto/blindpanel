"""Head-to-head judging in both orders.

Absolute scores drift; "which of these two is better?" drifts much less. But model judges favour a position (often the
first or the last item shown), so every comparison is asked twice, A first and then B first:
- both orders pick the same item  -> that item wins;
- the orders disagree             -> a TIE. Never break it with a coin or a third call in one order. A human (or a
  named rule) may pick, and the pick is recorded with its reason.

A judge is any callable `judge(prompt: str) -> str` returning JSON like {"pick": 1, "why": "..."}.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .panel import parse_answer

Judge = Callable[[str], str]

DEFAULT_PROMPT = """Two versions follow. {question}
Pick one; no ties. Say why in one sentence naming what the winner has that the other lacks.

VERSION 1:
{first}

VERSION 2:
{second}

Return JSON only: {{"pick": 1, "why": "..."}}"""


@dataclass
class DuelResult:
    winner: str | None          # "a", "b", or None for a tie
    tie: bool
    calls: list[dict]           # [{"order": "ab", "pick": "a", "why": ...}, ...]
    pick: str | None = None     # a tie-break pick, only with a reason
    reason: str | None = None

    @property
    def decided(self) -> str | None:
        return self.winner or self.pick


def _ask(judge: Judge, prompt: str) -> tuple[int, str]:
    d = parse_answer(judge(prompt))
    p = int(d.get("pick", d.get("stop", 0)))
    if p not in (1, 2):
        raise ValueError(f"pick must be 1 or 2, got {p}")
    return p, str(d.get("why", ""))


def duel(a: str, b: str, judge: Judge, question: str = "Which is better?", prompt: str = DEFAULT_PROMPT,
         retries: int = 2) -> DuelResult:
    """Ask `judge` twice, A first then B first. Each order is retried up to `retries` times on a bad answer;
    an order that never answers raises, so a judge outage is never recorded as a tie."""
    calls = []
    for order, first, second in (("ab", a, b), ("ba", b, a)):
        err = None
        for _ in range(retries + 1):
            try:
                p, why = _ask(judge, prompt.format(question=question, first=first, second=second))
                break
            except Exception as e:      # noqa: BLE001 - any judge failure is retried, then raised
                err = e
        else:
            raise RuntimeError(f"order {order}: no valid answer ({err})")
        picked = order[p - 1]
        calls.append({"order": order, "pick": picked, "why": why})
    picks = {c["pick"] for c in calls}
    if len(picks) == 1:
        return DuelResult(winner=picks.pop(), tie=False, calls=calls)
    return DuelResult(winner=None, tie=True, calls=calls)


def break_tie(result: DuelResult, pick: str, reason: str) -> DuelResult:
    """Record a human or rule-based pick on a tie. A reason is required; a decided duel cannot be overridden."""
    if not result.tie:
        raise ValueError("the duel was decided; it is not a tie")
    if pick not in ("a", "b") or not reason.strip():
        raise ValueError("pick must be 'a' or 'b' and a reason is required")
    result.pick, result.reason = pick, reason.strip()
    return result
