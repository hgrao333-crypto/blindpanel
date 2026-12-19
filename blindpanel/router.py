"""Free models first, paid only as a fallback, and only under a cap.

`Route` is one OpenAI-compatible chat endpoint (Groq, NVIDIA, OpenRouter, Mistral, a local server...). The key is read
from an environment variable at call time and is never stored, logged or put in an error message.
`Chain` tries routes in order and returns the first non-empty answer; a route that fails (no key, 429, timeout, empty
answer) is skipped. Put free routes first and paid ones last; give a paid route a `budget` (see budget.py) so a runaway
loop is refused before the call is sent.

Calibrate before trusting a route as a judge: run it on texts of known quality (see README). In our tests two free models
scored every story between 7.5 and 9.6 and could not tell a strong one from a weak one.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence


class NoAnswer(RuntimeError):
    pass


@dataclass
class Route:
    name: str
    url: str
    key_env: str
    models: Sequence[str]
    max_tokens: int = 2500
    temperature: float = 0.4
    timeout: float = 180
    free: bool = True
    budget: object | None = None          # a budget.Budget for paid routes
    price_per_call: float = 0.0           # estimated cost, checked against the budget before sending

    def ask(self, text: str, images: Sequence[str | Path] = ()) -> tuple[str, str]:
        key = os.environ.get(self.key_env, "")
        if not key:
            raise NoAnswer(f"{self.name}: no key in ${self.key_env}")
        if self.budget is not None:
            self.budget.check(self.price_per_call)
        content: list[dict] = []
        for p in images:
            data = base64.b64encode(Path(p).read_bytes()).decode()
            mime = "image/png" if str(p).lower().endswith(".png") else "image/jpeg"
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}})
        content.append({"type": "text", "text": text})
        last = "no models"
        for m in self.models:
            body = {"model": m, "messages": [{"role": "user", "content": content if images else text}],
                    "temperature": self.temperature, "max_tokens": self.max_tokens}
            req = urllib.request.Request(self.url, data=json.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                                  "User-Agent": "blindpanel/0.1"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    out = json.load(r)["choices"][0]["message"]["content"]
            except Exception as e:     # noqa: BLE001 - report the kind of failure, never the key
                last = f"{m}: {getattr(e, 'code', '')} {type(e).__name__}".strip()
                continue
            if out and out.strip():
                if self.budget is not None:
                    self.budget.record(self.price_per_call, note=f"{self.name}/{m}")
                return m, out.strip()
            last = f"{m}: empty answer"
        raise NoAnswer(f"{self.name}: {last}")


@dataclass
class Chain:
    routes: Sequence[Route]
    tried: list[str] = field(default_factory=list)

    def ask(self, text: str, images: Sequence[str | Path] = ()) -> tuple[str, str, str]:
        """(route name, model, answer) from the first route that answers."""
        self.tried = []
        for r in self.routes:
            try:
                m, out = r.ask(text, images)
                return r.name, m, out
            except Exception as e:     # noqa: BLE001
                self.tried.append(str(e))
        raise NoAnswer("no route answered: " + "; ".join(self.tried))

    def as_reader(self):
        """A `reader(prompt) -> str` for panel.run_panel / duel.duel."""
        return lambda prompt: self.ask(prompt)[2]


def openai_compatible(name: str, url: str, key_env: str, models: Sequence[str], **kw) -> Route:
    return Route(name=name, url=url, key_env=key_env, models=models, **kw)


# Common free-tier endpoints. Model names change often; pass your own.
GROQ = "https://api.groq.com/openai/v1/chat/completions"
NVIDIA = "https://integrate.api.nvidia.com/v1/chat/completions"
OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
MISTRAL = "https://api.mistral.ai/v1/chat/completions"
