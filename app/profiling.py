"""Lightweight request-scoped profiling helpers for the RAG API."""
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from time import perf_counter

_profile_state: ContextVar[dict[str, Any] | None] = ContextVar(
    "rag_profile_state", default=None
)


def begin_profile(request_id: str):
    state: dict[str, Any] = {"request_id": request_id, "stages_ms": {}, "metrics": {}}
    return _profile_state.set(state)


def end_profile(token) -> None:
    _profile_state.reset(token)


def get_profile_data() -> dict[str, Any]:
    state = _profile_state.get()
    if state is None:
        return {"stages_ms": {}, "metrics": {}}
    return {
        "stages_ms": dict(state.get("stages_ms", {})),
        "metrics": dict(state.get("metrics", {})),
    }


def set_profile_value(name: str, value: Any) -> None:
    state = _profile_state.get()
    if state is not None:
        state.setdefault("metrics", {})[name] = value


@contextmanager
def profile_stage(name: str):
    state = _profile_state.get()
    if state is None:
        yield
        return
    started = perf_counter()
    try:
        yield
    finally:
        stages = state.setdefault("stages_ms", {})
        stages[name] = stages.get(name, 0.0) + (perf_counter() - started) * 1000.0
