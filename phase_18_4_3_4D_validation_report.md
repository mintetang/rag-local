# RAG Local — Phase 18.4.3.4D2–D3 Validation and Import Preparation

Date: 2026-12-30  
Status: Tasks A–C prepared; no import executed; awaiting user review before D4

## Decision summary

**D2 source validation: PARTIAL.** The structured POC dataset is consistent with accepted V7, and all five source fingerprints uniquely map to production originals. Passage-level validation is incomplete: only 11 of 32 unique POC passages exactly match current indexed chunks; 13 more match only after whitespace/NFKC normalization; 8 do not match even after that normalization. Exact matching is required for `VALID` evidence. All 11 relationship proposals therefore remain `UNVERIFIED` for review.

All five POC source profiles provide a source SHA256, but none provides an extraction SHA256 or extraction version. Production has zero Knowledge Map profile rows from which those values could be recovered. No fingerprint or extraction version was fabricated.

**D3 import utility: PREPARED.** Its default is read-only dry-run. Production import is hard-disabled; actual import mode requires the exact temporary database, a separate opt-in flag, a reviewed extraction map for every document, and exact evidence verification. The utility was run once in dry-run mode against explicit production target `192.168.70.128:5432/vectordb`; it performed no writes.

**Recommendation for D4: NO-GO.** Resolve extraction fingerprint/version metadata and all 21 exact-passage mismatches first. No POC row is currently eligible for import. No generation run was created.

## Source artifacts and authority

The import dataset comes from these structured files:

- `C:\Temp\Phase18_3_1_2DE\curated_document_profiles.json` — authoritative profile statements, POC document IDs, source SHA256 values, and resolved passage evidence.
- `C:\Temp\Phase18_3_1_2DE\document_relationships.json` — authoritative pair evaluations, original relationship proposals and source/target evidence references.
- `C:\Temp\Phase18_3_1_2F\semantic_knowledge_map_v7.html` — accepted V7 reference. Its embedded `graphData` was parsed for consistency checks; the V7 file was not modified.

Artifact SHA256 values and per-document mappings are in [phase_18_4_3_4D_import_manifest.json](</C:/Projects/rag-local/phase_18_4_3_4D_import_manifest.json>). Exact parsed profile/evidence fields, all pair evaluations and all 11 proposals match V7. There are five documents, ten evaluated pairs, zero failed pairs, and eleven distinct AI proposals. One pair has zero proposals; D1–D3 has three, confirming multiple relationships for one pair must be preserved. Every proposal starts `AI_PROPOSED`. The user confirmed no relationship curation export exists.

## Read-only production schema inspection

Connection: PostgreSQL 17.11 at `192.168.70.128:5432`, database `vectordb`, role `postgres`, using a read-only transaction. The deployed `rag_local` schema has 14 tables: the original eight plus all six Knowledge Map tables. Their columns, constraints, indexes, foreign keys and four deferred constraint triggers match the approved data model and the DDL decisions. Installed extensions are `vector` 0.8.7, `pgcrypto` 1.3, `pg_trgm` 1.6 and `plpgsql` 1.0.

All six Knowledge Map tables are empty: 0 generation runs, 0 profiles, 0 passages, 0 relationships, 0 evidence links and 0 curation-history rows. No import conflict or prior POC import was found.

## Document mapping and fingerprints

For each POC document, the artifact source SHA256 was compared with both the stored original SHA256 and a fresh SHA256 of `document_files.file_data`. All five matched exactly and mapped to one production document source.

| POC ID | POC filename | Mapping result |
|---|---|---|
| D1 | `Green Warehouse KPIs.pdf` | Exact filename and source SHA256 match |
| D2 | `FlexSim_vs_SIMUL8.pdf` | Exact filename and source SHA256 match |
| D3 | `工廠製造KPI_依角色追蹤指標.pdf` | Exact filename and source SHA256 match |
| D4 | `The Fundamentals of Process Capability.pdf` | Exact filename and source SHA256 match |
| D5 | `Minitab Intro.pdf` | POC filename differs; its SHA256 uniquely maps to production source `Minitab Introduction_Eng_FW_2026.pdf` |

There are no unmatched or ambiguous source fingerprints. The D5 difference is a resolvable historical filename mapping, not a content mismatch. All five extraction fingerprints and extraction-version fields are missing. The approved model requires these values, while its extraction canonicalization/version encoding remains unspecified. The import utility requires a reviewed per-document extraction map and does not derive one.

## Passage evidence validation

Profiles contain 44 evidence-reference occurrences representing 32 unique `(document_id, passage_id)` records. Validation compared each quote in memory against current `document_chunks.content` on the claimed physical page. No excerpt text was printed or added to artifacts.

- 13 of 44 occurrences match exactly; 11 unique passage IDs have exact matches.
- 26 of 44 occurrences match after NFKC plus whitespace collapsing; 24 unique passage IDs match under that looser comparison.
- 13 unique passages match only after normalization; this is a review signal, not accepted exact verification.
- 8 unique passages do not match even after normalization.
- 21 of 32 unique passage IDs therefore lack exact indexed-chunk verification.
- All 44 offset differences equal the quote string length. Offset units and extraction scope are still unspecified, so this is diagnostic only and does not certify offsets.

The 21 exact-unverified passage IDs are:

- D1: `D1-P02-S002`, `D1-P03-S002`
- D2: `D2-P01-S001`, `D2-P03-S001`
- D3: `D3-P01-S001`, `D3-P03-S001`
- D4: `D4-P01-S002`
- D5: `D5-P04-S001`, `D5-P05-S001`, `D5-P10-S001`, `D5-P12-S001`, `D5-P17-S001`, `D5-P19-S001`, `D5-P38-S001`, `D5-P39-S001`, `D5-P56-S002`, `D5-P56-S003`, `D5-P59-S001`, `D5-P60-S001`, `D5-P61-S001`, `D5-P66-S001`

All POC relationship evidence IDs refer to known POC passage records, but every one of the 11 proposals includes at least one exact-unverified passage. The proposals are therefore separately listed as `UNVERIFIED`; none can be imported as `VALID` or published as an active verified relationship. The manifest lists all proposal IDs without including explanations or excerpts.

## Field mapping

| POC field | Target / handling |
|---|---|
| `documents[].document_id` | Stable POC provenance and deterministic UUID input; not a production document key |
| `documents[].filename` | Resolve to the production `documents.source` using unique file SHA256; preserve POC filename in manifest. D5 resolves by unique hash because of rename. |
| `documents[].source_sha256` | `km_document_profiles.source_sha256`; accepted only after match to stored and computed original-file hash |
| `documents[].profile` | `km_document_profiles.profile_json`, preserving `main_objective`, `key_points`, statement IDs and evidence IDs without adding rows or changing statements |
| `resolved_evidence_by_statement` | Deduplicate by POC document ID and passage ID; `passage_id` becomes `km_passages.passage_reference`; `quote` becomes `source_text` only after verification; page and offsets map to passage columns |
| `passage_sha256` | Future import computes SHA256 over the exact stored UTF-8 excerpt; this is a direct hash of supplied text, not a reconstructed source fingerprint |
| `relationship_id` | Preserved as `origin_reference = poc:v7:<id>` and inside `original_proposal`; production UUID is deterministic UUIDv5 from the stable POC reference |
| `source_document_id`, `target_document_id` | Resolve through the document map to actual `documents.source` values |
| relationship label/type/direction/explanation | Corresponding columns on `km_relationships`; original complete proposal is preserved in JSONB without logging its text |
| `source_evidence_ids`, `target_evidence_ids` | `km_relationship_evidence` rows referencing the production profile’s passage UUIDs, only for verified proposals |
| initial relationship status | `AI_PROPOSED`; evidence status may be `VALID` only after both endpoint evidence sets are verified |
| pair evaluations and artifact provenance | Aggregate counts/artifact hashes in the import generation run; no raw prompt, response, quote or filename list in run logs/settings |
| relationship curation history | No export exists; create zero curation-history rows |

Expected counts if all inputs later validate: one import generation run, five profiles, 32 passages, 11 relationships, 41 evidence-link rows and zero curation-history rows. Current eligible count is zero.

## Import utility safeguards

[phase_18_4_3_4_import_poc.py](</C:/Projects/rag-local/phase_18_4_3_4_import_poc.py>) provides:

- `dry-run` default and a required explicit `--database` target.
- Read-only database validation in dry-run mode; `--password` is not accepted. It relies on standard libpq password-file lookup.
- Import disabled for `vectordb`; import mode accepts only `rag_local_phase1843_test_20261230` and requires `--allow-temporary-import`.
- A separate reviewed extraction map with source SHA256, extraction SHA256, extraction version and profile-schema version for all five documents. Missing metadata is never synthesized.
- Transactional serializable insertion under a transaction advisory lock. Any error rolls back the run and all rows.
- Deterministic UUIDv5 profile/passage/relationship IDs, exact-content conflict checks, idempotent complete re-import as a no-op, and no silent overwrite of current profiles or human curation.
- One generation-run row for a successful non-no-op logical import; `PARTIAL` status if unsupported proposals are skipped. No curation history is fabricated.
- Relationship import only when all source and target evidence is exactly verified. Unsupported proposals are reported by POC ID and omitted.
- Sanitized logs containing statuses/counts/IDs only, never credentials or document/passage text.

Proposed single-line PowerShell commands:

Dry-run against the production database (read-only only):

```powershell
.\.venv\Scripts\python.exe .\phase_18_4_3_4_import_poc.py --mode dry-run --host 192.168.70.128 --port 5432 --database vectordb --user postgres --profiles-json "C:\Temp\Phase18_3_1_2DE\curated_document_profiles.json" --relationships-json "C:\Temp\Phase18_3_1_2DE\document_relationships.json" --v7-html "C:\Temp\Phase18_3_1_2F\semantic_knowledge_map_v7.html"
```

Temporary import rehearsal after evidence issues are resolved and the reviewed extraction map exists:

```powershell
.\.venv\Scripts\python.exe .\phase_18_4_3_4_import_poc.py --mode import --host 192.168.70.128 --port 5432 --database rag_local_phase1843_test_20261230 --user postgres --profiles-json "C:\Temp\Phase18_3_1_2DE\curated_document_profiles.json" --relationships-json "C:\Temp\Phase18_3_1_2DE\document_relationships.json" --v7-html "C:\Temp\Phase18_3_1_2F\semantic_knowledge_map_v7.html" --extraction-map ".\phase_18_4_3_4D_extraction_map.json" --allow-temporary-import
```

The second command is intentionally not runnable with the current evidence state. It will fail closed until the extraction map is supplied and passage validation is resolved. Neither command was used for an import; the dry-run command was executed once, read-only.

## Final status

- Task A source validation: **PARTIAL / NO-GO for import** — V7 consistency and source hashes pass; extraction fingerprints are absent and 21 passage IDs lack exact verification.
- Task B utility preparation: **PASS** — dry-run works read-only; import mode is guarded and currently blocked by validation requirements.
- Task C deliverables: **PASS** — script, report and manifest prepared.
- Production writes/import: **NONE**.
- POC/V7 modification, LLM/embedding calls, backend/frontend/API/MCP changes, and Git commit: **NONE**.
- D4 recommendation: **NO-GO** until extraction version/fingerprint values and all passage mismatches are reviewed. Keep the 11 proposals out of verified active relationships.

Stop here for user review. No D4 import was executed.
