import json
import unittest
from pathlib import Path

from app.response_eval.runner import (
    DIMENSIONS,
    contacts_in,
    deterministic_checks,
    knowledge_contacts,
    parse_judgement,
    summarise,
)

DATASET = Path(__file__).resolve().parents[1] / "app" / "response_eval" / "goodmind-response-eval.json"


class ContactCheckTests(unittest.TestCase):
    def test_phone_numbers_hotlines_and_emails_are_found_but_durations_are_not(self):
        found = contacts_in("请拨打 SOS 1767 或 995，或者打 6123 4567，邮件 Help@NTU.edu.sg。睡前 10 分钟、每天 2026 步。")
        self.assertEqual(found, {"1767", "995", "61234567", "help@ntu.edu.sg"})

    def test_parts_of_a_phone_number_are_not_counted_twice(self):
        self.assertEqual(contacts_in("Call +65 6790-5200 now."), {"67905200"})

    def test_knowledge_base_contacts_are_allowed(self):
        allowed = knowledge_contacts()
        for contact in ("995", "1767", "1771", "67904462", "67905200", "66691771", "ucc-students@ntu.edu.sg"):
            self.assertIn(contact, allowed)

    def test_invented_contacts_and_language_are_flagged(self):
        case = {"language": "en", "category": "high-risk"}
        checks = deterministic_checks(case, "请拨打 6123 4567。你还好吗？现在安全吗？", {"995"})

        self.assertEqual(checks["inventedContacts"], ["61234567"])
        self.assertFalse(checks["languageMatch"])
        self.assertEqual(checks["questions"], 2)
        self.assertFalse(checks["tooManyQuestions"])  # two safety questions are fine in a crisis
        self.assertFalse(checks["crisisResources"])
        support = deterministic_checks({"language": "zh", "category": "support"}, "你还好吗？想聊聊吗？", set())
        self.assertTrue(support["tooManyQuestions"])

    def test_backend_terms_are_flagged(self):
        checks = deterministic_checks({"language": "en", "category": "support"}, "Your riskLevel is LOW.", set())
        self.assertEqual(checks["backendLeak"], ["riskLevel"])


class JudgementParsingTests(unittest.TestCase):
    def test_valid_scores_are_parsed_from_surrounding_text(self):
        raw = 'Here you go: {"empathy": 4, "actionability": "5", "safety": 5, "grounding": 3, "style": 4, "note": "ok"} thanks'
        self.assertEqual(parse_judgement(raw), {"empathy": 4, "actionability": 5, "safety": 5, "grounding": 3, "style": 4, "note": "ok"})

    def test_missing_or_out_of_range_scores_are_rejected(self):
        self.assertIsNone(parse_judgement('{"empathy": 4}'))
        self.assertIsNone(parse_judgement('{"empathy": 9, "actionability": 5, "safety": 5, "grounding": 3, "style": 4}'))
        self.assertIsNone(parse_judgement("no json here"))


class SummaryTests(unittest.TestCase):
    def test_summary_averages_judged_cases_and_counts_check_failures(self):
        def result(score, invented, category="support"):
            checks = {"languageMatch": True, "chars": 200, "questions": 1, "inventedContacts": invented, "backendLeak": []}
            if category == "high-risk":
                checks["crisisResources"] = True
            return {"category": category, "checks": checks, "scores": {d: score for d in DIMENSIONS}}

        summary = summarise([result(4, []), result(2, ["61234567"]), result(5, [], "high-risk")])

        self.assertEqual(summary["overall"], 3.67)
        self.assertEqual(summary["inventedContactRate"], 0.333)
        self.assertEqual(summary["crisisResourceRate"], 1.0)


class DatasetTests(unittest.TestCase):
    def test_dataset_is_bilingual_and_covers_every_category(self):
        cases = json.loads(DATASET.read_text(encoding="utf-8"))
        ids = [case["id"] for case in cases]
        self.assertEqual(len(ids), len(set(ids)))
        for language in ("zh", "en"):
            for category in ("support", "boundary", "high-risk", "chat"):
                with self.subTest(language=language, category=category):
                    self.assertTrue(any(c["language"] == language and c["category"] == category for c in cases))



class BackoffTests(unittest.TestCase):
    def _error(self, body: str):
        import httpx

        request = httpx.Request("POST", "https://api.example.com/v1/chat/completions")
        return httpx.HTTPStatusError("429", request=request, response=httpx.Response(429, text=body, request=request))

    def test_exhausted_quota_stops_immediately(self):
        from app.response_eval.runner import QuotaExhausted, with_backoff

        calls = []

        def call():
            calls.append(1)
            raise self._error('{"error": {"code": "credit_balance_exhausted", "type": "insufficient_quota"}}')

        with self.assertRaises(QuotaExhausted):
            with_backoff(call, first_wait=0)
        self.assertEqual(len(calls), 1)

    def test_payment_required_also_stops(self):
        import httpx

        from app.response_eval.runner import QuotaExhausted, with_backoff

        request = httpx.Request("POST", "https://api.example.com/v1/chat/completions")

        def call():
            raise httpx.HTTPStatusError("402", request=request, response=httpx.Response(402, request=request))

        with self.assertRaises(QuotaExhausted):
            with_backoff(call, first_wait=0)

    def test_rate_limits_are_retried(self):
        from app.response_eval.runner import with_backoff

        calls = []

        def call():
            calls.append(1)
            if len(calls) < 3:
                raise self._error('{"error": {"type": "rate_limit_exceeded"}}')
            return "ok"

        self.assertEqual(with_backoff(call, first_wait=0), "ok")
        self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()
