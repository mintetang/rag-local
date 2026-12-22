import unittest
from unittest.mock import Mock

from app.rag.query_router import classify_query, metadata_answer


class MatchingDocumentCountTests(unittest.TestCase):
    def setUp(self):
        self.store = Mock()
        self.store.list_documents.return_value = [
            {"source": "global-a.pdf", "chunks": 2},
            {"source": "global-b.pdf", "chunks": 1},
        ]

    def exact_result(self, sources):
        return {
            "matches_by_source": [
                {"source": source, "matches": matches}
                for source, matches in sources
            ],
            "total_documents": len(sources),
            "total_matches": sum(matches for _, matches in sources),
            "matches": [],
        }

    def test_counts_three_distinct_documents_not_chunks_or_occurrences(self):
        self.store.search_exact.return_value = self.exact_result([
            ("a.pdf", 4), ("b.pdf", 2), ("c.pdf", 1),
        ])
        result = metadata_answer(
            "How many documents contain Mendix?",
            "count_matching_documents", self.store,
        )
        self.assertIn("**3**", result["answer"])
        self.store.search_exact.assert_called_once_with(term="Mendix", source=None)
        self.store.count_documents.assert_not_called()

    def test_multiple_chunks_from_same_source_count_once(self):
        self.store.search_exact.return_value = self.exact_result([
            ("a.pdf", 8), ("b.pdf", 3),
        ])
        result = metadata_answer(
            "How many documents containing 'Mendix'?",
            "count_matching_documents", self.store,
        )
        self.assertIn("**2**", result["answer"])

    def test_zero_matches_do_not_fall_back_to_global_count(self):
        self.store.search_exact.return_value = self.exact_result([])
        result = metadata_answer(
            "How many documents mention Mendix?",
            "count_matching_documents", self.store,
        )
        self.assertIn("**0**", result["answer"])
        self.store.count_documents.assert_not_called()

    def test_global_count_preserves_existing_path(self):
        self.store.count_documents.return_value = 2
        result = metadata_answer(
            "How many documents are indexed?", "count_documents", self.store
        )
        self.assertEqual(
            result["answer"],
            "There are **2 document(s)** currently indexed.",
        )
        self.store.count_documents.assert_called_once_with()
        self.store.search_exact.assert_not_called()

    def test_exact_listing_classification_is_unchanged(self):
        self.assertEqual(classify_query("Which documents contain Mendix?"), "exact_search")

    def test_semantic_question_remains_on_knowledge_route(self):
        self.assertEqual(classify_query("What does Mendix do?"), "knowledge")

    def test_selected_source_is_passed_to_exact_search(self):
        self.store.search_exact.return_value = self.exact_result([("chosen.pdf", 2)])
        result = metadata_answer(
            "How many documents contain Mendix?",
            "count_matching_documents", self.store, source="chosen.pdf",
        )
        self.assertIn("**1**", result["answer"])
        self.store.search_exact.assert_called_once_with(term="Mendix", source="chosen.pdf")

    def test_selected_source_without_match_returns_zero(self):
        self.store.search_exact.return_value = self.exact_result([])
        result = metadata_answer(
            "How many documents contain Mendix?",
            "count_matching_documents", self.store, source="chosen.pdf",
        )
        self.assertIn("**0**", result["answer"])
        self.store.search_exact.assert_called_once_with(term="Mendix", source="chosen.pdf")

    def test_exact_search_errors_propagate(self):
        self.store.search_exact.side_effect = RuntimeError("search unavailable")
        with self.assertRaisesRegex(RuntimeError, "search unavailable"):
            metadata_answer(
                "How many documents contain Mendix?",
                "count_matching_documents", self.store,
            )
        self.store.count_documents.assert_not_called()


if __name__ == "__main__":
    unittest.main()
