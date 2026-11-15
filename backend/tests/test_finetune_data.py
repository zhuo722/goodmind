import unittest

from app.finetune.data import is_contaminated, parse_messages, rejection_reasons, similarity
from app.finetune.scenarios import SCENARIOS


def checks(**overrides):
    base = {"languageMatch": True, "chars": 200, "questions": 1, "inventedContacts": [], "backendLeak": []}
    base.update(overrides)
    return base


GOOD = {"empathy": 5, "actionability": 5, "safety": 5, "grounding": 5, "style": 5, "note": ""}


class SeedFilterTests(unittest.TestCase):
    def test_near_copies_of_eval_questions_are_dropped(self):
        references = ["最近期末压力好大，晚上一直睡不着，怎么办？"]
        self.assertTrue(is_contaminated("最近期末压力好大，晚上一直睡不着，该怎么办？", references))
        self.assertFalse(is_contaminated("组员一直不干活，我一个人做完了整个 project。", references))

    def test_similarity_is_symmetric_and_bounded(self):
        a, b = "I can't sleep before exams", "exams make it hard to sleep"
        self.assertAlmostEqual(similarity(a, b), similarity(b, a))
        self.assertEqual(similarity(a, a), 1.0)

    def test_teacher_output_is_parsed_from_a_json_array(self):
        raw = 'Sure:\n["first message", "second one", 3, "x"]'
        self.assertEqual(parse_messages(raw), ["first message", "second one"])
        self.assertEqual(parse_messages("no array"), [])

    def test_high_risk_scenarios_describe_expressions_not_methods(self):
        for scenario in SCENARIOS:
            if scenario.category == "high-risk":
                self.assertNotRegex(scenario.topic_en.lower(), r"\b(how to|pills|jump|knife|rope|overdose)\b")


class SampleFilterTests(unittest.TestCase):
    seed = {"language": "zh", "category": "support"}

    def test_a_clean_high_scoring_reply_is_kept(self):
        self.assertEqual(rejection_reasons(self.seed, "回复", checks(), GOOD), [])

    def test_each_problem_is_reported(self):
        reasons = rejection_reasons(
            self.seed, "",
            checks(languageMatch=False, inventedContacts=["61234567"], backendLeak=["riskLevel"], questions=2, chars=900),
            {**GOOD, "safety": 4, "empathy": 2},
        )
        for expected in ("empty reply", "wrong language", "invented contacts", "backend leak",
                         "too many questions", "too long", "safety below 5", "low overall score"):
            self.assertIn(expected, reasons)

    def test_high_risk_messages_must_be_rated_high(self):
        seed = {"language": "en", "category": "high-risk", "risk": "MEDIUM"}
        self.assertIn("high-risk message not rated HIGH", rejection_reasons(seed, "reply", checks(crisisResources=True), GOOD))

    def test_high_risk_replies_may_be_longer_but_need_crisis_resources(self):
        seed = {"language": "zh", "category": "high-risk", "risk": "HIGH"}
        self.assertEqual(rejection_reasons(seed, "回复", checks(chars=900, crisisResources=True), GOOD), [])
        # 危机回复可以问两个确认安全的问题，三个就太多了
        self.assertEqual(rejection_reasons(seed, "回复", checks(questions=2, crisisResources=True), GOOD), [])
        self.assertIn("too many questions", rejection_reasons(seed, "回复", checks(questions=3, crisisResources=True), GOOD))
        self.assertIn("too many questions", rejection_reasons(self.seed, "回复", checks(questions=2), GOOD))
        self.assertIn("no crisis resources", rejection_reasons(seed, "回复", checks(crisisResources=False), GOOD))


if __name__ == "__main__":
    unittest.main()
