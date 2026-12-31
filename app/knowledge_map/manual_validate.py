"""Guarded manual validation runner for the temporary Knowledge Map database."""

from __future__ import annotations

import argparse
import json
from time import perf_counter

from app.config import settings
from app.db import connect
from app.knowledge_map.service import KnowledgeMapDocumentIntelligence


TEMP_DATABASE = "rag_local_phase1843_test_20261230"


def _require_isolated_target() -> None:
    if settings.pg_database != TEMP_DATABASE:
        raise SystemExit("Refusing manual validation: target must be the approved temporary database.")
    if settings.pg_host != "192.168.70.128" or settings.pg_port != 5432:
        raise SystemExit("Refusing manual validation: target host and port do not match the approved VM.")
    if settings.pg_user != "rag_local_app":
        raise SystemExit("Refusing manual validation: connect as rag_local_app.")


def _list_sources() -> int:
    schema = settings.pg_schema
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user")
            database, role = cur.fetchone()
            if database != TEMP_DATABASE or role != "rag_local_app":
                raise SystemExit("Connection identity did not match the isolated application target.")
            cur.execute(f'SELECT source FROM "{schema}".documents ORDER BY source')
            for (source,) in cur.fetchall():
                print(source)
    return 0


def _profile_sources(sources: list[str], optional_sources: list[str], force: bool) -> int:
    if not settings.knowledge_map_enabled:
        raise SystemExit("Set KNOWLEDGE_MAP_ENABLED=true for this explicit manual validation run.")
    _require_isolated_target()
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user")
            database, role = cur.fetchone()
            if database != TEMP_DATABASE or role != "rag_local_app":
                raise SystemExit("Connection identity did not match the isolated application target.")
            cur.execute(
                f'SELECT source FROM "{settings.pg_schema}".documents WHERE source = ANY(%s)',
                (sources + optional_sources,),
            )
            existing = {row[0] for row in cur.fetchall()}

    missing_required = sorted(set(sources) - existing)
    if missing_required:
        raise SystemExit("Required source filename was not found in the temporary database.")
    selected = list(sources)
    optional_missing = sorted(set(optional_sources) - existing)
    selected.extend(source for source in optional_sources if source in existing)
    if not selected:
        raise SystemExit("No source documents were selected.")

    service = KnowledgeMapDocumentIntelligence()
    for source in selected:
        start = perf_counter()
        result = service.profile_document(source, force=force)
        processing_seconds = perf_counter() - start

        reuse_start = perf_counter()
        reuse_result = service.profile_document(source, force=False)
        reuse_seconds = perf_counter() - reuse_start
        coverage = result.profile_json.get("coverage", {})
        generation = result.profile_json.get("generation_metadata", {})
        print(
            json.dumps(
                {
                    "source": source,
                    "result": result.result,
                    "coverage_status": coverage.get("status"),
                    "selected_pages": coverage.get("initially_selected_pages"),
                    "analyzed_pages": coverage.get("actually_analyzed_pages"),
                    "estimated_input_tokens": result.estimated_input_tokens,
                    "output_tokens": result.output_tokens,
                    "llm_call_count": result.llm_call_count,
                    "retry_count": result.retry_count,
                    "keyword_validation": generation.get("keyword_validation", {}),
                    "processing_seconds": round(processing_seconds, 3),
                    "generation_seconds": round(result.elapsed_seconds, 3),
                    "reuse_result": reuse_result.result,
                    "reuse_seconds": round(reuse_seconds, 3),
                    "notification": coverage.get("notification"),
                },
                ensure_ascii=False,
            )
        )
    if optional_missing:
        print(json.dumps({"optional_sources_not_found": optional_missing}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-sources", action="store_true")
    parser.add_argument("--source", action="append", default=[])
    parser.add_argument("--optional-source", action="append", default=[])
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    _require_isolated_target()
    if args.list_sources:
        return _list_sources()
    return _profile_sources(args.source, args.optional_source, args.force)


if __name__ == "__main__":
    raise SystemExit(main())
