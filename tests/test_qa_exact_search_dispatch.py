import sys
import types
import unittest
from unittest.mock import Mock


# The QA module imports the PostgreSQL adapter at module load time. Provide a
# harmless import stub so these tests remain isolated from database packages.
if "psycopg" not in sys.modules:
    db_stub = types.ModuleType("app.db")
    db_stub.connect = Mock()
    db_stub.ensure_schema = Mock()
    sys.modules["app.db"] = db_stub

from app.rag.qa import RAGQA


class QASearchDispatchTests(unittest.TestCase):
    def setUp(self):
        self.qa = RAGQA.__new__(RAGQA)
        self.qa.vector_store = Mock()
        self.qa.vector_store.list_documents.return_value = []
        self.qa.embedder = Mock()
        self.qa._retrieve = Mock(return_value=([], "hybrid_global_relevance_search"))

    def test_quoted_queries_call_exact_search_and_skip_hybrid(self):
        cases = (
            ('"Mendix"', "Mendix"),
            ("'Mendix'", "Mendix"),
            ('"SAP Quality Management"', "SAP Quality Management"),
        )
        for question, term in cases:
            with self.subTest(question=question):
                self.qa.vector_store.search_exact.reset_mock()
                self.qa.vector_store.search_exact.return_value = {
                    "term": term,
                    "match_type": "phrase" if " " in term else "word",
                    "matches_by_source": [{"source": "one.pdf", "matches": 2}],
                    "total_matches": 2,
                    "total_documents": 1,
                    "matches": [{
                        "source": "one.pdf", "page": 1, "chunk_index": 0,
                        "text": term, "match_count": 2,
                    }],
                }
                result = self.qa.ask(question)
                self.qa.vector_store.search_exact.assert_called_once_with(term=term, source=None)
                self.qa._retrieve.assert_not_called()
                self.assertEqual(result["retrieval_strategy"], "postgres_exact_search")
                self.assertEqual(result["sources"][0]["source"], "one.pdf")
                self.qa._retrieve.reset_mock()

    def test_natural_language_exact_query_still_uses_exact_search(self):
        self.qa.vector_store.search_exact.return_value = {
            "term": "Mendix", "match_type": "word",
            "matches_by_source": [], "total_matches": 0,
            "total_documents": 0, "matches": [],
        }
        result = self.qa.ask("Find documents mentioning Mendix.")
        self.qa.vector_store.search_exact.assert_called_once_with(term="Mendix", source=None)
        self.qa._retrieve.assert_not_called()
        self.assertIn("No exact", result["answer"])
        self.assertEqual(result["sources"], [])

    def test_zero_match_quoted_query_returns_no_semantic_sources(self):
        self.qa.vector_store.search_exact.return_value = {
            "term": "Mendix", "match_type": "word",
            "matches_by_source": [], "total_matches": 0,
            "total_documents": 0, "matches": [],
        }
        result = self.qa.ask('"Mendix"')
        self.assertIn("No exact", result["answer"])
        self.assertEqual(result["sources"], [])
        self.qa._retrieve.assert_not_called()

    def test_count_and_semantic_intents_are_not_exact_dispatched(self):
        # The API handles both count intents before calling RAGQA.ask(); within
        # QA, ordinary semantic questions continue through hybrid retrieval.
        self.qa._retrieve.return_value = ([], "hybrid_global_relevance_search")
        result = self.qa.ask("What does Mendix do?")
        self.assertEqual(result["retrieval_strategy"], "hybrid_global_relevance_search")
        self.qa.vector_store.search_exact.assert_not_called()
        self.qa._retrieve.assert_called_once()


if __name__ == "__main__":
    unittest.main()
