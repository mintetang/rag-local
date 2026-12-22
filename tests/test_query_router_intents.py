import unittest

from app.rag.query_router import (
    classify_query,
    extract_exact_search_term,
)


class QueryRouterIntentTests(unittest.TestCase):
    def test_global_document_counts_remain_global(self):
        for question in (
            "How many documents are in the knowledge base?",
            "How many documents are indexed?",
        ):
            with self.subTest(question=question):
                self.assertEqual(classify_query(question), "count_documents")

    def test_keyword_qualified_counts_get_distinct_intent_and_term(self):
        cases = (
            "How many documents contain Mendix?",
            "How many documents containing Mendix?",
            "How many documents mention Mendix?",
            "How many documents mentioning Mendix?",
            "Count the documents that include Mendix.",
            "How many documents contain 'Mendix'?",
            'How many documents mention "Mendix"?',
            "How many documents containing the phrase 'low code'?",
        )
        expected_terms = ("Mendix",) * 7 + ("low code",)
        for question, term in zip(cases, expected_terms):
            with self.subTest(question=question):
                self.assertEqual(classify_query(question), "count_matching_documents")
                self.assertEqual(extract_exact_search_term(question), term)

    def test_exact_search_listing_is_not_count(self):
        cases = (
            "Which documents contain Mendix?",
            "Find documents mentioning Mendix.",
            "Are there any documents containing Mendix?",
            "Are there documents mentioning Mendix?",
            "Are there any documents containing 'Mendix'?",
            'Find documents mentioning "Mendix"!',
        )
        for question in cases:
            with self.subTest(question=question):
                self.assertEqual(classify_query(question), "exact_search")
                self.assertEqual(extract_exact_search_term(question), "Mendix")

    def test_semantic_questions_remain_knowledge(self):
        cases = (
            "What does Mendix do?",
            "Explain how Mendix is used in low-code development.",
            "What are the benefits of Mendix?",
        )
        for question in cases:
            with self.subTest(question=question):
                self.assertEqual(classify_query(question), "knowledge")

    def test_non_count_document_question_is_not_matching_count(self):
        for question in (
            "Do documents contain Mendix?",
            "Tell me about documents mentioning Mendix.",
        ):
            with self.subTest(question=question):
                self.assertNotEqual(classify_query(question), "count_matching_documents")

    def test_quoted_terms_route_to_exact_search(self):
        cases = (
            ('"Mendix"', "Mendix"),
            ("'Mendix'", "Mendix"),
            ('"SAP Quality Management"', "SAP Quality Management"),
            ("'low-code development'", "low-code development"),
            ('Find documents containing "Mendix"', "Mendix"),
            ('Find "Mendix" in my documents', "Mendix"),
            ('How many documents contain "Mendix"?', "Mendix"),
        )
        for question, term in cases:
            with self.subTest(question=question):
                expected_intent = (
                    "count_matching_documents"
                    if question.lower().startswith("how many")
                    else "exact_search"
                )
                self.assertEqual(classify_query(question), expected_intent)
                self.assertEqual(extract_exact_search_term(question), term)

    def test_malformed_or_empty_quotes_do_not_create_explicit_search(self):
        for question in ('"Mendix', "'Mendix", 'Mendix"', '""', "''", "'   '"):
            with self.subTest(question=question):
                self.assertNotEqual(classify_query(question), "exact_search")
                self.assertIsNone(extract_exact_search_term(question))

    def test_multiple_quoted_terms_use_first_nonempty_phrase(self):
        self.assertEqual(classify_query('"" then "Mendix" and "SAP"'), "exact_search")
        self.assertEqual(extract_exact_search_term('"" then "Mendix" and "SAP"'), "Mendix")

    def test_quoted_global_count_remains_global(self):
        self.assertEqual(classify_query('How many documents are indexed for "Mendix"?'), "count_documents")


if __name__ == "__main__":
    unittest.main()
