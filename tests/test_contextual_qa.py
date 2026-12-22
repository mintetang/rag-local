import sys
import types
import unittest
from unittest.mock import Mock, patch


if "psycopg" not in sys.modules:
    db_stub = types.ModuleType("app.db")
    db_stub.connect = Mock()
    db_stub.ensure_schema = Mock()
    sys.modules["app.db"] = db_stub

from app.rag.qa import RAGQA
from app.config import settings
from app.api.conversation_context import build_follow_up_context


class FakeEmbedder:
    def __init__(self):
        self.queries = []

    def embed_text(self, query):
        self.queries.append(query)
        return [0.1] * 768


class ContextualQATests(unittest.TestCase):
    def setUp(self):
        self.qa = RAGQA.__new__(RAGQA)
        self.qa.vector_store = Mock()
        self.qa.vector_store.list_documents.return_value = [
            {"source": "new-evidence.pdf"},
        ]
        self.qa.embedder = FakeEmbedder()
        self.qa.base_url = "http://local-ollama"
        self.qa.model = "test-model"
        self.qa._retrieve = Mock(return_value=(
            [{"source": "new-evidence.pdf", "page": 2,
              "chunk_index": 3, "text": "Retrieved supporting evidence.",
              "similarity": 0.9}],
            "hybrid_global_relevance_search",
        ))
        self.response = Mock()
        self.response.json.return_value = {"message": {"content": "Generated answer."}}
        self.qa_request = patch("app.rag.qa.requests.post", return_value=self.response)
        self.post = self.qa_request.start()
        self.addCleanup(self.qa_request.stop)

    def previous_context(self, category, answer="1. First point.\n2. Second point."):
        return {
            "category": category,
            "original_question": "previous user question",
            "history": [
                {"role": "user", "content": "Initial topic question."},
                {"role": "assistant", "content": answer,
                 "sources": [{"source": "prior-source.pdf", "page": 5}]},
            ],
        }

    def test_reported_sequence_targets_workflow_and_keeps_original_topic_in_retrieval(self):
        history = [
            {"role": "user", "content": "Mirle business drivers"},
            {"role": "assistant", "content": "1. AMHS\n2. OHT / EFEM", "sources": [{"source": "amhs.pdf"}]},
            {"role": "user", "content": "Compare Mendix Microflow, Workflow and AI Agent."},
            {"role": "assistant", "content": "1. Microflow\n2. Mendix Workflow\n3. AI Agent", "sources": [{"source": "mendix.pdf"}]},
            {"role": "user", "content": "Reorganize the previous answer in Traditional Chinese."},
            {"role": "assistant", "content": "1. Microflow\n2. Mendix Workflow\n3. AI Agent", "sources": [{"source": "mendix.pdf"}]},
        ]
        context = {
            "category": "clarify_previous_point",
            "original_question": "Explain the second point in detail.",
            "current_question": "Explain the second point in detail.",
            "history": history,
            "reference": {
                "initiating_question": history[2]["content"],
                "target_answer": {
                    "message_id": "mendix-reformulated-answer",
                    "content": history[-1]["content"],
                    "sources": history[-1]["sources"],
                },
                "ambiguous": False,
                "incomplete": False,
            },
        }
        result = self.qa.ask("Explain the second point in detail.", conversation_context=context)
        self.assertIn("Compare Mendix Microflow, Workflow and AI Agent.", self.qa.embedder.queries[0])
        self.assertIn("Mendix Workflow", self.qa.embedder.queries[0])
        self.assertEqual(result["sources"][0]["source"], "new-evidence.pdf")
        self.assertNotIn("amhs.pdf", str(result["sources"]))

    def test_second_point_supports_markdown_and_top_level_formats(self):
        cases = (
            ("1. First\n2. Second\n3. Third", "Second"),
            ("## 1. First\n## 2. Second\n## 3. Third", "Second"),
            ("**1.** First\n**2.** Mendix Workflow\n**3.** Third", "Mendix Workflow"),
            ("**1. First**\n**2. Mendix Workflow**\n**3. Third**", "Mendix Workflow"),
            ("- First\n- Second\n  - Nested unrelated\n- Third", "Second"),
            ("1. First\n  2. Nested unrelated\n3. Third", None),
        )
        for answer, expected in cases:
            with self.subTest(answer=answer):
                self.assertEqual(RAGQA._second_point(answer), expected)

    def test_follow_up_shortening_targets_newly_persisted_workflow_answer(self):
        history = [
            {"role": "user", "content": "Compare Microflow, Workflow and AI Agent."},
            {"role": "assistant", "content": "1. Microflow\n2. Workflow\n3. AI Agent"},
            {"role": "user", "content": "Reorganize in Traditional Chinese."},
            {"role": "assistant", "content": "1. Microflow\n2. Workflow\n3. AI Agent"},
            {"role": "user", "content": "Explain the second point in detail."},
            {"role": "assistant", "content": "Workflow explanation generated from new evidence.",
             "sources": [{"source": "workflow.pdf", "page": 3}]},
        ]
        context = build_follow_up_context("knowledge", "Please shorten the explanation.", history)
        result = self.qa.ask("Please shorten the explanation.", conversation_context=context)
        prompt = self.post.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertIn("Workflow explanation generated from new evidence.", prompt)
        self.assertEqual(result["sources"], [{"source": "workflow.pdf", "page": 3}])
        self.qa._retrieve.assert_not_called()

    def test_nested_numbered_reference_is_not_selected(self):
        answer = "1. First\n   1. Nested first\n   2. Nested second\n3. Third"
        self.assertIsNone(RAGQA._second_point(answer))

    def test_ctx01_reformulates_previous_answer_and_preserves_sources(self):
        question = "可以用繁體中文重新整理一次嗎？"
        result = self.qa.ask(
            question, conversation_context=self.previous_context("reformulate_previous_answer")
        )
        self.assertEqual(result["question"], question)
        self.assertEqual(result["sources"], [{"source": "prior-source.pdf", "page": 5}])
        self.assertEqual(result["answer"], "Generated answer.")
        self.qa._retrieve.assert_not_called()
        self.assertEqual(self.qa.embedder.queries, [])
        prompt = self.post.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertIn("1. First point.", prompt)
        self.assertIn(question, prompt)
        self.assertIn("Traditional Chinese", prompt)
        payload = self.post.call_args.kwargs["json"]
        self.assertIs(payload["think"], False)
        self.assertNotIn("think", payload["options"])
        self.assertIs(payload["stream"], False)
        self.assertEqual(payload["options"]["temperature"], settings.temperature)

    def test_ctx02_shortens_previous_answer_without_retrieval(self):
        question = "可以再簡短一點嗎？"
        result = self.qa.ask(
            question, conversation_context=self.previous_context("shorten_previous_answer")
        )
        self.assertEqual(result["question"], question)
        self.assertEqual(result["sources"][0]["source"], "prior-source.pdf")
        self.assertIn("Shorten", self.post.call_args.kwargs["json"]["messages"][1]["content"])
        self.qa._retrieve.assert_not_called()

    def test_ctx03_clarifies_second_point_with_new_evidence_only(self):
        question = "可以詳細解釋第二點嗎？"
        result = self.qa.ask(
            question,
            source="new-evidence.pdf",
            conversation_context=self.previous_context("clarify_previous_point"),
        )
        retrieval_query = self.qa.embedder.queries[0]
        self.assertIn("Second point.", retrieval_query)
        self.assertIn(question, retrieval_query)
        self.assertEqual(result["question"], question)
        self.assertEqual(result["sources"], [{
            "source": "new-evidence.pdf", "page": 2, "chunk_index": 3,
        }])
        self.qa._retrieve.assert_called_once()
        self.assertEqual(self.qa._retrieve.call_args.args[0], retrieval_query)
        self.assertEqual(self.qa._retrieve.call_args.args[3], "new-evidence.pdf")
        prompt = self.post.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertIn(question, prompt)
        self.assertIn("Retrieved supporting evidence.", prompt)

    def test_ctx03_requests_clarification_if_second_point_is_missing(self):
        result = self.qa.ask(
            "可以詳細解釋第二點嗎？",
            conversation_context=self.previous_context(
                "clarify_previous_point", "A paragraph without a listed point."
            ),
        )
        self.assertEqual(result["grounding_status"], "needs_clarification")
        self.assertEqual(result["sources"], [])
        self.qa._retrieve.assert_not_called()
        self.post.assert_not_called()

    def test_ctx04_independent_question_uses_normal_retrieval(self):
        question = "What is Siemens Teamcenter?"
        result = self.qa.ask(
            question,
            conversation_context=self.previous_context("independent_question"),
        )
        self.assertEqual(result["question"], question)
        self.assertEqual(self.qa.embedder.queries, [question])
        self.qa._retrieve.assert_called_once()
        prompt = self.post.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertNotIn("Initial topic question.", prompt)
        payload = self.post.call_args.kwargs["json"]
        self.assertIs(payload["think"], False)
        self.assertNotIn("think", payload["options"])
        self.assertIs(payload["stream"], False)
        self.assertEqual(payload["options"]["temperature"], settings.temperature)
        self.assertIn("Retrieved supporting evidence.", prompt)
        self.assertEqual(result["answer"], "Generated answer.")
        self.assertEqual(result["sources"][0]["source"], "new-evidence.pdf")

    def test_ctx05_continuation_retrieves_with_previous_topic_separately(self):
        question = "Tell me more about its deployment implications."
        result = self.qa.ask(
            question,
            conversation_context=self.previous_context("continue_topic_with_evidence"),
        )
        retrieval_query = self.qa.embedder.queries[0]
        self.assertIn("Initial topic question.", retrieval_query)
        self.assertIn(question, retrieval_query)
        self.assertEqual(result["question"], question)
        self.assertEqual(result["sources"][0]["source"], "new-evidence.pdf")
        self.assertEqual(self.qa._retrieve.call_args.args[0], retrieval_query)

    def test_context_transform_without_history_does_not_invent_sources(self):
        result = self.qa.ask(
            "Make it shorter?",
            conversation_context={"category": "shorten_previous_answer", "history": []},
        )
        self.assertEqual(result["sources"], [])
        self.assertEqual(result["grounding_status"], "no_evidence")
        self.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
