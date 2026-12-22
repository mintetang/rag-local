import json
import unittest
from datetime import datetime, timezone, timedelta
from uuid import UUID

from app.api.conversation_context import (
    build_follow_up_context,
    classify_follow_up,
    load_bounded_history,
    select_bounded_history,
)
from app.config import settings


CONVERSATION_A = UUID("00000000-0000-0000-0000-000000000001")
CONVERSATION_B = UUID("00000000-0000-0000-0000-000000000002")
STAMP = datetime(2026, 12, 22, tzinfo=timezone.utc)


def row(message_id, role, content, sources=None, conversation_id=CONVERSATION_A):
    return (message_id, role, content, sources or [], STAMP)


class FakeCursor:
    def __init__(self, rows_by_conversation):
        self.rows_by_conversation = rows_by_conversation
        self.query = ""
        self.params = None
        self.result = []

    def execute(self, query, params):
        self.query = query
        self.params = params
        conversation_id, limit = params
        self.result = self.rows_by_conversation.get(conversation_id, [])[:limit]

    def fetchall(self):
        return self.result


class ConversationContextTests(unittest.TestCase):
    def test_context_reference_pairs_latest_answer_with_initiating_question(self):
        start = STAMP
        history = [
            {"id": "old-u", "role": "user", "content": "Mirle business drivers", "created_at": (start).isoformat()},
            {"id": "old-a", "role": "assistant", "content": "1. AMHS\n2. OHT / EFEM", "sources": [{"source": "amhs.pdf"}], "created_at": (start + timedelta(seconds=1)).isoformat()},
            {"id": "m-u", "role": "user", "content": "Compare Mendix Microflow, Workflow and AI Agent.", "created_at": (start + timedelta(seconds=2)).isoformat()},
            {"id": "m-a", "role": "assistant", "content": "1. Microflow\n2. Mendix Workflow\n3. AI Agent", "sources": [{"source": "mendix.pdf"}], "created_at": (start + timedelta(seconds=3)).isoformat()},
            {"id": "reform-u", "role": "user", "content": "Reorganize the answer in Traditional Chinese.", "created_at": (start + timedelta(seconds=4)).isoformat()},
            {"id": "reform-a", "role": "assistant", "content": "1. Microflow\n2. Mendix Workflow\n3. AI Agent", "sources": [{"source": "mendix.pdf"}], "created_at": (start + timedelta(seconds=5)).isoformat()},
        ]
        context = build_follow_up_context(
            "knowledge", "Explain the second point in detail.", history
        )
        reference = context["reference"]
        self.assertEqual(reference["initiating_question"], "Compare Mendix Microflow, Workflow and AI Agent.")
        self.assertEqual(reference["target_answer"]["message_id"], "reform-a")
        self.assertEqual(reference["target_answer"]["sources"], [{"source": "mendix.pdf"}])
        self.assertEqual(context["category"], "clarify_previous_point")

    def test_incomplete_latest_turn_does_not_fall_back_to_older_answer(self):
        history = [
            {"role": "user", "content": "Older question."},
            {"role": "assistant", "content": "Older answer."},
            {"role": "user", "content": "Newer unanswered request."},
        ]
        context = build_follow_up_context("knowledge", "Explain the second point.", history)
        self.assertEqual(context["category"], "needs_clarification")
        self.assertTrue(context["reference"]["incomplete"])

    def test_equal_timestamp_turn_order_is_ambiguous(self):
        stamp = STAMP.isoformat()
        history = [
            {"role": "user", "content": "Question.", "created_at": stamp},
            {"role": "assistant", "content": "1. A\n2. B", "created_at": stamp},
        ]
        context = build_follow_up_context("knowledge", "Explain the second point.", history)
        self.assertEqual(context["category"], "needs_clarification")
        self.assertTrue(context["reference"]["ambiguous"])

    def test_config_defaults_bound_messages_and_serialized_size(self):
        self.assertEqual(settings.conversation_history_max_messages, 12)
        self.assertEqual(settings.conversation_history_max_chars, 12000)

    def test_query_is_scoped_to_conversation_and_returns_chronological_history(self):
        cursor = FakeCursor({
            CONVERSATION_A: [
                row("m3", "assistant", "answer", [{"source": "a.pdf", "page": 2}]),
                row("m2", "user", "second question"),
                row("m1", "user", "first question"),
            ],
            CONVERSATION_B: [row("other", "user", "must stay isolated", conversation_id=CONVERSATION_B)],
        })
        history = load_bounded_history(cursor, "rag_local", CONVERSATION_A, 10, 2000)
        self.assertIn("WHERE conversation_id = %s", cursor.query)
        self.assertEqual(cursor.params, (CONVERSATION_A, 10))
        self.assertEqual([message["id"] for message in history], ["m1", "m2", "m3"])
        self.assertEqual(history[-1]["sources"], [{"source": "a.pdf", "page": 2}])
        self.assertNotIn("must stay isolated", json.dumps(history))

    def test_message_count_limit_keeps_newest_messages(self):
        rows = [row(f"m{i}", "user", f"message {i}") for i in range(8, 0, -1)]
        history = select_bounded_history(rows, max_messages=3, max_chars=2000)
        self.assertEqual([message["id"] for message in history], ["m6", "m7", "m8"])

    def test_serialized_context_size_limit_is_respected(self):
        rows = [row(f"m{i}", "user", "text " * 20) for i in range(5, 0, -1)]
        history = select_bounded_history(rows, max_messages=5, max_chars=180)
        serialized = json.dumps(history, ensure_ascii=False, separators=(",", ":"))
        self.assertLessEqual(len(serialized), 180)

    def test_oversized_message_is_safely_content_truncated_and_sources_preserved(self):
        source_data = [{"source": "evidence.pdf", "page": 4}]
        history = select_bounded_history(
            [row("m1", "assistant", "x" * 1000, source_data)],
            max_messages=1,
            max_chars=160,
        )
        self.assertEqual(len(history), 1)
        self.assertLess(len(history[0]["content"]), 1000)
        self.assertEqual(history[0]["sources"], source_data)
        self.assertLessEqual(
            len(json.dumps(history, ensure_ascii=False, separators=(",", ":"))), 160
        )

    def test_unfit_metadata_and_empty_history_are_safe(self):
        too_large = row("m1", "assistant", "answer", [{"source": "s" * 500}])
        self.assertEqual(select_bounded_history([too_large], 2, 80), [])
        self.assertEqual(select_bounded_history([], 2, 80), [])
        self.assertEqual(select_bounded_history([row("m1", "user", "x")], 0, 80), [])

    def test_reformulation_shortening_and_point_clarification(self):
        history = [
            {"role": "user", "content": "Compare three concepts."},
            {"role": "assistant", "content": "1. First point. 2. Second point."},
        ]
        cases = (
            ("可以用繁體中文重新整理一次嗎？", "reformulate_previous_answer"),
            ("可以再簡短一點嗎？", "shorten_previous_answer"),
            ("可以詳細解釋第二點嗎？", "clarify_previous_point"),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                result = classify_follow_up(question, history)
                self.assertEqual(result["category"], expected)
                self.assertEqual(result["original_question"], question)
                self.assertEqual(result["history"], history)

    def test_independent_question_is_not_linked_to_previous_topic(self):
        history = [{"role": "assistant", "content": "Mendix uses workflows."}]
        result = classify_follow_up("What is Siemens Teamcenter?", history)
        self.assertEqual(result["category"], "independent_question")
        self.assertEqual(result["original_question"], "What is Siemens Teamcenter?")

    def test_ambiguous_reference_uses_history_or_requests_clarification(self):
        question = "Can you explain that?"
        with_history = classify_follow_up(
            question, [{"role": "user", "content": "Previous question."},
                       {"role": "assistant", "content": "Previous answer."}]
        )
        without_history = classify_follow_up(question, [])
        self.assertEqual(with_history["category"], "continue_topic_with_evidence")
        self.assertEqual(without_history["category"], "needs_clarification")

    def test_empty_assistant_history_is_not_context(self):
        result = classify_follow_up(
            "Can you make it shorter?", [{"role": "assistant", "content": "  "}]
        )
        self.assertEqual(result["category"], "needs_clarification")
        self.assertEqual(result["history"], [])

    def test_deterministic_intents_bypass_follow_up_classification(self):
        for intent in (
            "count_documents",
            "count_matching_documents",
            "exact_search",
        ):
            with self.subTest(intent=intent):
                self.assertIsNone(
                    build_follow_up_context(
                        intent,
                        "Can you make it shorter?",
                        [{"role": "assistant", "content": "Prior answer."}],
                    )
                )

    def test_knowledge_intent_preserves_original_question_in_context(self):
        question = "Can you make it shorter?"
        context = build_follow_up_context(
            "knowledge", question,
            [{"role": "user", "content": "Prior question."},
             {"role": "assistant", "content": "Prior answer."}],
        )
        self.assertEqual(context["category"], "shorten_previous_answer")
        self.assertEqual(context["original_question"], question)


if __name__ == "__main__":
    unittest.main()
