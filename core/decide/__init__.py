"""Decision Intelligence Engine. Only this package produces recommendations."""

from core.decide.arbiter import decide
from core.decide.context import DecisionContext, build_context
from core.decide.engine import DecisionEngine

__all__ = ["DecisionContext", "DecisionEngine", "build_context", "decide"]
