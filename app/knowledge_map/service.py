"""Bounded document profiling and atomic Knowledge Map profile publication."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from typing import Any, Callable
from uuid import uuid4

from psycopg import Connection

from app.config import settings
from app.db import connect
from app.knowledge_map.intelligence import (
    GenerationResult,
    LocalDocumentProfiler,
    PROFILE_PROMPT_VERSION,
)
from app.knowledge_map.passages import (
    PassageCandidate,
    build_passages,
    selected_page_ranges,
)
from app.knowledge_map.repository import KnowledgeMapRepository
from app.knowledge_map.source import (
    DocumentSnapshot,
    KnowledgeMapDocumentSource,
)


class KnowledgeMapDisabled(RuntimeError):
    """Raised when the independent Knowledge Map feature flag is disabled."""


class ConcurrentDocumentChange(RuntimeError):
    """Raised when document fingerprints change before profile publication."""


class ProfileReuseRejected(RuntimeError):
    """Raised internally when a stored profile fails compatibility or integrity checks."""


@dataclass(frozen=True)
class ProfileDocumentResult:
    profile_id: Any
    document_source: str
    result: str
    profile_json: dict[str, Any]
    llm_call_count: int
    retry_count: int
    estimated_input_tokens: int
    output_tokens: int | None
    elapsed_seconds: float


def _profile_evidence_references(profile_json: dict[str, Any]) -> set[str]:
    references: set[str] = set()
    for field in ("main_objective", "summary"):
        value = profile_json.get(field)
        if isinstance(value, dict) and isinstance(value.get("evidence_refs"), list):
            references.update(ref for ref in value["evidence_refs"] if isinstance(ref, str))
    for point in profile_json.get("key_points", []):
        if isinstance(point, dict) and isinstance(point.get("evidence_refs"), list):
            references.update(ref for ref in point["evidence_refs"] if isinstance(ref, str))
    return references


def _passage_integrity(
    profile: dict[str, Any],
    passages: list[dict[str, Any]],
    candidates: tuple[PassageCandidate, ...],
) -> bool:
    candidate_by_reference = {item.passage_reference: item for item in candidates}
    stored_references: set[str] = set()
    if not passages:
        return False
    for row in passages:
        reference = row.get("passage_reference")
        candidate = candidate_by_reference.get(reference)
        source_text = row.get("source_text")
        if candidate is None or not isinstance(source_text, str):
            return False
        if (
            source_text != candidate.source_text
            or row.get("passage_sha256") != hashlib.sha256(source_text.encode("utf-8")).hexdigest()
            or row.get("start_offset") != candidate.start_offset
            or row.get("end_offset") != candidate.end_offset
            or row.get("physical_page") != candidate.physical_page
        ):
            return False
        stored_references.add(reference)
    evidence_references = _profile_evidence_references(profile.get("profile_json", {}))
    return bool(evidence_references) and evidence_references.issubset(stored_references)


def _profile_compatible(profile: dict[str, Any], snapshot: DocumentSnapshot) -> bool:
    if not isinstance(profile, dict):
        return False
    content = profile.get("profile_json")
    coverage = content.get("coverage") if isinstance(content, dict) else None
    generation = content.get("generation_metadata") if isinstance(content, dict) else None
    token_budget = coverage.get("token_budget") if isinstance(coverage, dict) else None
    return bool(
        profile.get("profile_status") == "Ready"
        and profile.get("source_sha256") == snapshot.source_sha256
        and profile.get("extraction_sha256") == snapshot.extraction_sha256
        and profile.get("extraction_version") == snapshot.extraction_version
        and profile.get("profile_schema_version") == settings.knowledge_map_profile_schema_version
        and isinstance(coverage, dict)
        and coverage.get("profiling_policy_version")
        == settings.knowledge_map_profiling_policy_version
        and coverage.get("page_limit") == settings.knowledge_map_page_limit
        and coverage.get("passage_max_chars") == settings.knowledge_map_passage_max_chars
        and isinstance(token_budget, dict)
        and token_budget.get("input_limit") == settings.knowledge_map_input_token_budget
        and token_budget.get("reserved_output") == settings.knowledge_map_output_token_budget
        and isinstance(generation, dict)
        and generation.get("prompt_version") == PROFILE_PROMPT_VERSION
    )


def _coverage_metadata(
    snapshot: DocumentSnapshot,
    *,
    selected_pages: tuple[int, ...],
    selection_policy: str,
    initial_passages: tuple[PassageCandidate, ...],
    generation: GenerationResult,
) -> dict[str, Any]:
    analyzed_pages = tuple(
        sorted({p.physical_page for p in generation.analyzed_passages if p.physical_page is not None})
    )
    analyzed_characters = sum(len(p.source_text) for p in generation.analyzed_passages)
    indexed_pages = snapshot.available_pages
    missing_physical_pages: tuple[int, ...] = ()
    if snapshot.is_paginated and snapshot.total_physical_pages is not None:
        missing_physical_pages = tuple(
            page for page in range(1, snapshot.total_physical_pages + 1)
            if page not in set(indexed_pages)
        )

    omissions: list[dict[str, Any]] = []
    if snapshot.is_paginated:
        omitted_by_page = [page for page in indexed_pages if page not in selected_pages]
        if omitted_by_page:
            omissions.append({"reason": "page_limit", "pages": omitted_by_page})
    if generation.omitted_references:
        omissions.append(
            {
                "reason": "input_token_budget",
                "passage_count": len(generation.omitted_references),
            }
        )
    if missing_physical_pages:
        omissions.append(
            {"reason": "pages_without_indexed_content", "pages": list(missing_physical_pages)}
        )
    for reason in snapshot.limitation_reasons:
        omissions.append({"reason": reason})

    all_indexed_text_analyzed = analyzed_characters == snapshot.total_indexed_characters
    page_complete = (
        not snapshot.is_paginated
        or (
            snapshot.total_physical_pages is not None
            and len(indexed_pages) == snapshot.total_physical_pages
            and not missing_physical_pages
        )
    )
    full = all_indexed_text_analyzed and page_complete and not generation.omitted_references
    coverage_percentage = (
        round((analyzed_characters / snapshot.total_indexed_characters) * 100, 2)
        if snapshot.total_indexed_characters > 0 else None
    )

    if full:
        notification = "The full indexed document was analyzed."
    elif snapshot.is_paginated and snapshot.total_physical_pages is not None:
        pages_text = ", ".join(selected_page_ranges(list(analyzed_pages))) or "none"
        notification = (
            f"Only {len(analyzed_pages)} of {snapshot.total_physical_pages} pages were analyzed "
            f"(pages {pages_text}) to improve generation performance. "
            "Some topics and relationships may not have been identified."
        )
        if generation.omitted_references:
            notification += " Some content was also omitted to stay within the token budget."
    elif snapshot.is_paginated:
        pages_text = ", ".join(selected_page_ranges(list(analyzed_pages))) or "none"
        notification = (
            f"Indexed pages {pages_text} were analyzed; the original physical page count was unavailable. "
            "Some topics and relationships may not have been identified."
        )
    else:
        notification = (
            f"Only {analyzed_characters} of {snapshot.total_indexed_characters} indexed characters were analyzed. "
            "Some topics and relationships may not have been identified."
        )

    limitations = sorted({item["reason"] for item in omissions})
    return {
        "status": "FULL" if full else "PARTIAL",
        "coverage_unit": "indexed_characters",
        "total_physical_pages": snapshot.total_physical_pages,
        "total_available_indexed_pages": len(indexed_pages),
        "initially_selected_pages": list(selected_pages) if snapshot.is_paginated else [],
        "actually_analyzed_pages": list(analyzed_pages),
        "selected_page_ranges": selected_page_ranges(list(selected_pages)) if snapshot.is_paginated else [],
        "analyzed_page_ranges": selected_page_ranges(list(analyzed_pages)),
        "page_limit": settings.knowledge_map_page_limit,
        "selection_strategy": selection_policy,
        "total_indexed_characters": snapshot.total_indexed_characters,
        "analyzed_indexed_characters": analyzed_characters,
        "coverage_percentage": coverage_percentage,
        "token_budget": {
            "input_limit": settings.knowledge_map_input_token_budget,
            "reserved_output": settings.knowledge_map_output_token_budget,
            "estimated_input_tokens": generation.estimated_input_tokens,
            "estimator": "utf8_bytes_divided_by_3_rounded_up",
        },
        "additional_truncation_or_omissions": omissions,
        "limitation_reasons": limitations,
        "notification": notification,
        "profiling_policy_version": settings.knowledge_map_profiling_policy_version,
        "passage_reference_version": "km-passage-ref-v1",
        "offset_unit": "unicode_code_points_half_open",
        "initially_selected_passage_count": len(initial_passages),
        "actually_analyzed_passage_count": len(generation.analyzed_passages),
        "profile_prompt_version": generation.prompt_version,
        "passage_max_chars": settings.knowledge_map_passage_max_chars,
    }


class KnowledgeMapDocumentIntelligence:
    """Profile and persist one document without lifecycle or API side effects."""

    def __init__(
        self,
        *,
        source_service: KnowledgeMapDocumentSource | None = None,
        profiler: LocalDocumentProfiler | None = None,
        connection_factory: Callable[[], Connection] = connect,
    ):
        self.source_service = source_service or KnowledgeMapDocumentSource(
            connection_factory=connection_factory
        )
        self.profiler = profiler or LocalDocumentProfiler()
        self.connection_factory = connection_factory

    def _read_current(self, source: str) -> dict[str, Any] | None:
        with self.connection_factory() as conn:
            return KnowledgeMapRepository(conn).get_current_profile(source)

    def _is_reusable(
        self,
        profile: dict[str, Any] | None,
        snapshot: DocumentSnapshot,
        candidates: tuple[PassageCandidate, ...],
        *,
        conn: Connection | None = None,
    ) -> bool:
        if profile is None or not _profile_compatible(profile, snapshot):
            return False
        owns_connection = conn is None
        if owns_connection:
            with self.connection_factory() as owned_conn:
                rows = KnowledgeMapRepository(owned_conn).get_passages(profile["profile_id"])
                return _passage_integrity(profile, rows, candidates)
        rows = KnowledgeMapRepository(conn).get_passages(profile["profile_id"])
        return _passage_integrity(profile, rows, candidates)

    def _refresh_reuse_locators(
        self,
        source: str,
        snapshot: DocumentSnapshot,
        expected_profile_id: Any,
        candidates: tuple[PassageCandidate, ...],
    ) -> bool:
        candidate_by_reference = {item.passage_reference: item for item in candidates}
        with self.source_service.persistence_guard(source), self.connection_factory() as conn:
            current_snapshot = self.source_service.read(
                conn, source, lock_for_persistence=True
            )
            if (
                current_snapshot.source_sha256 != snapshot.source_sha256
                or current_snapshot.extraction_sha256 != snapshot.extraction_sha256
            ):
                return False
            repo = KnowledgeMapRepository(conn)
            current = repo.get_current_profile(source)
            if current is None or current["profile_id"] != expected_profile_id:
                return False
            rows = repo.get_passages(expected_profile_id)
            if not _profile_compatible(current, current_snapshot) or not _passage_integrity(
                current, rows, candidates
            ):
                return False
            for row in rows:
                candidate = candidate_by_reference[row["passage_reference"]]
                if row.get("chunk_locator") != candidate.chunk_locator:
                    repo.update_passage_locator(
                        profile_id=expected_profile_id,
                        passage_id=row["passage_id"],
                        chunk_locator=candidate.chunk_locator,
                    )
        return True

    def profile_document(self, source: str, *, force: bool = False) -> ProfileDocumentResult:
        if not settings.knowledge_map_enabled:
            raise KnowledgeMapDisabled("Knowledge Map is disabled by configuration.")

        snapshot = self.source_service.load(source)
        candidates, selected_pages, selection_policy = build_passages(snapshot)
        current = self._read_current(source)
        if not force and self._is_reusable(current, snapshot, candidates):
            if self._refresh_reuse_locators(source, snapshot, current["profile_id"], candidates):
                profile_json = current["profile_json"]
                return ProfileDocumentResult(
                    profile_id=current["profile_id"],
                    document_source=source,
                    result="reused",
                    profile_json=profile_json,
                    llm_call_count=0,
                    retry_count=0,
                    estimated_input_tokens=0,
                    output_tokens=None,
                    elapsed_seconds=0.0,
                )

        # The LLM runs before opening any persistence transaction.
        generation = self.profiler.generate(candidates)
        coverage = _coverage_metadata(
            snapshot,
            selected_pages=selected_pages,
            selection_policy=selection_policy,
            initial_passages=candidates,
            generation=generation,
        )
        profile_json = {
            **generation.profile,
            "profile_schema_version": settings.knowledge_map_profile_schema_version,
            "extraction_version": snapshot.extraction_version,
            "coverage": coverage,
            "generation_metadata": {
                "model_name": generation.model_name,
                "prompt_version": generation.prompt_version,
                "attempt_count": generation.attempts,
                "elapsed_seconds": round(generation.elapsed_seconds, 3),
                "estimated_input_tokens": generation.estimated_input_tokens,
                "output_tokens": generation.output_tokens,
                "keyword_validation": generation.keyword_validation_statistics or {
                    "generated_keywords": len(generation.profile.get("keywords", [])),
                    "unmatched_keywords_discarded": 0,
                    "duplicate_keywords_removed": 0,
                    "valid_unique_keywords_retained": len(generation.profile.get("keywords", [])),
                },
            },
        }
        profile_id = uuid4()
        passage_ids = {p.passage_reference: uuid4() for p in generation.analyzed_passages}

        with self.source_service.persistence_guard(source), self.connection_factory() as conn:
            # This short transaction locks the document row (used by existing
            # reindex/rename flows), original file rows, and current chunk rows.
            current_snapshot = self.source_service.read(
                conn, source, lock_for_persistence=True
            )
            if (
                current_snapshot.source_sha256 != snapshot.source_sha256
                or current_snapshot.extraction_sha256 != snapshot.extraction_sha256
            ):
                raise ConcurrentDocumentChange(
                    "Document source or indexed content changed during profiling; result was discarded."
                )

            repo = KnowledgeMapRepository(conn)
            concurrent_current = repo.get_current_profile(source)
            if (
                not force
                and _profile_compatible(concurrent_current, current_snapshot)
                and concurrent_current is not None
                and self._is_reusable(
                    concurrent_current, current_snapshot, candidates, conn=conn
                )
            ):
                return ProfileDocumentResult(
                    profile_id=concurrent_current["profile_id"],
                    document_source=source,
                    result="reused_after_concurrent_generation",
                    profile_json=concurrent_current["profile_json"],
                    llm_call_count=generation.attempts,
                    retry_count=max(0, generation.attempts - 1),
                    estimated_input_tokens=generation.estimated_input_tokens,
                    output_tokens=generation.output_tokens,
                    elapsed_seconds=generation.elapsed_seconds,
                )

            repo.supersede_current_profiles(source)
            repo.insert_profile(
                profile_id=profile_id,
                document_source=source,
                source_sha256=snapshot.source_sha256,
                extraction_sha256=snapshot.extraction_sha256,
                extraction_version=snapshot.extraction_version,
                profile_json=profile_json,
                profile_schema_version=settings.knowledge_map_profile_schema_version,
                profile_status="Ready",
                is_current=True,
            )
            for passage in generation.analyzed_passages:
                repo.insert_passage(
                    passage_id=passage_ids[passage.passage_reference],
                    profile_id=profile_id,
                    passage_reference=passage.passage_reference,
                    physical_page=passage.physical_page,
                    start_offset=passage.start_offset,
                    end_offset=passage.end_offset,
                    source_text=passage.source_text,
                    passage_sha256=passage.passage_sha256,
                    chunk_locator=passage.chunk_locator,
                )

        return ProfileDocumentResult(
            profile_id=profile_id,
            document_source=source,
            result="created",
            profile_json=profile_json,
            llm_call_count=generation.attempts,
            retry_count=max(0, generation.attempts - 1),
            estimated_input_tokens=generation.estimated_input_tokens,
            output_tokens=generation.output_tokens,
            elapsed_seconds=generation.elapsed_seconds,
        )
