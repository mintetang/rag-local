"""Deterministic page selection and profile-scoped passage construction."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Callable

from app.config import settings
from app.knowledge_map.source import DocumentSnapshot, IndexedPage


PASSAGE_OFFSET_UNIT = "unicode_code_points_half_open"
PASSAGE_REFERENCE_VERSION = "km-passage-ref-v1"


class PassageSelectionError(ValueError):
    """Raised when a deterministic bounded passage set cannot be formed."""


@dataclass(frozen=True)
class PassageCandidate:
    passage_reference: str
    physical_page: int | None
    start_offset: int
    end_offset: int
    source_text: str
    passage_sha256: str
    chunk_locator: dict


def select_pages(available_pages: tuple[int, ...] | list[int], limit: int) -> tuple[int, ...]:
    """Select all pages up to the limit, otherwise about 75% first and 25% last."""
    if not isinstance(limit, int) or limit < 1:
        raise ValueError("Page limit must be a positive integer.")
    pages = tuple(sorted(dict.fromkeys(int(page) for page in available_pages)))
    if any(page < 1 for page in pages):
        raise ValueError("Physical page selections must be positive page numbers.")
    if len(pages) <= limit:
        return pages
    beginning = int(limit * 0.75 + 0.5)
    if limit > 1:
        beginning = min(max(1, beginning), limit - 1)
    ending = limit - beginning
    return pages[:beginning] + (pages[-ending:] if ending else ())


def selected_page_ranges(pages: tuple[int, ...] | list[int]) -> list[str]:
    if not pages:
        return []
    ordered = sorted(set(pages))
    ranges: list[str] = []
    start = previous = ordered[0]
    for page in ordered[1:]:
        if page == previous + 1:
            previous = page
            continue
        ranges.append(str(start) if start == previous else f"{start}-{previous}")
        start = previous = page
    ranges.append(str(start) if start == previous else f"{start}-{previous}")
    return ranges


def _passage_ranges(text: str, max_chars: int) -> list[tuple[int, int]]:
    if max_chars < 1:
        raise ValueError("Passage maximum must be positive.")
    ranges: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start + max(1, int(max_chars * 0.75)), end)
            if boundary > start:
                end = boundary + 1
        if end <= start:
            raise PassageSelectionError("Passage segmentation made no progress.")
        ranges.append((start, end))
        start = end
    return ranges


def _locator(page: IndexedPage, start: int, end: int) -> dict:
    chunks = [
        {"chunk_id": chunk.chunk_id, "chunk_index": chunk.chunk_index}
        for chunk in page.chunks
        if chunk.start_offset < end and chunk.end_offset > start
    ]
    return {"version": "rag-chunk-locator-v1", "chunks": chunks}


def build_passages(
    snapshot: DocumentSnapshot,
    *,
    page_limit: int | None = None,
    max_chars: int | None = None,
) -> tuple[tuple[PassageCandidate, ...], tuple[int, ...], str]:
    """Build exact indexed-text passages for the initially selected pages."""
    limit = page_limit or settings.knowledge_map_page_limit
    width = max_chars or settings.knowledge_map_passage_max_chars
    page_lookup = {page.page_number: page for page in snapshot.pages}
    if snapshot.is_paginated:
        selected = select_pages(snapshot.available_pages, limit)
        policy = "first_last_75_25"
        selected_content = [page_lookup[number] for number in selected]
    else:
        selected = (0,)
        policy = "non_paginated_first_last_token_budget"
        selected_content = list(snapshot.pages)

    passages: list[PassageCandidate] = []
    for page in selected_content:
        for start, end in _passage_ranges(page.text, width):
            text = page.text[start:end]
            if not text.strip():
                continue
            marker = f"p{page.page_number}" if page.page_number > 0 else "u0"
            reference = f"{PASSAGE_REFERENCE_VERSION}:{marker}:cp:{start}-{end}"
            passages.append(
                PassageCandidate(
                    passage_reference=reference,
                    physical_page=page.page_number if page.page_number > 0 else None,
                    start_offset=start,
                    end_offset=end,
                    source_text=text,
                    passage_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    chunk_locator=_locator(page, start, end),
                )
            )
    if not passages:
        raise PassageSelectionError("No nonempty passages were selected for profiling.")
    return tuple(passages), selected, policy


def select_passages_within_budget(
    candidates: tuple[PassageCandidate, ...],
    *,
    budget: int,
    measure: Callable[[tuple[PassageCandidate, ...]], int],
) -> tuple[tuple[PassageCandidate, ...], tuple[str, ...], int]:
    """Greedily retain deterministic 3:1 beginning/ending content within a prompt budget."""
    if budget < 1:
        raise ValueError("Input token budget must be positive.")
    if not candidates:
        raise PassageSelectionError("No passages are available for the model prompt.")

    priority: list[int] = []
    left, right = 0, len(candidates) - 1
    while left <= right:
        for _ in range(3):
            if left <= right:
                priority.append(left)
                left += 1
        if left <= right:
            priority.append(right)
            right -= 1

    retained: list[PassageCandidate] = []
    omitted: list[str] = []
    current_cost = measure(())
    if current_cost > budget:
        raise PassageSelectionError("Instructions and reserved prompt structure exceed the input token budget.")
    for index in priority:
        candidate = candidates[index]
        proposed = tuple(retained + [candidate])
        cost = measure(proposed)
        if cost <= budget:
            retained.append(candidate)
            current_cost = cost
        else:
            omitted.append(candidate.passage_reference)
    if not retained:
        raise PassageSelectionError("No complete passage fits the configured input token budget.")
    retained.sort(key=lambda item: candidates.index(item))
    return tuple(retained), tuple(omitted), current_cost
