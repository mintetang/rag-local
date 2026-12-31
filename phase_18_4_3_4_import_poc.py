#!/usr/bin/env python3
"""Validate and (only on the named temporary database) import the V7 POC.

Dry-run is the default. The utility never imports to production. It uses
libpq's standard password-file lookup through psycopg; it accepts no password
argument and never logs source excerpts, document contents, or credentials.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import logging
import re
import sys
import unicodedata
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    import psycopg
    from psycopg.types.json import Jsonb
except ImportError:  # pragma: no cover - evaluated when invoked by the operator
    psycopg = None
    Jsonb = None


HOST_DEFAULT = "192.168.70.128"
PORT_DEFAULT = 5432
TEMP_DATABASE = "rag_local_phase1843_test_20261230"
PRODUCTION_DATABASE = "vectordb"
SCHEMA = "rag_local"
PROFILE_PATH_DEFAULT = Path(r"C:\Temp\Phase18_3_1_2DE\curated_document_profiles.json")
RELATIONSHIP_PATH_DEFAULT = Path(r"C:\Temp\Phase18_3_1_2DE\document_relationships.json")
V7_PATH_DEFAULT = Path(r"C:\Temp\Phase18_3_1_2F\semantic_knowledge_map_v7.html")
UUID_NAMESPACE = uuid.UUID("2b23fa2e-9704-4b76-9cee-3d8ebf346b25")
EXPECTED_TABLES = {
    "km_generation_runs",
    "km_document_profiles",
    "km_passages",
    "km_relationships",
    "km_relationship_evidence",
    "km_curation_history",
}
HEX_64 = re.compile(r"^[0-9a-fA-F]{64}$")
GRAPH_DATA_RE = re.compile(
    r"<script\b[^>]*id=[\"']graphData[\"'][^>]*>(.*?)</script>", re.I | re.S
)


class ValidationError(Exception):
    """Input or target validation failure with safe, non-content diagnostics."""


def artifact_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def deterministic_uuid(kind: str, reference: str) -> uuid.UUID:
    return uuid.uuid5(UUID_NAMESPACE, f"rag-local:poc:v7:{kind}:{reference}")


def norm_excerpt(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value)).strip()


def read_json(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8-sig") as stream:
            value = json.load(stream)
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        raise ValidationError(f"Cannot read structured artifact {path.name} ({type(exc).__name__}).") from None
    if not isinstance(value, dict):
        raise ValidationError(f"Structured artifact {path.name} must contain a JSON object.")
    return value


def read_v7(path: Path) -> dict[str, Any]:
    try:
        source = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"Cannot read V7 reference ({type(exc).__name__}).") from None
    match = GRAPH_DATA_RE.search(source)
    if not match:
        raise ValidationError("V7 graphData JSON block was not found.")
    try:
        # Script contents are raw text in HTML; parse literally first so JSON
        # strings containing ampersand sequences are not altered.
        graph = json.loads(match.group(1))
    except json.JSONDecodeError:
        try:
            graph = json.loads(html.unescape(match.group(1)))
        except json.JSONDecodeError:
            raise ValidationError("V7 graphData JSON could not be parsed.") from None
    if not isinstance(graph, dict):
        raise ValidationError("V7 graphData must be a JSON object.")
    return graph


def load_inputs(profile_path: Path, relationship_path: Path, v7_path: Path) -> dict[str, Any]:
    profiles = read_json(profile_path)
    relationships = read_json(relationship_path)
    v7 = read_v7(v7_path)
    docs = profiles.get("documents")
    rels = relationships.get("relationships")
    pairs = relationships.get("pairs")
    if not all(isinstance(x, list) for x in (docs, rels, pairs)):
        raise ValidationError("POC profile/relationship artifacts have an unexpected top-level shape.")
    if len(docs) != 5 or len(pairs) != 10 or len(rels) != 11:
        raise ValidationError("POC scope differs from the accepted 5-document/10-pair/11-proposal baseline.")
    if len(v7.get("documents", [])) != 5 or len(v7.get("pair_evaluations", [])) != 10:
        raise ValidationError("V7 scope differs from the accepted POC baseline.")
    if canonical(rels) != canonical(v7.get("relationships")):
        raise ValidationError("Structured relationship proposals do not exactly match V7.")
    if canonical(pairs) != canonical(v7.get("pair_evaluations")):
        raise ValidationError("Structured pair evaluations do not exactly match V7.")

    v7_docs = {d.get("document_id"): d for d in v7["documents"]}
    passages: dict[tuple[str, str], dict[str, Any]] = {}
    passage_conflicts: list[tuple[str, str]] = []
    bad_source_hashes: list[str] = []
    profile_mismatches: list[tuple[str, str]] = []
    profile_evidence_occurrences = 0
    for doc in docs:
        doc_id = doc.get("document_id")
        if doc_id not in v7_docs:
            profile_mismatches.append((str(doc_id), "missing_from_v7"))
            continue
        for field in ("filename", "profile", "resolved_evidence_by_statement"):
            if canonical(doc.get(field)) != canonical(v7_docs[doc_id].get(field)):
                profile_mismatches.append((str(doc_id), field))
        if not HEX_64.fullmatch(str(doc.get("source_sha256", ""))):
            bad_source_hashes.append(str(doc_id))
        for evidence_list in (doc.get("resolved_evidence_by_statement") or {}).values():
            if not isinstance(evidence_list, list):
                raise ValidationError(f"Evidence collection has an invalid shape for {doc_id}.")
            for evidence in evidence_list:
                profile_evidence_occurrences += 1
                passage_id = evidence.get("passage_id")
                if not passage_id:
                    raise ValidationError(f"A profile evidence record has no passage ID for {doc_id}.")
                if any(k not in evidence for k in ("physical_page", "start_offset", "end_offset", "quote")):
                    raise ValidationError(f"A profile evidence record is incomplete for {doc_id}.")
                key = (doc_id, passage_id)
                previous = passages.get(key)
                if previous is not None and canonical(previous) != canonical(evidence):
                    passage_conflicts.append((str(doc_id), str(passage_id)))
                else:
                    passages[key] = evidence
    if profile_mismatches:
        raise ValidationError(f"Profile/V7 differences found ({len(profile_mismatches)} field mismatches).")
    if passage_conflicts:
        raise ValidationError(f"Conflicting definitions found for {len(passage_conflicts)} POC passages.")
    if bad_source_hashes:
        raise ValidationError(f"Invalid source SHA256 fields found for {len(bad_source_hashes)} documents.")

    profile_ids = {d["document_id"] for d in docs}
    pocs = set(passages)
    rel_ids: set[str] = set()
    relationship_ref_errors: list[str] = []
    profile_evidence_errors: list[str] = []
    for doc in docs:
        doc_id = doc["document_id"]
        profile = doc.get("profile") or {}
        statement_refs: list[str] = []
        statement_refs.extend((profile.get("main_objective") or {}).get("evidence_ids") or [])
        for key_point in profile.get("key_points") or []:
            statement_refs.extend(key_point.get("evidence_ids") or [])
        if any((doc_id, passage_id) not in pocs for passage_id in statement_refs):
            profile_evidence_errors.append(str(doc_id))
    for rel in rels:
        rel_id = str(rel.get("relationship_id", ""))
        if not rel_id or rel_id in rel_ids:
            raise ValidationError("Relationship proposal IDs are missing or duplicated.")
        rel_ids.add(rel_id)
        source = rel.get("source_document_id")
        target = rel.get("target_document_id")
        if source not in profile_ids or target not in profile_ids or source == target:
            relationship_ref_errors.append(rel_id)
        if rel.get("status") != "AI_PROPOSED":
            raise ValidationError(f"Unexpected initial relationship status on proposal {rel_id}.")
        source_refs = rel.get("source_evidence_ids") or []
        target_refs = rel.get("target_evidence_ids") or []
        if any((source, p) not in pocs for p in source_refs) or any((target, p) not in pocs for p in target_refs):
            relationship_ref_errors.append(rel_id)
        expected_pairs = {(source, p) for p in source_refs} | {(target, p) for p in target_refs}
        resolved_pairs = {(e.get("document_id"), e.get("passage_id")) for e in (rel.get("resolved_evidence") or [])}
        if expected_pairs != resolved_pairs:
            relationship_ref_errors.append(rel_id)
        for evidence in (rel.get("resolved_evidence") or []):
            key = (evidence.get("document_id"), evidence.get("passage_id"))
            profile_item = passages.get(key)
            if profile_item is None or any(
                profile_item.get(field) != evidence.get(field)
                for field in ("physical_page", "start_offset", "end_offset", "quote")
            ):
                relationship_ref_errors.append(rel_id)
    if profile_evidence_errors:
        raise ValidationError(f"Profile evidence ID references are missing for {len(profile_evidence_errors)} documents.")
    if relationship_ref_errors:
        raise ValidationError(f"Unsupported document/evidence references found on {len(set(relationship_ref_errors))} proposals.")

    return {
        "profiles": profiles,
        "relationships": relationships,
        "v7": v7,
        "documents": docs,
        "relationship_rows": rels,
        "pairs": pairs,
        "passages": passages,
        "profile_evidence_occurrences": profile_evidence_occurrences,
        "hashes": {
            "profiles": artifact_sha(profile_path),
            "relationships": artifact_sha(relationship_path),
            "v7": artifact_sha(v7_path),
        },
        "paths": {
            "profiles": str(profile_path),
            "relationships": str(relationship_path),
            "v7": str(v7_path),
        },
    }


def load_extraction_map(path: Path | None, docs: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    if path is None:
        return {}
    data = read_json(path)
    entries = data.get("documents")
    if not isinstance(entries, dict):
        raise ValidationError("Extraction map must have a 'documents' object keyed by POC document ID.")
    expected_ids = {d["document_id"] for d in docs}
    result: dict[str, dict[str, str]] = {}
    for doc_id in expected_ids:
        item = entries.get(doc_id)
        if not isinstance(item, dict):
            raise ValidationError(f"Extraction map is missing {doc_id}.")
        for key in ("source_sha256", "extraction_sha256", "extraction_version", "profile_schema_version"):
            if not item.get(key):
                raise ValidationError(f"Extraction map is missing {key} for {doc_id}.")
        if str(item["source_sha256"]).lower() != str(next(d["source_sha256"] for d in docs if d["document_id"] == doc_id)).lower():
            raise ValidationError(f"Extraction map source hash differs for {doc_id}.")
        if not HEX_64.fullmatch(str(item["extraction_sha256"])):
            raise ValidationError(f"Extraction map has an invalid extraction SHA256 for {doc_id}.")
        result[doc_id] = {k: str(item[k]) for k in ("source_sha256", "extraction_sha256", "extraction_version", "profile_schema_version")}
    return result


def validate_database(args: argparse.Namespace, inputs: dict[str, Any]) -> dict[str, Any]:
    if psycopg is None:
        raise ValidationError("psycopg is not installed in this Python environment.")
    readonly = args.mode == "dry-run"
    opts = "-c statement_timeout=60000"
    if readonly:
        opts += " -c default_transaction_read_only=on"
    try:
        conn = psycopg.connect(
            host=args.host,
            port=args.port,
            dbname=args.database,
            user=args.user,
            password=None,
            connect_timeout=8,
            options=opts,
        )
    except Exception as exc:
        raise ValidationError(f"Database connection failed ({type(exc).__name__}); no retry was attempted.") from None
    with conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user, inet_server_addr(), inet_server_port(), current_setting('server_version')")
            identity = cur.fetchone()
            if identity[0] != args.database:
                raise ValidationError("Connected database identity differs from the explicit target.")
            cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE' ORDER BY table_name", (SCHEMA,))
            tables = [r[0] for r in cur.fetchall()]
            missing = sorted(EXPECTED_TABLES - set(tables))
            if missing:
                raise ValidationError(f"Target schema is missing {len(missing)} Knowledge Map tables.")
            cur.execute("SELECT extname, extversion FROM pg_extension ORDER BY extname")
            extensions = cur.fetchall()
            cur.execute("SELECT count(*) FROM rag_local.km_generation_runs")
            existing_runs = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM rag_local.km_document_profiles")
            existing_profiles = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM rag_local.km_passages")
            existing_passages = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM rag_local.km_relationships")
            existing_relationships = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM rag_local.km_relationship_evidence")
            existing_evidence = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM rag_local.km_curation_history")
            existing_history = cur.fetchone()[0]
            cur.execute("SELECT document_source, filename, lower(sha256), encode(digest(file_data,'sha256'),'hex') FROM rag_local.document_files WHERE file_role='original'")
            originals = cur.fetchall()
            source_map: dict[str, str] = {}
            mapping_method: dict[str, str] = {}
            hash_valid: dict[str, bool] = {}
            for doc in inputs["documents"]:
                expected_hash = str(doc["source_sha256"]).lower()
                all_hash_hits = [r for r in originals if r[2] == expected_hash and r[3].lower() == expected_hash]
                exact_name_hits = [r for r in all_hash_hits if r[1] == doc["filename"]]
                chosen = exact_name_hits if len(exact_name_hits) == 1 else all_hash_hits
                if len(chosen) == 1:
                    source_map[doc["document_id"]] = chosen[0][0]
                    mapping_method[doc["document_id"]] = "filename_and_sha256" if chosen[0][1] == doc["filename"] else "unique_sha256_rename"
                    hash_valid[doc["document_id"]] = True
                else:
                    mapping_method[doc["document_id"]] = "ambiguous_sha256" if len(chosen) > 1 else "unmatched_sha256"
                    hash_valid[doc["document_id"]] = False
            mapped_sources = list(source_map.values())
            chunks: dict[tuple[str, int | None], list[tuple[str, str]]] = defaultdict(list)
            if mapped_sources:
                cur.execute("SELECT source, page, chunk_id, content FROM rag_local.document_chunks WHERE source = ANY(%s)", (mapped_sources,))
                for source, page, chunk_id, content in cur.fetchall():
                    chunks[(source, page)].append((chunk_id, content))

            passage_checks: dict[tuple[str, str], dict[str, bool]] = {}
            occurrence_exact = 0
            occurrence_normalized = 0
            occurrence_count = 0
            offset_length_matches = 0
            for doc in inputs["documents"]:
                doc_id = doc["document_id"]
                source = source_map.get(doc_id)
                for evidence_list in (doc.get("resolved_evidence_by_statement") or {}).values():
                    for item in evidence_list:
                        passage_id = item["passage_id"]
                        quote = item["quote"]
                        page = item["physical_page"]
                        page_chunks = chunks.get((source, page), []) if source else []
                        exact = any(quote and quote in text for _, text in page_chunks)
                        normalized_quote = norm_excerpt(quote)
                        normalized = any(normalized_quote and normalized_quote in norm_excerpt(text) for _, text in page_chunks)
                        key = (doc_id, passage_id)
                        old = passage_checks.get(key)
                        if old and (old["exact"] != exact or old["normalized"] != normalized):
                            raise ValidationError(f"Repeated passage validation differs for {doc_id}.")
                        passage_checks[key] = {"exact": exact, "normalized": normalized}
                        occurrence_count += 1
                        occurrence_exact += int(exact)
                        occurrence_normalized += int(normalized)
                        offset_length_matches += int(item["end_offset"] - item["start_offset"] == len(quote))

            unverified_exact = sorted(
                [(doc_id, passage_id) for (doc_id, passage_id), check in passage_checks.items() if not check["exact"]]
            )
            normalized_only = sorted(
                [(doc_id, passage_id) for (doc_id, passage_id), check in passage_checks.items() if check["normalized"] and not check["exact"]]
            )
            unmatched_normalized = sorted(
                [(doc_id, passage_id) for (doc_id, passage_id), check in passage_checks.items() if not check["normalized"]]
            )
            relationship_reviews: list[str] = []
            valid_relationships: list[dict[str, Any]] = []
            for rel in inputs["relationship_rows"]:
                source_doc = rel["source_document_id"]
                target_doc = rel["target_document_id"]
                source_refs = rel.get("source_evidence_ids") or []
                target_refs = rel.get("target_evidence_ids") or []
                support_ok = bool(source_refs and target_refs)
                support_ok = support_ok and hash_valid.get(source_doc, False) and hash_valid.get(target_doc, False)
                support_ok = support_ok and all(passage_checks.get((source_doc, p), {}).get("exact", False) for p in source_refs)
                support_ok = support_ok and all(passage_checks.get((target_doc, p), {}).get("exact", False) for p in target_refs)
                if support_ok:
                    valid_relationships.append(rel)
                else:
                    relationship_reviews.append(str(rel["relationship_id"]))
            return {
                "identity": {
                    "database": identity[0], "user": identity[1], "server_ip": str(identity[2]),
                    "server_port": identity[3], "server_version": identity[4],
                },
                "tables": tables,
                "extensions": extensions,
                "existing_km_rows": {
                    "generation_runs": existing_runs, "profiles": existing_profiles,
                    "passages": existing_passages, "relationships": existing_relationships,
                    "evidence": existing_evidence, "curation_history": existing_history,
                },
                "source_map": source_map,
                "mapping_method": mapping_method,
                "source_hash_valid": hash_valid,
                "passage_checks": passage_checks,
                "passage_evidence_summary": {
                    "occurrences": occurrence_count,
                    "unique_passages": len(passage_checks),
                    "exact_occurrence_matches": occurrence_exact,
                    "whitespace_normalized_occurrence_matches": occurrence_normalized,
                    "exact_offset_length_matches": offset_length_matches,
                    "unverified_exact_unique_passages": unverified_exact,
                    "normalized_only_unique_passages": normalized_only,
                    "unmatched_even_after_normalization": unmatched_normalized,
                },
                "valid_relationships": valid_relationships,
                "relationship_review_ids": relationship_reviews,
            }


def summary_for_print(inputs: dict[str, Any], db: dict[str, Any], extraction_map: dict[str, Any]) -> dict[str, Any]:
    return {
        "mode": "dry-run",
        "target": db["identity"],
        "poc_scope": {
            "documents": len(inputs["documents"]),
            "pairs": len(inputs["pairs"]),
            "relationships": len(inputs["relationship_rows"]),
            "failed_pairs": len(inputs["relationships"].get("failed_pairs") or []),
            "initial_relationship_statuses": sorted({str(r.get("status")) for r in inputs["relationship_rows"]}),
        },
        "v7_consistency": "exact for profiles/evidence, pairs, and relationships",
        "artifact_sha256": inputs["hashes"],
        "document_mapping_methods": db["mapping_method"],
        "source_hash_all_match": all(db["source_hash_valid"].values()),
        "passage_validation": db["passage_evidence_summary"],
        "relationship_review_ids": db["relationship_review_ids"],
        "extraction_metadata_present": len(extraction_map),
        "database_km_rows": db["existing_km_rows"],
        "proposed_rows_if_fully_validated": {
            "generation_runs": 1, "profiles": len(inputs["documents"]),
            "passages": len(inputs["passages"]), "relationships": len(inputs["relationship_rows"]),
            "evidence_links": sum(len(r.get("source_evidence_ids") or []) + len(r.get("target_evidence_ids") or []) for r in inputs["relationship_rows"]),
            "curation_history": 0,
        },
        "import_ready": bool(
            all(db["source_hash_valid"].values())
            and len(extraction_map) == len(inputs["documents"])
            and not db["passage_evidence_summary"]["unverified_exact_unique_passages"]
        ),
    }


def make_import_rows(inputs: dict[str, Any], db: dict[str, Any], extraction_map: dict[str, dict[str, str]]) -> dict[str, Any]:
    doc_by_id = {d["document_id"]: d for d in inputs["documents"]}
    profile_ids = {
        doc_id: deterministic_uuid("profile", f"{doc_id}:{doc_by_id[doc_id]['source_sha256'].lower()}")
        for doc_id in doc_by_id
    }
    passage_ids = {
        key: deterministic_uuid("passage", f"{key[0]}:{doc_by_id[key[0]]['source_sha256'].lower()}:{key[1]}")
        for key in inputs["passages"]
    }
    run_id = uuid.uuid4()
    profiles = []
    for doc_id, doc in doc_by_id.items():
        mapping = extraction_map[doc_id]
        profiles.append({
            "profile_id": profile_ids[doc_id], "document_source": db["source_map"][doc_id],
            "source_sha256": mapping["source_sha256"].lower(),
            "extraction_sha256": mapping["extraction_sha256"].lower(),
            "extraction_version": mapping["extraction_version"],
            "profile_json": doc["profile"], "profile_schema_version": mapping["profile_schema_version"],
            "profile_status": "Ready", "is_current": True, "generation_run_id": run_id,
        })
    passages = []
    for (doc_id, passage_reference), item in inputs["passages"].items():
        passages.append({
            "passage_id": passage_ids[(doc_id, passage_reference)],
            "profile_id": profile_ids[doc_id], "passage_reference": passage_reference,
            "physical_page": item["physical_page"], "start_offset": item["start_offset"],
            "end_offset": item["end_offset"], "source_text": item["quote"],
            "passage_sha256": hashlib.sha256(item["quote"].encode("utf-8")).hexdigest(),
            "chunk_locator": None,
        })
    rels = []
    evidence = []
    for rel in db["valid_relationships"]:
        rel_id = deterministic_uuid("relationship", str(rel["relationship_id"]))
        rels.append({
            "relationship_id": rel_id,
            "source_document": db["source_map"][rel["source_document_id"]],
            "target_document": db["source_map"][rel["target_document_id"]],
            "source_profile_id": profile_ids[rel["source_document_id"]],
            "target_profile_id": profile_ids[rel["target_document_id"]],
            "label": rel["label"], "relationship_type": rel["relationship_type"],
            "directionality": rel["directionality"], "explanation": rel["explanation"],
            "curation_status": "AI_PROPOSED", "evidence_status": "VALID",
            "original_proposal": rel, "origin_reference": f"poc:v7:{rel['relationship_id']}",
            "generation_run_id": run_id, "revision": 1,
        })
        for role, ids, doc_id in (
            ("source", rel.get("source_evidence_ids") or [], rel["source_document_id"]),
            ("target", rel.get("target_evidence_ids") or [], rel["target_document_id"]),
        ):
            for order, passage_reference in enumerate(ids):
                evidence.append({
                    "relationship_id": rel_id,
                    "passage_id": passage_ids[(doc_id, passage_reference)],
                    "evidence_role": role, "display_order": order,
                })
    return {"run_id": run_id, "profiles": profiles, "passages": passages, "relationships": rels, "evidence": evidence}


def import_rows(args: argparse.Namespace, inputs: dict[str, Any], db: dict[str, Any], extraction_map: dict[str, dict[str, str]]) -> dict[str, Any]:
    if args.database != TEMP_DATABASE or not args.allow_temporary_import:
        raise ValidationError("Import requires the exact temporary database and --allow-temporary-import.")
    if args.database == PRODUCTION_DATABASE:
        raise ValidationError("Production import is disabled in this utility.")
    if len(extraction_map) != len(inputs["documents"]):
        raise ValidationError("Import refused: an approved extraction hash/version map for all five POC documents is required.")
    if not all(db["source_hash_valid"].values()):
        raise ValidationError("Import refused: at least one original file mapping/hash is unresolved.")
    if db["passage_evidence_summary"]["unverified_exact_unique_passages"]:
        raise ValidationError("Import refused: one or more passage excerpts are not exact matches to the current indexed chunks.")
    rows = make_import_rows(inputs, db, extraction_map)
    try:
        conn = psycopg.connect(
            host=args.host, port=args.port, dbname=args.database, user=args.user,
            password=None, connect_timeout=8, options="-c statement_timeout=60000",
        )
    except Exception as exc:
        raise ValidationError(f"Temporary database connection failed ({type(exc).__name__}); no retry was attempted.") from None

    with conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                cur.execute("SELECT current_database(), current_user")
                actual_db, actual_user = cur.fetchone()
                if actual_db != TEMP_DATABASE:
                    raise ValidationError("Connected database changed from the exact temporary target.")
                cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("rag-local:poc:v7:import",))
                cur.execute("SELECT count(*) FROM rag_local.km_generation_runs WHERE run_status IN ('PENDING','RUNNING')")
                if cur.fetchone()[0]:
                    raise ValidationError("Import refused: another generation run is active.")

                # Refuse conflicting profile identities; never overwrite curation or historical rows.
                for item in rows["profiles"]:
                    cur.execute("SELECT source_sha256,extraction_sha256,extraction_version,profile_json,profile_schema_version,is_current FROM rag_local.km_document_profiles WHERE profile_id=%s", (item["profile_id"],))
                    old = cur.fetchone()
                    if old is not None:
                        expected = (item["source_sha256"], item["extraction_sha256"], item["extraction_version"], item["profile_json"], item["profile_schema_version"], True)
                        if old != expected:
                            raise ValidationError("An existing deterministic profile ID has different content; import stopped without overwrite.")
                    cur.execute("SELECT profile_id FROM rag_local.km_document_profiles WHERE document_source=%s AND is_current", (item["document_source"],))
                    current = cur.fetchone()
                    if current and current[0] != item["profile_id"]:
                        raise ValidationError("A different current profile already exists for a target document.")

                # Idempotent complete re-import is a no-op and creates no duplicate run.
                missing_profiles = []
                for item in rows["profiles"]:
                    cur.execute("SELECT 1 FROM rag_local.km_document_profiles WHERE profile_id=%s", (item["profile_id"],))
                    if cur.fetchone() is None: missing_profiles.append(item)
                missing_passages = []
                for item in rows["passages"]:
                    cur.execute("SELECT profile_id,passage_reference,physical_page,start_offset,end_offset,source_text,passage_sha256,chunk_locator FROM rag_local.km_passages WHERE passage_id=%s", (item["passage_id"],))
                    old = cur.fetchone()
                    expected = (item["profile_id"],item["passage_reference"],item["physical_page"],item["start_offset"],item["end_offset"],item["source_text"],item["passage_sha256"],None)
                    if old is None: missing_passages.append(item)
                    elif old != expected: raise ValidationError("An existing deterministic passage ID has different content; import stopped without overwrite.")
                missing_relationships = []
                for item in rows["relationships"]:
                    cur.execute("SELECT source_document,target_document,source_profile_id,target_profile_id,label,relationship_type,directionality,explanation,curation_status,evidence_status,original_proposal,origin_reference,revision FROM rag_local.km_relationships WHERE relationship_id=%s", (item["relationship_id"],))
                    old = cur.fetchone()
                    expected = (item["source_document"],item["target_document"],item["source_profile_id"],item["target_profile_id"],item["label"],item["relationship_type"],item["directionality"],item["explanation"],item["curation_status"],item["evidence_status"],item["original_proposal"],item["origin_reference"],item["revision"])
                    if old is None: missing_relationships.append(item)
                    elif old != expected: raise ValidationError("An existing deterministic relationship ID differs; import stopped without overwrite.")
                missing_evidence = []
                for item in rows["evidence"]:
                    cur.execute("SELECT display_order FROM rag_local.km_relationship_evidence WHERE relationship_id=%s AND passage_id=%s AND evidence_role=%s", (item["relationship_id"],item["passage_id"],item["evidence_role"]))
                    old = cur.fetchone()
                    if old is None: missing_evidence.append(item)
                    elif old[0] != item["display_order"]: raise ValidationError("An existing deterministic evidence link has a different display order; import stopped without overwrite.")
                if not any((missing_profiles, missing_passages, missing_relationships, missing_evidence)):
                    return {"result": "idempotent_noop", "database": actual_db, "database_user": actual_user, "generation_run_created": False}

                run_id = rows["run_id"]
                cur.execute(
                    "INSERT INTO rag_local.km_generation_runs (run_id,run_type,run_status,settings_json,statistics_json,started_at) VALUES (%s,'import','RUNNING',%s,%s,now())",
                    (run_id, Jsonb({"source_artifact_sha256": inputs["hashes"], "poc_reference": "semantic_knowledge_map_v7"}), Jsonb({"expected_profiles": len(rows["profiles"]), "expected_passages": len(rows["passages"]), "verified_relationships": len(rows["relationships"])})),
                )
                for item in missing_profiles:
                    cur.execute("INSERT INTO rag_local.km_document_profiles (profile_id,document_source,source_sha256,extraction_sha256,extraction_version,profile_json,profile_schema_version,profile_status,is_current,generation_run_id) VALUES (%s,%s,%s,%s,%s,%s,%s,'Ready',true,%s)", (item["profile_id"],item["document_source"],item["source_sha256"],item["extraction_sha256"],item["extraction_version"],Jsonb(item["profile_json"]),item["profile_schema_version"],run_id))
                for item in missing_passages:
                    cur.execute("INSERT INTO rag_local.km_passages (passage_id,profile_id,passage_reference,physical_page,start_offset,end_offset,source_text,passage_sha256,chunk_locator) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,NULL)", (item["passage_id"],item["profile_id"],item["passage_reference"],item["physical_page"],item["start_offset"],item["end_offset"],item["source_text"],item["passage_sha256"]))
                for item in missing_relationships:
                    cur.execute("INSERT INTO rag_local.km_relationships (relationship_id,source_document,target_document,source_profile_id,target_profile_id,label,relationship_type,directionality,explanation,curation_status,evidence_status,original_proposal,origin_reference,generation_run_id,revision) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'AI_PROPOSED','VALID',%s,%s,%s,1)", (item["relationship_id"],item["source_document"],item["target_document"],item["source_profile_id"],item["target_profile_id"],item["label"],item["relationship_type"],item["directionality"],item["explanation"],Jsonb(item["original_proposal"]),item["origin_reference"],run_id))
                for item in missing_evidence:
                    cur.execute("INSERT INTO rag_local.km_relationship_evidence (relationship_id,passage_id,evidence_role,display_order) VALUES (%s,%s,%s,%s)", (item["relationship_id"],item["passage_id"],item["evidence_role"],item["display_order"]))
                status = "COMPLETED" if len(rows["relationships"]) == len(inputs["relationship_rows"]) else "PARTIAL"
                cur.execute("UPDATE rag_local.km_generation_runs SET run_status=%s,statistics_json=%s,completed_at=now() WHERE run_id=%s", (status,Jsonb({"profiles_inserted":len(missing_profiles),"passages_inserted":len(missing_passages),"relationships_inserted":len(missing_relationships),"evidence_links_inserted":len(missing_evidence),"curation_history_inserted":0}),run_id))
                return {"result": status.lower(), "database": actual_db, "database_user": actual_user, "generation_run_created": True, "inserted": {"profiles":len(missing_profiles),"passages":len(missing_passages),"relationships":len(missing_relationships),"evidence_links":len(missing_evidence),"curation_history":0}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("dry-run", "import"), default="dry-run")
    parser.add_argument("--host", default=HOST_DEFAULT)
    parser.add_argument("--port", type=int, default=PORT_DEFAULT)
    parser.add_argument("--database", required=True, help="Explicit PostgreSQL target; no implicit default")
    parser.add_argument("--user", default="postgres")
    parser.add_argument("--profiles-json", type=Path, default=PROFILE_PATH_DEFAULT)
    parser.add_argument("--relationships-json", type=Path, default=RELATIONSHIP_PATH_DEFAULT)
    parser.add_argument("--v7-html", type=Path, default=V7_PATH_DEFAULT)
    parser.add_argument("--extraction-map", type=Path)
    parser.add_argument("--allow-temporary-import", action="store_true")
    args = parser.parse_args(argv)

    if args.mode == "import" and (args.database != TEMP_DATABASE or not args.allow_temporary_import):
        parser.error(f"import mode is disabled except for {TEMP_DATABASE} with --allow-temporary-import")
    if args.mode == "import" and args.host != HOST_DEFAULT:
        parser.error(f"import mode requires the approved server {HOST_DEFAULT}")
    if args.mode == "import" and args.database == PRODUCTION_DATABASE:
        parser.error("production import is disabled")
    if args.mode == "import" and not args.extraction_map:
        parser.error("import mode requires an approved --extraction-map; no fingerprints are synthesized")

    try:
        inputs = load_inputs(args.profiles_json, args.relationships_json, args.v7_html)
        extraction_map = load_extraction_map(args.extraction_map, inputs["documents"])
        db = validate_database(args, inputs)
        if args.mode == "dry-run":
            print(json.dumps(summary_for_print(inputs, db, extraction_map), indent=2, ensure_ascii=True))
            return 0
        result = import_rows(args, inputs, db, extraction_map)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0
    except ValidationError as exc:
        logging.error("POC validation/import blocked: %s", str(exc))
        return 2
    except Exception as exc:
        logging.error("POC utility stopped safely (%s); no content or credentials logged.", type(exc).__name__)
        return 3


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s: %(message)s")
    sys.exit(main())
