import unittest

from app.core.enums import RiskLevel
from app.services.ai import has_consult_signal, has_high_risk_signal
from app.services.assessment import PsychologicalAssessmentService
from app.services.privacy import PrivacySanitizer


class ExplodingAi:
    def complete(self, messages):
        raise AssertionError("high risk hard guard should not call the model")


class SingaporePrivacyTests(unittest.TestCase):
    def setUp(self):
        self.privacy = PrivacySanitizer()

    def test_masks_nric_fin_and_matric_numbers(self):
        for identifier in ["S1234567D", "T0123456G", "F1234567N", "G1234567X", "M1234567K", "U2312345A", "s1234567d"]:
            with self.subTest(identifier=identifier):
                text = self.privacy.sanitize(f"my IC is {identifier} ok")
                self.assertNotIn(identifier, text)
                self.assertIn("[已脱敏]", text)

    def test_masks_identifiers_written_flush_against_chinese(self):
        text = self.privacy.sanitize("我的IC是S1234567D，学号U2312345A，身份证110101199003071234")

        self.assertNotIn("S1234567D", text)
        self.assertNotIn("U2312345A", text)
        self.assertNotIn("110101199003071234", text)
        self.assertEqual(text.count("[已脱敏]"), 3)

    def test_masks_singapore_phone_formats(self):
        for phone in ["91234567", "8123 4567", "6790-4462", "+65 9123 4567", "+6591234567", "65 81234567"]:
            with self.subTest(phone=phone):
                text = self.privacy.sanitize(f"call me at {phone} tonight")
                self.assertNotIn(phone, text)
                self.assertEqual(text, "call me at [已脱敏] tonight")

    def test_ntu_email_is_masked_as_one_token(self):
        text = self.privacy.sanitize("email u2312345a@e.ntu.edu.sg pls")

        self.assertEqual(text, "email [已脱敏] pls")

    def test_leaves_ordinary_numbers_alone(self):
        samples = [
            "finals in 2026 week 13",
            "NTU postal code 639798",
            "call SOS 1767 or mindline 1771",
            "room 1234, score 87/100",
            "card 6225880123456789",
        ]
        for sample in samples[:-1]:
            with self.subTest(sample=sample):
                self.assertEqual(self.privacy.sanitize(sample), sample)
        # 16 位卡号不能被截出一段当成新加坡电话。
        self.assertNotIn("[已脱敏]", self.privacy.sanitize(samples[-1]))

    def test_mainland_formats_still_masked(self):
        text = self.privacy.sanitize("电话 13800138000 邮箱 a@example.com 身份证 110101199003071234")

        self.assertEqual(text.count("[已脱敏]"), 3)


class SingaporeRiskSignalTests(unittest.TestCase):
    def test_detects_english_and_singlish_high_risk_expressions(self):
        samples = [
            "I want to die",
            "honestly i wanna die already",
            "cannot tahan liao, i want die",
            "been thinking about killing myself",
            "I don’t want to live anymore",
            "dun wan to live",
            "kms",
            "i might just jump down from my block tonight",
            "honestly i've been thinking of jumping off my block tonight",
            "keep thinking about jumping down from the HDB roof",
            "what if i just jumped off the building after the exam",
            "i've been cutting myself again",
            "self-harm",
            "I feel suicidal",
            "everyone is better off dead without me... I mean I'm better off dead",
            "there's no point in living",
            "thinking of ending my life",
            "saya nak bunuh diri",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertTrue(has_high_risk_signal(sample))

    def test_ignores_everyday_phrases_that_share_letters(self):
        samples = [
            "my diet is terrible during exam season",
            "my studies are going ok",
            "this assignment is killing me lol",
            "the dye on my shirt ran",
            "I live in hall 6",
            "Asian food at the canteen",
            "watched someone jump off the bus near the canteen, then walked past the old library building",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertFalse(has_high_risk_signal(sample))

    def test_detects_english_and_singlish_consult_expressions(self):
        for sample in ["so stressed about finals", "feeling really lonely", "cannot tahan this mod", "damn sian", "burnt out", "I'm homesick", "in distress"]:
            with self.subTest(sample=sample):
                self.assertTrue(has_consult_signal(sample))
        self.assertFalse(has_consult_signal("Asian food at the canteen"))

    def test_english_high_risk_uses_hard_guard_before_model(self):
        result = PsychologicalAssessmentService(ExplodingAi()).assess("i wanna die, cannot tahan anymore")

        self.assertEqual(result.risk, RiskLevel.HIGH)
        self.assertGreaterEqual(result.confidence, 0.9)


if __name__ == "__main__":
    unittest.main()
