"""Ratings people can act on: every score comes with why it earns it and why it is not higher."""
from __future__ import annotations

from typing import Mapping


def rating_table(rows: Mapping[str, Mapping], reference: Mapping[str, float] | None = None) -> str:
    """rows: {criterion: {"score": 8.5, "why": "...", "why_not": "..."}}; reference: {criterion: score} from the same read."""
    head = "| Criterion | Score |" + (" Reference |" if reference else "") + " Why it earns it | Why not higher |"
    sep = "|---|---|" + ("---|" if reference else "") + "---|---|"
    out = [head, sep]
    for crit, r in rows.items():
        missing = [k for k in ("score", "why", "why_not") if not str(r.get(k, "")).strip()]
        if missing:
            raise ValueError(f"{crit}: missing {missing}; a score without its reasons is not reported")
        ref = f" {reference.get(crit, '-')} |" if reference else ""
        out.append(f"| {crit} | {r['score']} |{ref} {r['why']} | {r['why_not']} |")
    return "\n".join(out)
