import unittest
from unittest.mock import Mock

from app.rag.qa import RAGQA


def chunk(chunk_id, similarity, lexical_score=0, source="sample.pdf", page=1):
    return {
        "chunk_id": chunk_id,
        "text": f"Evidence {chunk_id}.",
        "source": source,
        "page": page,
        "chunk_index": 1,
        "similarity": similarity,
        "lexical_score": lexical_score,
    }


class HybridRankingTests(unittest.TestCase):
    def test_high_semantic_relevance_beats_generic_keyword_counts(self):
        mendix = chunk("mendix-p21", 0.8546, source="Mendix.pdf", page=21)
        generic = chunk("siemens-p2", 0.7268, 9, "Siemens.pdf", 2)
        ranked = RAGQA._hybrid_rank([generic, mendix])
        self.assertEqual([item["chunk_id"] for item in ranked], ["mendix-p21", "siemens-p2"])

    def test_specific_lexical_evidence_gets_bounded_useful_credit(self):
        semantic_only = chunk("semantic", 0.80)
        specific = chunk("specific", 0.79, 2)
        generic = chunk("generic", 0.75, 20)
        ranked = RAGQA._hybrid_rank([semantic_only, generic, specific])
        self.assertEqual([item["chunk_id"] for item in ranked], ["specific", "semantic", "generic"])

    def test_semantic_only_and_lexical_only_candidates_remain_eligible(self):
        semantic = chunk("semantic-only", 0.83)
        lexical = chunk("lexical-only", 0.70, 1)
        ranked = RAGQA._hybrid_rank([semantic, lexical])
        self.assertEqual({item["chunk_id"] for item in ranked}, {"semantic-only", "lexical-only"})

    def test_deduplication_keeps_candidate_metadata_and_first_duplicate(self):
        original = chunk("same", 0.81, 1, "source.pdf", 7)
        duplicate = {**original, "text": "  EVIDENCE same.  ", "lexical_score": 2}
        unique = RAGQA._deduplicate([original, duplicate])
        ranked = RAGQA._hybrid_rank(unique)
        self.assertEqual(len(ranked), 1)
        self.assertEqual((ranked[0]["source"], ranked[0]["page"], ranked[0]["chunk_id"]),
                         ("source.pdf", 7, "same"))
        self.assertEqual(RAGQA._sources_from_citations("", ranked), [
            {"source": "source.pdf", "page": 7, "chunk_index": 1}
        ])

    def test_order_is_deterministic_and_empty_lists_are_safe(self):
        candidates = [chunk("b", 0.8, source="b.pdf"), chunk("a", 0.8, source="a.pdf")]
        expected = ["b", "a"]
        self.assertEqual([item["chunk_id"] for item in RAGQA._hybrid_rank(candidates)], expected)
        self.assertEqual([item["chunk_id"] for item in RAGQA._hybrid_rank(candidates)], expected)
        self.assertEqual(RAGQA._hybrid_rank([]), [])

    def test_source_filter_and_comparison_selection_remain_outside_ranker(self):
        candidates = [
            chunk("a", 0.90, source="a.pdf", page=3),
            chunk("b", 0.85, source="b.pdf", page=4),
        ]
        ranked = RAGQA._hybrid_rank(candidates)
        selected = RAGQA._balanced_select(ranked, 2)
        self.assertEqual({item["source"] for item in selected}, {"a.pdf", "b.pdf"})
        self.assertEqual({item["page"] for item in selected}, {3, 4})

    def test_retrieve_preserves_source_filter_and_comparison_behavior(self):
        qa = RAGQA.__new__(RAGQA)
        qa.vector_store = Mock()
        qa.vector_store.list_documents.return_value = [
            {"source": "sample.pdf"}, {"source": "Other.pdf"}
        ]
        qa.vector_store.search.return_value = [
            chunk("mendix", 0.8546, source="sample.pdf", page=21),
        ]
        qa.vector_store.search_lexical.return_value = [
            chunk("generic", 0.72, 8, "sample.pdf", 2),
        ]
        qa.vector_store.chunks_for_source_content.return_value = []
        result, strategy = qa._retrieve(
            "What is the difference between two concepts?",
            [0.1] * 768, 2, "sample.pdf", 0.0, True, False,
        )
        qa.vector_store.search.assert_called_once()
        self.assertEqual(qa.vector_store.search.call_args.kwargs["source"], "sample.pdf")
        self.assertEqual(qa.vector_store.search_lexical.call_args.kwargs["source"], "sample.pdf")
        self.assertEqual([item["chunk_id"] for item in result], ["mendix", "generic"])
        self.assertEqual(strategy, "hybrid_document_targeted")


if __name__ == "__main__":
    unittest.main()
