"""blindpanel: blind reader panels, two-order head-to-head judging, free-first model routing with a spend cap,
and cheap script checks, for judging short creative writing with language models."""
from .panel import build_sheets, collect, run_panel, parse_answer, PanelResult, Sheet
from .duel import duel, break_tie, DuelResult
from .budget import Budget, BudgetExceeded, tokens_cost
from .router import Route, Chain, NoAnswer, openai_compatible
from . import checks, report

__version__ = "0.1.0"
__all__ = ["build_sheets", "collect", "run_panel", "parse_answer", "PanelResult", "Sheet", "duel", "break_tie",
           "DuelResult", "Budget", "BudgetExceeded", "tokens_cost", "Route", "Chain", "NoAnswer", "openai_compatible",
           "checks", "report"]
