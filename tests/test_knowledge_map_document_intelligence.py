import hashlib
import json
import unittest
from contextlib import nullcontext
from dataclasses import replace
from unittest.mock import Mock, patch

from app.config import settings
from app.knowledge_map.intelligence import (
    GenerationResult,
    LocalDocumentProfiler,
    PROFILE_PROMPT_VERSION,
    ProfileGenerationError,
    ProfileOutputError,
    _validate_profile_output,
    validate_profile_output,
)
from app.knowledge_map.passages import (
    PassageCandidate,
    build_passages,
    select_pages,
    select_passages_within_budget,
)
from app.knowledge_map.service import (
    ConcurrentDocumentChange,
    KnowledgeMapDisabled,
    KnowledgeMapDocumentIntelligence,
    _coverage_metadata,
    _profile_compatible,
    _passage_integrity,
)
from app.knowledge_map.source import (
    DocumentSnapshot,
    DocumentSnapshotError,
    IndexedChunk,
    IndexedPage,
    KnowledgeMapDocumentSource,
    _assemble_page,
    canonical_extraction_sha256,
)


def make_snapshot(*, source="doc.txt", text="renewable energy reduces costs"):
    chunk = IndexedChunk("mutable-chunk-id", 1, text, 0, len(text))
    page = IndexedPage(0, text, (chunk,))
    extraction_version = settings.knowledge_map_extraction_version
    return DocumentSnapshot(
        source=source,
        source_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        extraction_sha256=canonical_extraction_sha256((page,), extraction_version),
        extraction_version=extraction_version,
        content_type="txt",
        is_paginated=False,
        total_physical_pages=None,
        pages=(page,),
        total_indexed_characters=len(text),
    )


def valid_output(reference):
    return {
        "main_objective": {
            "statement": "Reduce renewable energy costs.",
            "evidence_refs": [reference],
        },
        "summary": {
            "statement": "The document discusses renewable energy and costs.",
            "evidence_refs": [reference],
        },
        "key_points": [
            {"statement": "Renewable energy reduces costs.", "evidence_refs": [reference]}
        ],
        "keywords": ["renewable energy"],
    }


class PageSelectionTests(unittest.TestCase):
    def test_all_required_page_selection_examples(self):
        cases = (
            (10, tuple(range(1, 11))),
            (20, tuple(range(1, 21))),
            (21, tuple(range(1, 16)) + tuple(range(17, 22))),
            (30, tuple(range(1, 16)) + tuple(range(26, 31))),
            (82, tuple(range(1, 16)) + tuple(range(78, 83))),
            (200, tuple(range(1, 16)) + tuple(range(196, 201))),
        )
        for count, expected in cases:
            with self.subTest(count=count):
                self.assertEqual(select_pages(tuple(range(1, count + 1)), 20), expected)

    def test_configurable_page_limit_and_deterministic_rounding(self):
        self.assertEqual(select_pages(tuple(range(1, 11)), 4), (1, 2, 3, 10))
        with self.assertRaises(ValueError):
            select_pages((1, 2), 0)


class FingerprintAndPassageTests(unittest.TestCase):
    def test_extraction_fingerprint_ignores_chunk_ids_and_input_page_order(self):
        first = IndexedPage(2, "second page", (IndexedChunk("old-id", 1, "second page", 0, 11),))
        second = IndexedPage(1, "first page", (IndexedChunk("other-id", 1, "first page", 0, 10),))
        renamed = IndexedPage(2, "second page", (IndexedChunk("new-id", 7, "second page", 0, 11),))
        self.assertEqual(
            canonical_extraction_sha256((first, second)),
            canonical_extraction_sha256((second, renamed)),
        )
        self.assertNotEqual(
            canonical_extraction_sha256((first, second)),
            canonical_extraction_sha256((second, IndexedPage(2, "changed", second.chunks))),
        )

    def test_extraction_fingerprint_is_independent_of_source_name_and_category(self):
        first = make_snapshot(source="original.md")
        renamed = make_snapshot(source="renamed.md")
        self.assertEqual(
            canonical_extraction_sha256(first.pages, first.extraction_version),
            canonical_extraction_sha256(renamed.pages, renamed.extraction_version),
        )

    def test_overlapping_chunks_stitch_to_stable_page_offsets(self):
        text, chunks = _assemble_page([
            ("chunk-a", 1, "abcdefghij"),
            ("chunk-b", 2, "ghijKLMN"),
        ])
        self.assertEqual(text, "abcdefghijKLMN")
        self.assertEqual((chunks[1].start_offset, chunks[1].end_offset), (6, 14))

    def test_passages_have_exact_text_hash_offsets_and_profile_scoped_references(self):
        text = "alpha beta gamma delta epsilon zeta eta theta"
        chunk = IndexedChunk("chunk-x", 1, text, 0, len(text))
        snapshot = DocumentSnapshot(
            "sample.pdf", "a" * 64, "b" * 64, "v1", "pdf", True, 1,
            (IndexedPage(1, text, (chunk,)),), len(text),
        )
        passages, selected, policy = build_passages(snapshot, page_limit=20, max_chars=16)
        self.assertEqual(selected, (1,))
        self.assertEqual(policy, "first_last_75_25")
        repeated, _, _ = build_passages(snapshot, page_limit=20, max_chars=16)
        self.assertEqual(
            [item.passage_reference for item in passages],
            [item.passage_reference for item in repeated],
        )
        for passage in passages:
            self.assertEqual(passage.source_text, text[passage.start_offset:passage.end_offset])
            self.assertEqual(
                passage.passage_sha256,
                hashlib.sha256(passage.source_text.encode("utf-8")).hexdigest(),
            )
            self.assertTrue(passage.passage_reference.startswith("km-passage-ref-v1:p1:cp:"))
            self.assertEqual(passage.physical_page, 1)
            self.assertEqual(passage.chunk_locator["chunks"][0]["chunk_id"], "chunk-x")

    def test_non_paginated_documents_use_page_zero_without_physical_page_numbers(self):
        passages, selected, policy = build_passages(make_snapshot(), page_limit=20, max_chars=12)
        self.assertEqual(selected, (0,))
        self.assertEqual(policy, "non_paginated_first_last_token_budget")
        self.assertTrue(all(passage.physical_page is None for passage in passages))
        self.assertTrue(all(":u0:cp:" in passage.passage_reference for passage in passages))

    def test_token_selection_respects_prompt_measurement_and_records_omissions(self):
        passages, _, _ = build_passages(make_snapshot(text="a" * 60), max_chars=10)
        kept, omitted, cost = select_passages_within_budget(
            passages,
            budget=3,
            measure=lambda values: 1 + len(values),
        )
        self.assertEqual(cost, 3)
        self.assertEqual(len(kept), 2)
        self.assertEqual(len(omitted), len(passages) - len(kept))


class SnapshotValidationTests(unittest.TestCase):
    class Cursor:
        def __init__(self, script):
            self.script = script
            self.current = None

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def execute(self, *_args):
            self.current = self.script.pop(0)

        def fetchone(self):
            return self.current[0]

        def fetchall(self):
            return self.current[1]

    class Connection:
        def __init__(self, script):
            self.script = script

        def cursor(self):
            return SnapshotValidationTests.Cursor(self.script)

    def _read_text_snapshot(self, raw, text, chunks):
        digest = hashlib.sha256(raw).hexdigest()
        script = [
            (("notes.txt",), []),
            (None, [("original", raw, digest, "txt")]),
            (None, chunks),
        ]
        service = KnowledgeMapDocumentSource(schema="rag_local", text_dir=".")
        return service.read(self.Connection(script), "notes.txt")

    def test_original_and_indexed_text_must_match_and_fingerprints_are_stable(self):
        raw = b"alpha beta"
        snapshot = self._read_text_snapshot(raw, "alpha beta", [("id-1", 0, 1, "alpha beta")])
        self.assertEqual(snapshot.source_sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(snapshot.total_indexed_characters, 10)
        self.assertEqual(snapshot.extraction_sha256, canonical_extraction_sha256(snapshot.pages, snapshot.extraction_version))

        with self.assertRaises(DocumentSnapshotError):
            self._read_text_snapshot(raw, "different", [("id-1", 0, 1, "different")])

    def test_empty_or_missing_indexed_content_is_rejected(self):
        raw = b"alpha"
        with self.assertRaises(DocumentSnapshotError):
            self._read_text_snapshot(raw, "alpha", [])
        with self.assertRaises(DocumentSnapshotError):
            self._read_text_snapshot(b"", "", [("id-1", 0, 1, "")])


class ProfileValidationAndGenerationTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot(text="renewable energy reduces costs")
        self.passages, _, _ = build_passages(self.snapshot)
        self.reference = self.passages[0].passage_reference

    def test_invalid_evidence_references_and_unsupported_claims_are_rejected(self):
        payload = valid_output(self.reference)
        payload["key_points"][0]["evidence_refs"] = ["invented-reference"]
        with self.assertRaises(ProfileOutputError):
            validate_profile_output(payload, self.passages)
        payload = valid_output(self.reference)
        payload["main_objective"]["statement"] = "Unrelated aerospace procurement strategy."
        with self.assertRaises(ProfileOutputError):
            validate_profile_output(payload, self.passages)

    def test_valid_keywords_are_preserved_with_sanitized_statistics(self):
        payload = valid_output(self.reference)
        payload["keywords"] = ["renewable energy", "costs"]
        profile, statistics = _validate_profile_output(payload, self.passages)
        self.assertEqual(profile["keywords"], ["renewable energy", "costs"])
        self.assertEqual(statistics, {
            "generated_keywords": 2,
            "unmatched_keywords_discarded": 0,
            "duplicate_keywords_removed": 0,
            "valid_unique_keywords_retained": 2,
        })

    def test_mixed_keywords_discard_unmatched_and_casefold_duplicates(self):
        payload = valid_output(self.reference)
        payload["keywords"] = [
            "renewable energy", "invented synonym", "Renewable Energy", "costs"
        ]
        profile, statistics = _validate_profile_output(payload, self.passages)
        self.assertEqual(profile["keywords"], ["renewable energy", "costs"])
        self.assertEqual(statistics, {
            "generated_keywords": 4,
            "unmatched_keywords_discarded": 1,
            "duplicate_keywords_removed": 1,
            "valid_unique_keywords_retained": 2,
        })

    def test_all_unmatched_keywords_reject_profile(self):
        payload = valid_output(self.reference)
        payload["keywords"] = ["invented synonym", "absent translation"]
        with self.assertRaisesRegex(ProfileOutputError, "No valid keywords"):
            validate_profile_output(payload, self.passages)

    def test_empty_or_malformed_keyword_inputs_are_rejected(self):
        for keywords in ([], "renewable energy", [""], [None], ["x" * 101]):
            with self.subTest(keywords_type=type(keywords).__name__, count=len(keywords)):
                payload = valid_output(self.reference)
                payload["keywords"] = keywords
                with self.assertRaises(ProfileOutputError):
                    validate_profile_output(payload, self.passages)

    def test_keyword_maximum_retained_count_is_enforced(self):
        terms = [f"kw{index:02d}" for index in range(31)]
        passage = replace(self.passages[0], source_text=self.passages[0].source_text + " " + " ".join(terms))
        payload = valid_output(self.reference)
        with self.assertRaisesRegex(ProfileOutputError, "maximum of 30"):
            validate_profile_output({**payload, "keywords": terms}, (passage,))
        accepted = validate_profile_output({**payload, "keywords": terms[:30]}, (passage,))
        self.assertEqual(len(accepted["keywords"]), 30)

    def test_keyword_length_limit_and_invalid_evidence_remain_enforced(self):
        payload = valid_output(self.reference)
        payload["keywords"] = ["x" * 101]
        with self.assertRaisesRegex(ProfileOutputError, "100 characters"):
            validate_profile_output(payload, self.passages)
        payload = valid_output("unknown-reference")
        payload["keywords"] = ["renewable energy"]
        with self.assertRaisesRegex(ProfileOutputError, "unavailable passage"):
            validate_profile_output(payload, self.passages)

    def test_prompt_version_change_invalidates_existing_profile_reuse(self):
        snapshot = self.snapshot
        profile = {
            "profile_status": "Ready",
            "source_sha256": snapshot.source_sha256,
            "extraction_sha256": snapshot.extraction_sha256,
            "extraction_version": snapshot.extraction_version,
            "profile_schema_version": settings.knowledge_map_profile_schema_version,
            "profile_json": {
                "coverage": {
                    "profiling_policy_version": settings.knowledge_map_profiling_policy_version,
                    "page_limit": settings.knowledge_map_page_limit,
                    "passage_max_chars": settings.knowledge_map_passage_max_chars,
                    "token_budget": {
                        "input_limit": settings.knowledge_map_input_token_budget,
                        "reserved_output": settings.knowledge_map_output_token_budget,
                    },
                },
                "generation_metadata": {"prompt_version": "km-document-profile-prompt-v1"},
            },
        }
        self.assertFalse(_profile_compatible(profile, snapshot))
        profile["profile_json"]["generation_metadata"]["prompt_version"] = PROFILE_PROMPT_VERSION
        self.assertTrue(_profile_compatible(profile, snapshot))

    def test_malformed_response_retries_once_then_accepts_valid_json(self):
        accepted_output = valid_output(self.reference)
        accepted_output["keywords"] = ["renewable energy", "not in source", "Renewable Energy"]
        responses = ["not-json", json.dumps(accepted_output)]
        post = Mock()

        def response(*_args, **_kwargs):
            item = Mock()
            item.raise_for_status.return_value = None
            item.json.return_value = {"message": {"content": responses.pop(0)}, "eval_count": 80}
            return item

        post.side_effect = response
        profiler = LocalDocumentProfiler(post=post, input_budget=8192, output_budget=2048)
        result = profiler.generate(self.passages)
        self.assertEqual(result.attempts, 2)
        self.assertEqual(result.output_tokens, 80)
        self.assertEqual(result.keyword_validation_statistics, {
            "generated_keywords": 3,
            "unmatched_keywords_discarded": 1,
            "duplicate_keywords_removed": 1,
            "valid_unique_keywords_retained": 1,
        })
        self.assertEqual(post.call_count, 2)
        for call in post.call_args_list:
            self.assertIs(call.kwargs["json"]["think"], False)
            self.assertEqual(call.kwargs["json"]["format"], "json")

    def test_generation_fails_after_exactly_two_invalid_attempts(self):
        post = Mock()
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"message": {"content": "{}"}}
        post.return_value = response
        profiler = LocalDocumentProfiler(post=post)
        with self.assertRaises(ProfileGenerationError):
            profiler.generate(self.passages)
        self.assertEqual(post.call_count, 2)

    def test_token_budget_includes_prompt_and_stops_before_request(self):
        post = Mock()
        profiler = LocalDocumentProfiler(post=post, input_budget=1, output_budget=1)
        with self.assertRaises(ProfileGenerationError):
            profiler.generate(self.passages)
        post.assert_not_called()


class CoverageAndReuseTests(unittest.TestCase):
    def test_full_and_partial_coverage_notifications_follow_analyzed_content(self):
        text = "alpha beta"
        candidate = PassageCandidate(
            "ref", 1, 0, len(text), text, hashlib.sha256(text.encode()).hexdigest(), {"chunks": []}
        )
        full_snapshot = DocumentSnapshot(
            "one.pdf", "a" * 64, "b" * 64, "v1", "pdf", True, 1,
            (IndexedPage(1, text, ()),), len(text),
        )
        generation = GenerationResult(
            valid_output("ref"), (candidate,), (), 100, 10, 1, 0.5, "local", "prompt-v1"
        )
        full = _coverage_metadata(
            full_snapshot, selected_pages=(1,), selection_policy="first_last_75_25",
            initial_passages=(candidate,), generation=generation,
        )
        self.assertEqual(full["status"], "FULL")
        self.assertEqual(full["coverage_percentage"], 100.0)

        large_snapshot = DocumentSnapshot(
            "large.pdf", "a" * 64, "b" * 64, "v1", "pdf", True, 82,
            tuple(IndexedPage(i, "x", ()) for i in range(1, 83)), 82,
        )
        partial = _coverage_metadata(
            large_snapshot, selected_pages=tuple(range(1, 16)) + tuple(range(78, 83)),
            selection_policy="first_last_75_25", initial_passages=(candidate,),
            generation=generation,
        )
        self.assertEqual(partial["status"], "PARTIAL")
        self.assertIn("Only 1 of 82 pages were analyzed", partial["notification"])
        self.assertEqual(partial["total_available_indexed_pages"], 82)

    def test_profile_reuse_requires_all_versions_and_evidence_integrity(self):
        snapshot = make_snapshot()
        passages, _, _ = build_passages(snapshot)
        candidate = passages[0]
        profile_json = {
            "coverage": {
                "profiling_policy_version": settings.knowledge_map_profiling_policy_version,
                "page_limit": settings.knowledge_map_page_limit,
                "passage_max_chars": settings.knowledge_map_passage_max_chars,
                "token_budget": {
                    "input_limit": settings.knowledge_map_input_token_budget,
                    "reserved_output": settings.knowledge_map_output_token_budget,
                },
            },
            "main_objective": {"evidence_refs": [candidate.passage_reference]},
            "generation_metadata": {"prompt_version": PROFILE_PROMPT_VERSION},
        }
        profile = {
            "profile_status": "Ready",
            "source_sha256": snapshot.source_sha256,
            "extraction_sha256": snapshot.extraction_sha256,
            "extraction_version": snapshot.extraction_version,
            "profile_schema_version": settings.knowledge_map_profile_schema_version,
            "profile_json": profile_json,
        }
        row = {
            "passage_reference": candidate.passage_reference,
            "source_text": candidate.source_text,
            "passage_sha256": candidate.passage_sha256,
            "start_offset": candidate.start_offset,
            "end_offset": candidate.end_offset,
            "physical_page": candidate.physical_page,
        }
        self.assertTrue(_profile_compatible(profile, snapshot))
        self.assertTrue(_passage_integrity(profile, [row], passages))
        self.assertFalse(_profile_compatible(profile, make_snapshot(text="changed source")))
        self.assertFalse(_passage_integrity(profile, [{**row, "source_text": "tampered"}], passages))

        with patch.object(settings, "knowledge_map_profiling_policy_version", "changed-policy"):
            self.assertFalse(_profile_compatible(profile, snapshot))

    def test_unchanged_profile_is_reused_without_llm_call(self):
        snapshot = make_snapshot()
        candidates, _, _ = build_passages(snapshot)
        candidate = candidates[0]
        profile_json = {
            "coverage": {
                "profiling_policy_version": settings.knowledge_map_profiling_policy_version,
                "page_limit": settings.knowledge_map_page_limit,
                "passage_max_chars": settings.knowledge_map_passage_max_chars,
                "token_budget": {
                    "input_limit": settings.knowledge_map_input_token_budget,
                    "reserved_output": settings.knowledge_map_output_token_budget,
                },
            },
            "main_objective": {"evidence_refs": [candidate.passage_reference]},
            "generation_metadata": {"prompt_version": PROFILE_PROMPT_VERSION},
        }
        current = {
            "profile_id": "profile-id",
            "profile_status": "Ready",
            "source_sha256": snapshot.source_sha256,
            "extraction_sha256": snapshot.extraction_sha256,
            "extraction_version": snapshot.extraction_version,
            "profile_schema_version": settings.knowledge_map_profile_schema_version,
            "profile_json": profile_json,
        }
        service = KnowledgeMapDocumentIntelligence(
            source_service=Mock(), profiler=Mock(), connection_factory=lambda: nullcontext(Mock())
        )
        service.source_service.load.return_value = snapshot
        service._read_current = Mock(return_value=current)
        service._is_reusable = Mock(return_value=True)
        service._refresh_reuse_locators = Mock(return_value=True)
        with patch.object(settings, "knowledge_map_enabled", True):
            result = service.profile_document("doc.txt")
        self.assertEqual(result.result, "reused")
        service.profiler.generate.assert_not_called()

    def test_disabled_feature_flag_blocks_profiling(self):
        service = KnowledgeMapDocumentIntelligence(source_service=Mock(), profiler=Mock())
        with patch.object(settings, "knowledge_map_enabled", False):
            with self.assertRaises(KnowledgeMapDisabled):
                service.profile_document("doc.txt")
        service.source_service.load.assert_not_called()

    def test_concurrent_document_change_discards_generated_result_before_writes(self):
        snapshot = make_snapshot()
        candidates, selected_pages, policy = build_passages(snapshot)
        generated = GenerationResult(
            valid_output(candidates[0].passage_reference), candidates, (), 100, 20, 1,
            0.2, "local-model", "prompt-v1",
        )
        changed = replace(snapshot, source_sha256="c" * 64)
        source_service = Mock()
        source_service.load.return_value = snapshot
        source_service.read.return_value = changed
        source_service.persistence_guard.return_value = nullcontext()
        profiler = Mock()
        profiler.generate.return_value = generated
        service = KnowledgeMapDocumentIntelligence(
            source_service=source_service,
            profiler=profiler,
            connection_factory=lambda: nullcontext(Mock()),
        )
        service._read_current = Mock(return_value=None)
        repository = Mock()
        with patch("app.knowledge_map.service.KnowledgeMapRepository", return_value=repository):
            with patch.object(settings, "knowledge_map_enabled", True):
                with self.assertRaises(ConcurrentDocumentChange):
                    service.profile_document("doc.txt")
        repository.insert_profile.assert_not_called()
        repository.insert_passage.assert_not_called()

    def test_profile_and_passage_write_failure_escapes_transaction_for_rollback(self):
        snapshot = make_snapshot()
        candidates, _, _ = build_passages(snapshot)
        generated = GenerationResult(
            valid_output(candidates[0].passage_reference), candidates, (), 100, 20, 1,
            0.2, "local-model", "prompt-v1",
        )

        class TransactionContext:
            def __init__(self):
                self.exception_type = None

            def __enter__(self):
                return Mock()

            def __exit__(self, exception_type, _value, _traceback):
                self.exception_type = exception_type
                return False

        transaction = TransactionContext()
        source_service = Mock()
        source_service.load.return_value = snapshot
        source_service.read.return_value = snapshot
        source_service.persistence_guard.return_value = nullcontext()
        profiler = Mock()
        profiler.generate.return_value = generated
        service = KnowledgeMapDocumentIntelligence(
            source_service=source_service,
            profiler=profiler,
            connection_factory=lambda: transaction,
        )
        service._read_current = Mock(return_value=None)
        repository = Mock()
        repository.get_current_profile.return_value = None
        repository.insert_passage.side_effect = RuntimeError("synthetic write failure")
        with patch("app.knowledge_map.service.KnowledgeMapRepository", return_value=repository):
            with patch.object(settings, "knowledge_map_enabled", True):
                with self.assertRaisesRegex(RuntimeError, "synthetic write failure"):
                    service.profile_document("doc.txt")
        self.assertIsNotNone(transaction.exception_type)
        repository.supersede_current_profiles.assert_called_once_with("doc.txt")
        repository.insert_profile.assert_called_once()


if __name__ == "__main__":
    unittest.main()
