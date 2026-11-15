import unittest

from app.core.enums import IntentType, RiskLevel
from app.services.ai import CRISIS_PROTOCOL_MARKER, PromptTemplates
from app.services.knowledge import REFERENCE_TOKEN_BUDGET, SearchResult, estimate_tokens, format_reference_passages
from app.services.skills import GoodMindSkillLibrary
from test_agent_runtime_optimizations import RuntimeTestCase


def passage(source: str, text: str, chunk_id: int = 1) -> SearchResult:
    return SearchResult(chunk_id=chunk_id, source=source, content=text, score=1.0)


class CacheFriendlyPromptTests(unittest.TestCase):
    def test_fixed_rules_come_first_and_do_not_change_between_turns(self):
        first = PromptTemplates.reply_messages(IntentType.CONSULT, RiskLevel.LOW, "- [en/a.md] sleep", "Wei", "[skill: x]", "en")
        second = PromptTemplates.reply_messages(IntentType.RISK, RiskLevel.HIGH, "- [en/b.md] exams", "Ana", "", "en", "- exams")

        self.assertEqual(first[0].content, second[0].content)  # reusable prefix
        self.assertNotIn("Wei", first[0].content)
        self.assertIn("Wei", first[1].content)

    def test_language_and_mode_select_the_fixed_rules(self):
        en = PromptTemplates.reply_messages(IntentType.CONSULT, RiskLevel.LOW, "", "Wei", reply_language="en")[0].content
        zh = PromptTemplates.reply_messages(IntentType.CONSULT, RiskLevel.LOW, "", "Wei", reply_language="zh")[0].content
        chat = PromptTemplates.reply_messages(IntentType.CHAT, RiskLevel.LOW, "", "Wei", reply_language="en")[0].content

        self.assertNotEqual(en, zh)
        self.assertNotEqual(en, chat)

    def test_crisis_rule_is_only_added_for_high_risk(self):
        high = PromptTemplates.reply_messages(IntentType.RISK, RiskLevel.HIGH, "", "Wei")
        medium = PromptTemplates.reply_messages(IntentType.CONSULT, RiskLevel.MEDIUM, "", "Wei")

        self.assertIn(CRISIS_PROTOCOL_MARKER, high[1].content)
        self.assertNotIn(CRISIS_PROTOCOL_MARKER, " ".join(m.content for m in medium))


class ReferencePassageTests(unittest.TestCase):
    def test_internal_staff_documents_are_left_out(self):
        text = format_reference_passages([
            passage("zh/risk-policy.md", "写入台账和发送预警。HIGH 高风险。"),
            passage("zh/sleep.md", "固定起床时间，睡前降速。"),
        ])

        self.assertNotIn("risk-policy", text)
        self.assertIn("zh/sleep.md", text)

    def test_passages_stay_within_the_budget_and_limit(self):
        long_text = "Keep a fixed wake-up time. " * 400
        results = [passage(f"en/doc{i}.md", long_text, i) for i in range(5)]

        text = format_reference_passages(results)

        self.assertLessEqual(estimate_tokens(text), REFERENCE_TOKEN_BUDGET + 30)
        self.assertLessEqual(text.count("- [en/"), 3)
        self.assertTrue(text.rstrip().endswith("."))  # cut at a sentence end


class CompactSkillTests(unittest.TestCase):
    def test_baseline_rules_are_not_repeated_and_topic_guides_are_bullets_only(self):
        context = GoodMindSkillLibrary.response_skill_context(IntentType.CONSULT, RiskLevel.LOW, "I'm anxious and can't sleep")

        self.assertIn("[skill: anxiety_grounding_support]", context)
        self.assertNotIn("supportive_response_baseline", context)
        self.assertNotIn("referral_resource_guidance", context)
        self.assertNotIn("---", context)
        self.assertNotIn("## Workflow", context)

    def test_high_risk_guide_is_still_included(self):
        context = GoodMindSkillLibrary.response_skill_context(IntentType.RISK, RiskLevel.HIGH, "I want to kill myself")
        self.assertIn("[skill: high_risk_safety_plan]", context)


class ReplyPromptContentTests(RuntimeTestCase):
    def test_reply_prompt_carries_no_internal_orchestration_details(self):
        for text, language in (("最近考试压力好大，很焦虑", "zh"), ("I want to kill myself", "en")):
            result = self.run_turn(text, language)
            system = " ".join(m.content for m in result.response_messages if m.role == "system")
            for leaked in ("ResponseAgent", "CoordinatorAgent", "risk=", "intent=", "私有记忆", "support mode"):
                with self.subTest(text=text, leaked=leaked):
                    self.assertNotIn(leaked, system)


if __name__ == "__main__":
    unittest.main()
