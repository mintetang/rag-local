# KM-INT-001 — Keyword Grounding Reliability Correction

Date: 2026-12-30  
Status: implementation and automated verification complete.

## Changes

- `app/knowledge_map/intelligence.py`: prompt now instructs the model to copy keywords verbatim from supplied passage text and avoid unsupported synonyms, translations, abbreviations, or invented keywords. Prompt version advanced from `km-document-profile-prompt-v1` to `km-document-profile-prompt-v2`. Individual unmatched keywords are discarded; malformed entries, empty lists, zero retained keywords, overlength keywords, and more than 30 valid unique keywords remain rejected. Matching remains case-insensitive substring matching with case-insensitive deduplication.
- `app/knowledge_map/service.py`: persists sanitized keyword validation counts inside existing `generation_metadata`.
- `app/knowledge_map/manual_validate.py`: includes those counts in its existing JSON validation output.
- `tests/test_knowledge_map_document_intelligence.py`: adds focused keyword handling, count, retained-limit, invalid-evidence, and prompt-version reuse coverage; updates current prompt fixtures.

## Behavior and statistics

Before this correction, any unmatched keyword rejected the entire profile and could trigger the one controlled retry. Now unmatched keywords are individually discarded. The profile still fails if no valid unique keyword remains. No fuzzy or semantic matching was added.

The sanitized `generation_metadata.keyword_validation` object contains:

- `generated_keywords`
- `unmatched_keywords_discarded`
- `duplicate_keywords_removed`
- `valid_unique_keywords_retained`

Only counts are stored or printed; rejected keyword text and raw prompts are not logged. Prompt-version compatibility checks use the new v2 constant, so profiles generated under v1 are not reused.

## Verification

- Focused document intelligence tests: **27 passed, 11 subtests passed**.
- Full requested command, `\.venv\Scripts\python.exe -m pytest tests -q`: **105 passed, 2 skipped, 60 subtests passed**. Skips are the opt-in live PostgreSQL integration tests.
- Python compilation checks for the three modified application modules and focused test module: **passed**.

No actual LLM calls or live PostgreSQL integration tests were run. Database records and schema were not touched. Production configuration remains unchanged, the feature remains disabled by default, and no migration/API/frontend/Hermes/retrieval/ingestion changes or commit were made. The accepted KM-TEST-001 correction was preserved.

## Recommendation

**GO for a manually supervised G3.1B rerun against the isolated temporary database after user review. NO-GO for production use until that manual LLM/database validation and acceptance are complete.**
