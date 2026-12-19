"""Blind reader panel: score one candidate text against unlabelled reference texts.

Why it works the way it does (each rule came from a failure):
- Every reader is FRESH and sees ONE sheet. A reader that has seen an earlier draft anchors on it.
- The candidate is mixed in with reference texts of known quality, unlabelled, in a different order and with
  different letters for every reader. Absolute scores drift between runs; the margin over the references in the
  SAME read does not drift as much.
- The verdict needs at least `min_readers` answers and uses the mean, never the best reader.
- Readers disagree by about 0.2-0.5 points on the same text. A change smaller than that is noise: report the spread,
  and judge two drafts against each other (see duel.py) before believing a small gain.

A reader is any callable `reader(prompt: str) -> str`: an API call, a CLI, a human typing answers.
"""
from __future__ import annotations

import json
import random
import re
import statistics
from dataclasses import dataclass, field
from typing import Callable, Mapping, Sequence

Reader = Callable[[str], str]

# I and O look like 1 and 0 in many fonts; leave them out of sheet letters.
LETTERS = [c for c in "ABCDEFGHJKLMNPQRSTUVWXYZ"]

DEFAULT_CRITERIA = ("hook", "stakes", "hold", "clarity", "tension", "payoff", "overall")

DEFAULT_INSTRUCTIONS = """You are a cold reader judging the WRITING of {n} short narration scripts. You know nothing about who
wrote them. Judge only the text below, on one listen, as a viewer would. Be strict, do not flatter, do not split the difference.

{sheet}

For each script give scores out of 10 (one decimal; 10 = the best you can imagine, 5 = average) on: {criteria}.
Then name each script's single biggest weakness, quoting the sentence.
Return JSON only:
{{"scores": {{"<letter>": {{{criteria_json}}}}}, "weakness": {{"<letter>": "..."}}}}"""


@dataclass
class Sheet:
    reader: int
    prompt: str
    key: dict[str, str]          # letter -> item name ("candidate" or a reference name)


@dataclass
class PanelResult:
    candidate_scores: list[float]
    reference_scores: dict[str, list[float]]
    weaknesses: list[str]
    criterion: str
    threshold: float | None
    min_readers: int
    per_criterion: dict[str, list[float]] = field(default_factory=dict)

    @property
    def mean(self) -> float | None:
        return round(statistics.mean(self.candidate_scores), 2) if self.candidate_scores else None

    @property
    def spread(self) -> float | None:
        s = self.candidate_scores
        return round(max(s) - min(s), 2) if s else None

    @property
    def best_reference(self) -> tuple[str, float] | None:
        means = {k: statistics.mean(v) for k, v in self.reference_scores.items() if v}
        if not means:
            return None
        k = max(means, key=means.get)
        return k, round(means[k], 2)

    @property
    def margin(self) -> float | None:
        b = self.best_reference
        return None if b is None or self.mean is None else round(self.mean - b[1], 2)

    @property
    def verdict(self) -> str:
        n = len(self.candidate_scores)
        if n < self.min_readers:
            return f"UNCHECKED ({n} of {self.min_readers} readers answered)"
        if self.threshold is None:
            return "SCORED"
        return "PASS" if self.mean > self.threshold else "FAIL"

    def table(self) -> str:
        rows = [f"| item | mean | readers |", "|---|---|---|",
                f"| candidate | {self.mean} | {', '.join(map(str, self.candidate_scores))} |"]
        for k, v in sorted(self.reference_scores.items(), key=lambda kv: -statistics.mean(kv[1] or [0])):
            rows.append(f"| {k} (reference) | {round(statistics.mean(v), 2) if v else '-'} | {', '.join(map(str, v))} |")
        rows.append("")
        rows.append(f"{self.criterion}: mean {self.mean}, spread {self.spread}, margin over best reference {self.margin}; "
                    f"verdict {self.verdict}" + (f" (bar: over {self.threshold})" if self.threshold is not None else ""))
        return "\n".join(rows)


def build_sheets(candidate: str, references: Mapping[str, str], readers: int = 3, seed: int = 0,
                 instructions: str = DEFAULT_INSTRUCTIONS, criteria: Sequence[str] = DEFAULT_CRITERIA,
                 label: Callable[[str], str] | None = None) -> list[Sheet]:
    """One sheet per reader: candidate + references shuffled, fresh letters per reader.
    `label(text)` may add a note after each letter, e.g. an estimated running time; never the item's name."""
    items = {"candidate": candidate, **dict(references)}
    if "candidate" in references:
        raise ValueError("a reference may not be named 'candidate'")
    n = len(items)
    if n * readers > len(LETTERS) * 4:
        raise ValueError("too many items for distinct letters")
    rng = random.Random(seed)
    sheets, start = [], 0
    for r in range(readers):
        names = list(items)
        rng.shuffle(names)
        letters = [LETTERS[(start + i) % len(LETTERS)] for i in range(n)]
        start += n
        key = dict(zip(letters, names))
        blocks = []
        for letter, name in key.items():
            note = f" ({label(items[name])})" if label else ""
            blocks.append(f"SCRIPT {letter}{note}\n{items[name].strip()}")
        crit_json = ", ".join(f'"{c}": 0.0' for c in criteria)
        prompt = instructions.format(n=n, sheet="\n\n".join(blocks), criteria=", ".join(criteria), criteria_json=crit_json)
        sheets.append(Sheet(reader=r, prompt=prompt, key=key))
    return sheets


def parse_answer(text: str) -> dict:
    """Lenient JSON parse: the first {...} block in the answer, code fences allowed."""
    t = re.sub(r"```(?:json)?", "", text or "")
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("no JSON object in the answer")
    return json.loads(t[i:j + 1])


def collect(sheets: Sequence[Sheet], answers: Sequence[str | None], criterion: str = "overall",
            threshold: float | None = None, min_readers: int = 3) -> PanelResult:
    """Turn the readers' answers (one per sheet, None for no answer) into a PanelResult."""
    cand: list[float] = []
    refs: dict[str, list[float]] = {}
    per: dict[str, list[float]] = {}
    weak: list[str] = []
    for sheet, ans in zip(sheets, answers):
        if not ans:
            continue
        try:
            d = parse_answer(ans)
            scores = d["scores"]
        except (ValueError, KeyError, TypeError):
            continue
        for letter, name in sheet.key.items():
            s = scores.get(letter)
            if not isinstance(s, dict) or criterion not in s:
                continue
            v = float(s[criterion])
            if name == "candidate":
                cand.append(v)
                for c, x in s.items():
                    if isinstance(x, (int, float)):
                        per.setdefault(c, []).append(float(x))
                w = (d.get("weakness") or {}).get(letter)
                if w:
                    weak.append(str(w))
            else:
                refs.setdefault(name, []).append(v)
    return PanelResult(cand, refs, weak, criterion, threshold, min_readers, per)


def run_panel(candidate: str, references: Mapping[str, str], reader_factory: Callable[[int], Reader],
              readers: int = 3, seed: int = 0, threshold: float | None = None, criterion: str = "overall",
              **sheet_kw) -> PanelResult:
    """Build sheets and ask a FRESH reader per sheet: `reader_factory(i)` must return a new reader each call."""
    sheets = build_sheets(candidate, references, readers=readers, seed=seed, **sheet_kw)
    answers = []
    for s in sheets:
        try:
            answers.append(reader_factory(s.reader)(s.prompt))
        except Exception:                       # one reader failing must not sink the panel
            answers.append(None)
    return collect(sheets, answers, criterion=criterion, threshold=threshold, min_readers=readers)
