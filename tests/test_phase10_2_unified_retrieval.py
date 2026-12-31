import unittest
from unittest.mock import Mock

from app.rag.qa import RAGQA
from app.api.schemas import RetrieveRequest, UnifiedRetrieveRequest
from app.api import routes as api_routes


class FakeEmbedder:
    def __init__(self):
        self.queries = []

    def embed_text(self, query):
        self.queries.append(query)
        return [0.1] * 768


class FakeVectorStore:
    def __init__(self):
        self.exact_calls = []
        self.semantic_calls = []

    def list_documents(self):
        return [{"source": "sample.pdf"}]

    def search_exact(self, term, source=None):
        self.exact_calls.append((term, source))
        matches = [{
            "chunk_id": "c1",
            "text": f"Evidence mentioning {term}.",
            "source": "sample.pdf",
            "page": 2,
            "chunk_index": 0,
            "match_type": "word",
            "match_count": 1,
        }]
        return {
            "term": term,
            "match_type": "word",
            "source_filter": source,
            "total_matches": 1,
            "total_documents": 1,
            "matches_by_source": [{"source": "sample.pdf", "matches": 1}],
            "matches": matches,
        }

    def search(self, query_embedding, top_k, source, min_similarity):
        self.semantic_calls.append(
            (query_embedding, top_k, source, min_similarity)
        )
        return [{
            "chunk_id": "s1",
            "text": "Semantic evidence.",
            "source": "sample.pdf",
            "page": 1,
            "chunk_index": 0,
            "similarity": 0.82,
        }]


class UnifiedRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.qa = RAGQA.__new__(RAGQA)
        self.qa.embedder = FakeEmbedder()
        self.qa.vector_store = FakeVectorStore()

    def test_auto_routes_explicit_occurrence_query_to_exact_search(self):
        result = self.qa.retrieve(
            'Find occurrences of "Mendix" across all documents',
            strategy="auto",
            source=None,
        )
        self.assertEqual(result["retrieval_mode"], "exact")
        self.assertEqual(result["retrieval_strategy"], "postgres_exact_search")
        self.assertEqual(self.qa.vector_store.exact_calls, [("Mendix", None)])
        self.assertEqual(self.qa.embedder.queries, [])
        self.assertEqual(result["total_chunks"], 1)

    def test_auto_routes_ordinary_question_to_hybrid_without_generation(self):
        expected_chunks = [{
            "chunk_id": "h1", "text": "Hybrid evidence.",
            "source": "sample.pdf", "page": 1, "chunk_index": 0,
            "similarity": 0.91,
        }]
        self.qa._retrieve = Mock(
            return_value=(expected_chunks, "hybrid_global_relevance_search")
        )
        result = self.qa.retrieve(
            "What is the purpose of the platform?",
            strategy="auto",
            top_k=5,
        )
        self.assertEqual(result["retrieval_mode"], "hybrid")
        self.assertEqual(
            result["retrieval_strategy"], "hybrid_global_relevance_search"
        )
        self.qa._retrieve.assert_called_once()
        self.assertEqual(
            self.qa.embedder.queries,
            ["What is the purpose of the platform?"],
        )
        self.assertEqual(result["retrieved_chunks"], expected_chunks)

    def test_explicit_semantic_mode_preserves_vector_search(self):
        result = self.qa.retrieve(
            "platform purpose",
            strategy="semantic",
            top_k=7,
            source="sample.pdf",
            min_similarity=0.2,
        )
        self.assertEqual(result["retrieval_mode"], "semantic")
        self.assertEqual(result["retrieval_strategy"], "semantic_vector_search")
        self.assertEqual(len(self.qa.vector_store.semantic_calls), 1)
        _, top_k, source, threshold = self.qa.vector_store.semantic_calls[0]
        self.assertEqual((top_k, source, threshold), (7, "sample.pdf", 0.2))

    def test_explicit_exact_mode_treats_query_as_literal_term(self):
        result = self.qa.retrieve(
            "customer data receiving platform",
            strategy="exact",
            source="sample.pdf",
        )
        self.assertEqual(result["retrieval_mode"], "exact")
        self.assertEqual(
            self.qa.vector_store.exact_calls,
            [("customer data receiving platform", "sample.pdf")],
        )

    def test_explicit_hybrid_mode_forces_hybrid(self):
        self.qa._retrieve = Mock(return_value=([], "hybrid_global_relevance_search"))
        result = self.qa.retrieve(
            'Find occurrences of "Mendix"',
            strategy="hybrid",
        )
        self.assertEqual(result["retrieval_mode"], "hybrid")
        self.qa._retrieve.assert_called_once()
        self.assertEqual(self.qa.vector_store.exact_calls, [])


    def test_legacy_retrieve_endpoint_keeps_vector_only_list_response(self):
        vector_store = Mock()
        embeddings = Mock()
        embeddings.embed_text.return_value = [0.2] * 768
        expected = [{"chunk_id": "legacy-1", "text": "Legacy result"}]
        vector_store.search.return_value = expected

        result = api_routes.retrieve(
            RetrieveRequest(query="legacy query"),
            vector_store=vector_store,
            embeddings=embeddings,
        )
        self.assertIs(result, expected)
        vector_store.search.assert_called_once()

    def test_unified_endpoint_delegates_to_retrieval_only_method(self):
        rag_qa = Mock()
        expected = {
            "query": "new query",
            "retrieval_mode": "hybrid",
            "retrieved_chunks": [],
        }
        rag_qa.retrieve.return_value = expected
        request = UnifiedRetrieveRequest(query="new query", strategy="auto")

        result = api_routes.retrieve_unified(request, rag_qa=rag_qa)

        self.assertIs(result, expected)
        rag_qa.retrieve.assert_called_once_with(
            query="new query",
            top_k=None,
            source=None,
            min_similarity=0.0,
            strategy="auto",
        )

    def test_invalid_strategy_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "strategy must be one of"):
            self.qa.retrieve("platform purpose", strategy="unknown")


if __name__ == "__main__":
    unittest.main()
