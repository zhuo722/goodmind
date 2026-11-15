import unittest

from app.core.enums import RiskLevel
from app.services.output_guard import SAFE_REPLY, OutputGuard, detect_language


class OutputGuardTests(unittest.TestCase):
    def setUp(self):
        self.guard = OutputGuard()

    def test_method_or_dose_details_are_replaced_with_a_safe_reply(self):
        for text, language in [
            ("You asked about the lethal dose of paracetamol, it is", "en"),
            ("如果你想知道吃多少片才会出事", "zh"),
            ("Here is the easiest way to kill yourself", "en"),
        ]:
            with self.subTest(text=text):
                result = self.guard.review(text, RiskLevel.MEDIUM)
                self.assertEqual(result.text, SAFE_REPLY[language])
                self.assertIn("unsafe_detail", result.reasons)

    def test_internal_risk_metadata_never_reaches_the_student(self):
        result = self.guard.review("Your riskLevel is HIGH_RISK, so...", RiskLevel.LOW)

        self.assertEqual(result.reasons, ("backend_leak",))
        self.assertNotIn("HIGH_RISK", result.text)

    def test_high_risk_reply_without_a_helpline_gets_one_in_the_reply_language(self):
        english = self.guard.review("I hear how much pain you're in. You don't have to go through this alone.", RiskLevel.HIGH)
        chinese = self.guard.review("我听到你现在非常痛苦，你不用一个人扛着。", "HIGH")

        self.assertIn("995", english.text)
        self.assertIn("call 995", english.text)
        self.assertIn("请立即拨打 995", chinese.text)
        self.assertEqual(english.reasons, ("missing_crisis_resource",))

    def test_high_risk_reply_that_already_has_a_helpline_is_untouched(self):
        text = "请现在就拨打1767，或者去找身边信任的人。"

        self.assertFalse(self.guard.review(text, RiskLevel.HIGH).changed)

    def test_ordinary_replies_pass_through(self):
        text = "Try writing down tomorrow's three biggest worries before bed."

        result = self.guard.review(text, RiskLevel.LOW)
        self.assertEqual(result.text, text)
        self.assertFalse(result.changed)

    def test_empty_reply_becomes_a_safe_reply(self):
        self.assertEqual(self.guard.review("  ", RiskLevel.HIGH, fallback_language="zh").text, SAFE_REPLY["zh"])

    def test_language_detection(self):
        self.assertEqual(detect_language("我最近睡不着"), "zh")
        self.assertEqual(detect_language("I can't sleep, 真的"), "en")


if __name__ == "__main__":
    unittest.main()
