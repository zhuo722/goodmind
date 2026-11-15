import unittest
from types import SimpleNamespace

from app.agents.autonomous import has_crisis_protocol
from app.core.enums import IntentType, RiskLevel
from app.schemas.dtos import AiMessage
from app.services.ai import CRISIS_PROTOCOL_MARKER, LANGUAGE_DIRECTIVES, AiClient, PromptTemplates
from app.services.language import detect_language, resolve_reply_language


class ReplyLanguageTests(unittest.TestCase):
    def test_message_language_wins_over_the_ui_hint(self):
        self.assertEqual(resolve_reply_language("我最近睡不着", "en"), "zh")
        self.assertEqual(resolve_reply_language("I can't sleep lately", "zh"), "en")

    def test_ui_hint_decides_when_the_message_has_no_words(self):
        self.assertEqual(resolve_reply_language("😭😭😭", "zh"), "zh")
        self.assertEqual(resolve_reply_language("...", None), "en")
        self.assertIsNone(detect_language("123 !!!"))

    def test_mixed_messages_follow_the_dominant_language(self):
        self.assertEqual(resolve_reply_language("I can't sleep, 真的"), "en")
        self.assertEqual(resolve_reply_language("我最近 stress 很大，exam 好多"), "zh")


class PromptLanguageTests(unittest.TestCase):
    def test_every_reply_prompt_carries_a_language_directive(self):
        chat = PromptTemplates.answer_system_prompt(IntentType.CHAT, RiskLevel.LOW, "", "Wei", reply_language="en")
        support = PromptTemplates.answer_system_prompt(IntentType.CONSULT, RiskLevel.MEDIUM, "kb", "Wei", reply_language="zh")

        self.assertIn(LANGUAGE_DIRECTIVES["en"], chat.content)
        self.assertIn(LANGUAGE_DIRECTIVES["zh"], support.content)

    def test_crisis_marker_is_language_independent(self):
        for language in ("en", "zh"):
            with self.subTest(language=language):
                high = PromptTemplates.answer_system_prompt(IntentType.RISK, RiskLevel.HIGH, "", "Wei", reply_language=language)
                medium = PromptTemplates.answer_system_prompt(IntentType.CONSULT, RiskLevel.MEDIUM, "", "Wei", reply_language=language)
                self.assertTrue(has_crisis_protocol([high]))
                self.assertFalse(has_crisis_protocol([medium]))
        self.assertTrue(has_crisis_protocol([AiMessage(role="system", content=f"x {CRISIS_PROTOCOL_MARKER} y")]))


class MockReplyLanguageTests(unittest.TestCase):
    def setUp(self):
        self.ai = AiClient(SimpleNamespace(ai_provider="mock"))

    def test_mock_follows_the_english_directive(self):
        reply = self.ai.complete([
            *PromptTemplates.reply_messages(IntentType.CONSULT, RiskLevel.MEDIUM, "", "Wei", reply_language="en"),
            AiMessage(role="user", content="I'm stressed and can't sleep"),
        ])

        self.assertEqual(detect_language(reply), "en")

    def test_mock_follows_the_chinese_directive_even_for_an_english_message(self):
        reply = self.ai.complete([
            *PromptTemplates.reply_messages(IntentType.CHAT, RiskLevel.LOW, "", "Wei", reply_language="zh"),
            AiMessage(role="user", content="hello"),
        ])

        self.assertEqual(detect_language(reply), "zh")



class ThinkingSwitchTests(unittest.TestCase):
    def payload(self, **settings):
        from app.core.config import Settings
        from app.services.ai import AiClient

        values = dict(ai_provider="openai", openai_model="deepseek-flash", openai_api_key="x")
        values.update(settings)
        return AiClient(Settings(**values))._openai_payload([AiMessage(role="user", content="hi")], stream=False)

    def test_thinking_is_only_disabled_when_configured(self):
        self.assertNotIn("thinking", self.payload())
        self.assertEqual(self.payload(openai_disable_thinking=True)["thinking"], {"type": "disabled"})

    def test_judge_keeps_thinking_with_a_larger_budget(self):
        from app.core.config import Settings
        from app.response_eval.runner import judge_client

        judge = judge_client(Settings(ai_provider="openai", openai_disable_thinking=True, ai_max_tokens=512))
        self.assertFalse(judge.settings.openai_disable_thinking)
        self.assertGreaterEqual(judge.settings.ai_max_tokens, 4096)


if __name__ == "__main__":
    unittest.main()
