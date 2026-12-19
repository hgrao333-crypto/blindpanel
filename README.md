# blindpanel

Small, dependency-free Python tools for judging short creative writing (video scripts, hooks, story premises) with
language models, built from what went wrong when we did it by hand:

| Module | What it does | The lesson behind it |
|---|---|---|
| `panel` | Blind reader panel: your draft mixed in with reference texts of known quality, unlabelled, shuffled, fresh letters per reader, one fresh reader per sheet; mean, spread, margin over the best reference, verdict | Absolute scores drift between runs; the margin over references read in the same sitting is steadier. A reader who has seen an earlier draft anchors on it. |
| `duel` | Head-to-head comparison asked in **both orders** | Model judges favour a position. If the two orders disagree it is a tie, never a coin flip; a tie may be broken only with a named reason. A judge outage is an error, never a tie. |
| `router` | Free endpoints first, paid ones last, any OpenAI-compatible API; keys read from environment variables at call time, never stored or logged | Free tiers answer most calls. But calibrate before trusting one as a judge (below). |
| `budget` | A hard spend cap per project, checked **before** each paid call is sent; locked JSON ledger shared across processes | A cap that is checked after the call, or that under-counts, is not a cap. |
| `checks` | Cheap deterministic checks run before any reader: key word early in line 0, a named reaction beat, at most one new name and never first heard near the end, a closed last line, speaking time | Each of these cost a full round of readers to learn. |
| `report` | Rating tables where every score carries why it earns it and why it is not higher | A bare number cannot be acted on. |

## Install

```bash
pip install git+https://github.com/hgrao333-crypto/blindpanel
```

Python 3.10+, standard library only.

## Quick start

```python
import blindpanel as bp

# 1. Readers: any function prompt -> text. Here, free endpoints first.
chain = bp.Chain([
    bp.openai_compatible("groq", bp.router.GROQ, "GROQ_API_KEY", ["<model>"]),
    bp.openai_compatible("nvidia", bp.router.NVIDIA, "NVIDIA_API_KEY", ["<model>"]),
])

refs = {"viral_1": open("refs/viral_1.txt").read(), "viral_2": open("refs/viral_2.txt").read()}
draft = open("draft.txt").read()

# 2. Cheap checks first.
problems = bp.checks.closed_ending(draft.splitlines()[-1]) + bp.checks.new_names(draft.split(". "))

# 3. Three fresh readers, each on its own shuffled sheet.
res = bp.run_panel(draft, refs, reader_factory=lambda i: chain.as_reader(), readers=3, threshold=8.5,
                   label=lambda t: f"about {bp.checks.runtime(t):.0f} s")
print(res.table())          # mean, spread, margin over the best reference, PASS / FAIL / UNCHECKED

# 4. Two drafts against each other, both orders.
d = bp.duel(draft_a, draft_b, chain.as_reader(), question="Which would a stranger keep listening to?")
print(d.winner or "tie", d.calls)
```

`reader_factory(i)` must give a **fresh** reader each time. With an API that is any new call with no history; with an
agent framework, start a new agent per sheet and never resume one.

## Calibrate your judges first

Before a model becomes a judge, give it texts whose quality you already know (proven references and a few weak drafts)
and check that it ranks them in that order with a real spread. In our tests two free models scored every story between
7.5 and 9.6 and put a weak one first: useless as a gate, fine for brainstorming. A stronger model separated the same
stories clearly, and two runs of it agreed within 0.4.

## How to read the numbers

- Readers disagree by about 0.2-0.5 on the same text. A gain smaller than the spread is noise.
- Watch the margin over the references as well as the mean.
- When rewording stops moving the mean, the gap is structural; change the structure, not the words.
- A strict bar ("over 8.5") is strict: 8.5 is a fail. `PanelResult.verdict` does that for you.

## Tests

```bash
python -m unittest discover -s tests
```

No network: readers and judges in the tests are plain functions.

## Licence

MIT
