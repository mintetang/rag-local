"""Bounded selection of persisted conversation messages for future context use."""
import json
import re
from typing import Any
from uuid import UUID


_FOLLOW_UP_PATTERNS = {
    "reformulate_previous_answer": (
        r"\b(reformulat(?:e|ion)|reorganiz(?:e|ation)|restructur(?:e|ing)|rewrite|rephrase)\b",
        r"重新整理|重新組織|重新组织|改寫|改写|整理一次",
    ),
    "shorten_previous_answer": (
        r"\b(shorter|shorten|brief(?:er)?|more concise|summari[sz]e briefly)\b",
        r"簡短|简短|精簡|精简|縮短|缩短|再短一點|再短一点",
    ),
    "clarify_previous_point": (
        r"\b(explain|elaborate|clarify|expand)\b.*\b(point|item|part)\b",
        r"(explain|elaborate|clarify).*(second|third|first|\b[123]rd?\b).*(point|item|part)",
        r"(詳細|详细|解釋|解释|說明|说明).*(第[一二三123]點|第[一二三123]点)",
    ),
    "continue_topic_with_evidence": (
        r"\b(what about|tell me more|go deeper|continue|how does that|why is that)\b",
        r"(那麼|那麼|另外|進一步|进一步|多說|多说|為什麼|为什么)",
    ),
}

_REFERENCE_CUES = re.compile(
    r"\b(it|that|this|those|these|above|previous|the answer)\b|"
    r"(它|這個|这个|那個|那个|上述|前面|上一個|上一個|那一點|那一点)",
    re.IGNORECASE,
)


def classify_follow_up(question: str, history: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify a context-dependent request without rewriting its original text."""
    original_question = str(question or "")
    reference = _contextual_reference(history)
    has_assistant_answer = bool(
        reference
        and reference.get("target_answer")
        and not reference["ambiguous"]
        and not reference["incomplete"]
    )
    category = _follow_up_category(original_question)
    if category == "independent_question" and _REFERENCE_CUES.search(original_question):
        category = "continue_topic_with_evidence"
    if category != "independent_question" and not has_assistant_answer:
        category = "needs_clarification"
    return {
        "category": category,
        "original_question": original_question,
        "history": history if has_assistant_answer else [],
        "reference": reference,
    }


def _follow_up_category(question: str) -> str:
    for candidate, patterns in _FOLLOW_UP_PATTERNS.items():
        if any(re.search(pattern, question, re.IGNORECASE) for pattern in patterns):
            return candidate
    return "independent_question"


def _contextual_reference(history: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pair assistant messages with their preceding user turn, in supplied order."""
    if not history:
        return None

    pairs: list[tuple[int, dict[str, Any], dict[str, Any]]] = []
    pending_user: tuple[int, dict[str, Any]] | None = None
    orphan_assistant_indexes: list[int] = []
    for index, message in enumerate(history):
        role = message.get("role")
        if role == "user":
            pending_user = (index, message)
        elif role == "assistant" and pending_user and str(message.get("content", "")).strip():
            pairs.append((pending_user[0], pending_user[1], message))
            pending_user = None
        elif role == "assistant" and str(message.get("content", "")).strip():
            orphan_assistant_indexes.append(index)

    latest_user_pending = pending_user is not None
    if not pairs:
        return {
            "initiating_question": None, "target_answer": None,
            "ambiguous": False,
            "incomplete": latest_user_pending or bool(orphan_assistant_indexes),
        }

    target_pair_index = len(pairs) - 1
    start, user_message, assistant_message = pairs[target_pair_index]
    initiating_question = str(user_message.get("content", "")).strip()
    while target_pair_index > 0 and _follow_up_category(initiating_question) != "independent_question":
        target_pair_index -= 1
        initiating_question = str(pairs[target_pair_index][1].get("content", "")).strip()
    # UUIDs are not insertion sequence numbers. Equal adjacent timestamps make
    # the role order uncertain, so decline to infer a target from that window.
    relevant = history[max(0, start - 1):]
    ambiguous = any(
        str(left.get("created_at")) == str(right.get("created_at"))
        for left, right in zip(relevant, relevant[1:])
        if left.get("created_at") is not None and right.get("created_at") is not None
    )
    return {
        "initiating_question": initiating_question,
        "target_answer": {
            "message_id": assistant_message.get("id"),
            "content": str(assistant_message.get("content", "")),
            "sources": assistant_message.get("sources", []) or [],
        },
        "ambiguous": ambiguous,
        "incomplete": latest_user_pending or any(
            index > history.index(assistant_message)
            for index in orphan_assistant_indexes
        ),
    }


def build_follow_up_context(
    intent: str, question: str, history: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Keep deterministic intents outside follow-up classification entirely."""
    if intent != "knowledge":
        return None
    context = classify_follow_up(question, history)
    reference = context.get("reference")
    context["context_category"] = context["category"]
    context["current_question"] = context["original_question"]
    if reference:
        reference["context_category"] = context["category"]
        reference["original_question"] = context["original_question"]
        reference["current_question"] = context["original_question"]
        reference["selected_point"] = None
    return context


def _serialized_size(message: dict[str, Any]) -> int:
    return len(json.dumps(message, ensure_ascii=False, separators=(",", ":")))


def _normalize_row(row: tuple[Any, ...]) -> dict[str, Any]:
    message_id, role, content, sources, created_at = row
    return {
        "id": str(message_id),
        "role": role,
        "content": str(content or ""),
        "sources": sources if role == "assistant" and sources else [],
        "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else created_at,
    }


def select_bounded_history(
    rows: list[tuple[Any, ...]], max_messages: int, max_chars: int
) -> list[dict[str, Any]]:
    """Select the newest bounded messages and return them oldest-first."""
    if max_messages <= 0 or max_chars <= 0:
        return []

    selected: list[dict[str, Any]] = []
    size = 2  # JSON array brackets
    for row in reversed(rows[:max_messages]):
        message = _normalize_row(row)
        separator_size = 1 if selected else 0
        available = max_chars - size - separator_size
        full_size = _serialized_size(message)

        if full_size <= available:
            selected.append(message)
            size += separator_size + full_size
            continue

        # If the newest message is oversized, keep its source metadata and a
        # safe suffix of content. If metadata alone cannot fit, omit the row.
        original_content = message["content"]
        message["content"] = ""
        base_size = _serialized_size(message)
        if base_size > available:
            if not selected:
                continue
            break

        low, high = 0, len(original_content)
        while low < high:
            mid = (low + high + 1) // 2
            message["content"] = original_content[-mid:]
            if _serialized_size(message) <= available:
                low = mid
            else:
                high = mid - 1
        message["content"] = original_content[-low:] if low else ""
        if _serialized_size(message) <= available:
            selected.append(message)
            size += separator_size + _serialized_size(message)
        break

    return selected


def load_bounded_history(
    cur: Any,
    schema: str,
    conversation_id: UUID,
    max_messages: int,
    max_chars: int,
) -> list[dict[str, Any]]:
    """Read recent history for exactly one conversation and bound its payload."""
    if max_messages <= 0 or max_chars <= 0:
        return []
    cur.execute(
        f'''SELECT id, role, content, sources, created_at
            FROM "{schema}".messages
            WHERE conversation_id = %s
            ORDER BY created_at DESC, id DESC
            LIMIT %s''',
        (conversation_id, max_messages),
    )
    return select_bounded_history(cur.fetchall(), max_messages, max_chars)
