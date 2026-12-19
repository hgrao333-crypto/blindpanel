"""Cheap, deterministic checks for short narration scripts, run BEFORE any model reader sees a draft.

Each returns a list of problems (empty = passes). They encode lessons that cost real reads to learn:
- shock_word_early: the hook's key word sits in the first few words of line 0 ("Declared dead last night...").
- reaction_beat: the script names the beat that makes viewers react (a true contrast that starts an argument, outrage,
  an injustice, dark humour or a shock) and a question they can argue over; debate-type beats land late so the piece
  ends on them, not on a tidy summary.
- new_names: at most one new proper name, and never first heard in the last lines (a name first heard on the payoff line
  cost a full point with every reader in our tests).
- closed_ending: the last line is a finished sentence, not a cliff-hanger fragment.
- runtime: estimated speaking time from the word count.
"""
from __future__ import annotations

import re
from typing import Iterable, Mapping, Sequence

REACTION_KINDS = ("debate", "outrage", "injustice", "dark_humour", "shock")
LATE_KINDS = ("debate", "outrage", "injustice")
_STOP = {"the", "a", "an", "and", "but", "so", "then", "now", "at", "in", "on", "of", "to", "he", "she", "they", "it",
         "his", "her", "their", "this", "that", "these", "those", "yesterday", "today", "when", "eleven", "four", "one",
         "two", "three", "five", "six", "seven", "eight", "nine", "ten", "i", "we", "you", "no", "not", "last", "night"}


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z][A-Za-z'-]*", text)


def shock_word_early(line0: str, key_words: Iterable[str], within: int = 4) -> list[str]:
    keys = {k.lower().rstrip("s") for k in key_words}
    w = [x.lower().rstrip("s") for x in words(line0)]
    at = [i for i, x in enumerate(w) if x in keys]
    if not at:
        return ["line 0 does not contain the key word"]
    if at[0] >= within:
        return [f"the key word is word {at[0] + 1} of line 0; put it inside the first {within}"]
    return []


def reaction_beat(reaction: Mapping | None, n_lines: int, late_from: float = 0.6) -> list[str]:
    if not isinstance(reaction, Mapping):
        return ["no reaction beat named: say which line makes viewers argue, laugh darkly or feel outrage"]
    errs = []
    kind = str(reaction.get("kind", ""))
    if kind not in REACTION_KINDS:
        errs.append(f"reaction kind {kind!r} is not one of {list(REACTION_KINDS)}")
    i = reaction.get("line")
    if not isinstance(i, int) or not 0 <= i < n_lines:
        errs.append("reaction line is not the index of a script line")
    elif kind in LATE_KINDS and i < int(late_from * n_lines):
        errs.append(f"a {kind} beat at line {i} is early: it must land in the last {round((1 - late_from) * 100)}% of the lines")
    if len(str(reaction.get("beat", "")).split()) < 3:
        errs.append("say in a few words what viewers will feel or argue about")
    q = str(reaction.get("comment_question", "")).strip()
    if not q.endswith("?") or len(q.split()) < 4:
        errs.append("give a real question viewers can argue over (4+ words, ending in '?')")
    return errs


def proper_names(text: str) -> list[str]:
    """Capitalised words that do not start a sentence and are not common words (a rough, cheap test)."""
    out = []
    for sent in re.split(r"(?<=[.!?])\s+", text):
        w = words(sent)
        for x in w[1:]:
            if x[0].isupper() and x.lower() not in _STOP:
                out.append(x)
    return out


def new_names(lines: Sequence[str], allowed: Iterable[str] = (), max_new: int = 1, tail: int = 2) -> list[str]:
    allowed_l = {a.lower() for a in allowed}
    seen, errs = [], []
    for i, line in enumerate(lines):
        for name in proper_names(line):
            if name.lower() in allowed_l or name in seen:
                continue
            seen.append(name)
            if i >= len(lines) - tail:
                errs.append(f"the name {name!r} is first heard in line {i}, near the end")
    if len(seen) > max_new:
        errs.append(f"{len(seen)} new names ({', '.join(seen)}); at most {max_new}")
    return errs


def closed_ending(last_line: str) -> list[str]:
    t = last_line.strip()
    if not t or t[-1] not in ".!?\"'":
        return ["the last line is not a finished sentence"]
    if re.search(r"\b(and|but|or|because|until|when|so)\W*$", t.rstrip(".!?\"'"), re.I):
        return ["the last line ends on a joining word"]
    return []


def runtime(text: str, words_per_second: float = 2.95) -> float:
    return round(len(words(text)) / words_per_second, 1)
