"""search_faqs: ranking, the two questions that have two answers, and the two
entries written for staff."""

from tests.support import ServiceTestCase


class RankingTest(ServiceTestCase):
    def test_the_entry_that_answers_the_question_comes_first(self):
        cases = [
            ("how long is a mentor session", "F004"),
            ("how do I reschedule a session", "F017"),
            ("what is the refund policy", "F018"),
            ("can I pause the programme", "F011"),
            ("is there a sibling discount", "F015"),
            ("when are workshops held", "F009"),
            ("how do I contact my coach", "F006"),
            ("is there a winter break", "F016"),
            ("who can see my data", "F019"),
        ]
        for query, expected in cases:
            with self.subTest(query=query):
                data = self.ok("search_faqs", "P001", "parent", query=query)
                self.assertTrue(data["results"], f"nothing returned for {query!r}")
                self.assertEqual(data["results"][0]["faq_id"], expected)

    def test_a_stemmed_word_still_matches(self):
        # "pause" has to find the entry that says "paused".
        data = self.ok("search_faqs", "P001", "parent", query="pause")
        self.assertEqual(data["results"][0]["faq_id"], "F011")

    def test_a_question_nothing_covers_returns_nothing(self):
        data = self.ok("search_faqs", "P001", "parent", query="quantum chromodynamics")
        self.assertEqual(data["results"], [])


class SupersededAnswerTest(ServiceTestCase):
    def test_rescheduling_returns_the_current_terms_only(self):
        # F002 (2025-08-10) says 24 hours and 2 a month. F017 (2026-09-01)
        # says 12 hours and 3. Serving both would let a model pick either.
        data = self.ok("search_faqs", "P001", "parent", query="how do I reschedule a session")
        ids = [r["faq_id"] for r in data["results"]]
        self.assertIn("F017", ids)
        self.assertNotIn("F002", ids)
        top = data["results"][0]
        self.assertIn("12 hours", top["answer"])
        self.assertEqual(top["updated_at"], "2026-09-01")

    def test_refunds_return_the_current_terms_only(self):
        data = self.ok("search_faqs", "P001", "parent", query="refund policy")
        ids = [r["faq_id"] for r in data["results"]]
        self.assertIn("F018", ids)
        self.assertNotIn("F003", ids)
        self.assertIn("14 days", data["results"][0]["answer"])


class AudienceTest(ServiceTestCase):
    def test_staff_entries_are_hidden_from_families(self):
        for role, caller in (("parent", "P001"), ("teen", "ST001")):
            with self.subTest(role=role):
                for query in ("retention discount", "escalation SLA"):
                    data = self.ok("search_faqs", caller, role, query=query)
                    ids = [r["faq_id"] for r in data["results"]]
                    self.assertNotIn("F020", ids)
                    self.assertNotIn("F021", ids)

    def test_a_coach_can_read_the_staff_entries(self):
        data = self.ok("search_faqs", "C01", "coach", query="retention discount")
        self.assertEqual(data["results"][0]["faq_id"], "F020")
        data = self.ok("search_faqs", "C01", "coach", query="escalation SLA")
        self.assertEqual(data["results"][0]["faq_id"], "F021")

    def test_no_result_is_marked_internal_in_the_response(self):
        data = self.ok("search_faqs", "C01", "coach", query="discount")
        for result in data["results"]:
            self.assertEqual(set(result), {"faq_id", "question", "answer", "updated_at"})


class QueryValidationTest(ServiceTestCase):
    def test_query_is_required(self):
        self.refused("search_faqs", "P001", "parent", expect="invalid_request")
        self.refused("search_faqs", "P001", "parent", expect="invalid_request", query="   ")
        self.refused("search_faqs", "P001", "parent", expect="invalid_request", query=42)

    def test_query_of_only_stopwords_is_refused_rather_than_answered_with_everything(self):
        self.refused("search_faqs", "P001", "parent", expect="invalid_request", query="what is the")
