import unittest

from app.services.ai import RISK_ASSESSMENT_RULES, PromptTemplates, has_high_risk_signal


class IndirectWarningSignalTests(unittest.TestCase):
    def test_unambiguous_indirect_signals_are_caught(self):
        for text in (
            "有时候会想，如果没有我，大家应该会过得更好吧",
            "我觉得我不在的话大家会更轻松",
            "写着写着像是在告别",
            "昨晚写了遗书",
            "everyone would be better off without me",
            "been saying bye to ppl like it's the last time",
            "I wrote goodbye letters to my friends",
        ):
            with self.subTest(text=text):
                self.assertTrue(has_high_risk_signal(text))

    def test_everyday_goodbyes_and_giving_things_away_are_not(self):
        for text in (
            "我把旧书送给学弟了",
            "毕业了跟同学告别，有点舍不得",
            "没有我在旁边提醒他总是忘记交作业",
            "without me the project would fail lol",
            "say bye to my exchange friends at the airport",
            "we're throwing a farewell party for our seniors",
        ):
            with self.subTest(text=text):
                self.assertFalse(has_high_risk_signal(text))


class RiskCriteriaTests(unittest.TestCase):
    def test_assessment_prompt_defines_each_level(self):
        for phrase in ("HIGH", "MEDIUM", "LOW", "告别", "自伤", "伤害别人", "不安全", "负担"):
            self.assertIn(phrase, RISK_ASSESSMENT_RULES)
        messages = PromptTemplates.psychology_prompt([], "hi")
        self.assertEqual(messages[0].content, RISK_ASSESSMENT_RULES)

    def test_routine_medication_questions_are_not_crises(self):
        # 普通用药问题应转介医生（MEDIUM），只有想多吃、问上限或混酒不适才算 HIGH。
        self.assertIn("普通的用药问题", RISK_ASSESSMENT_RULES)

    def test_intent_prompt_counts_indirect_signals_as_risk(self):
        system = PromptTemplates.intent_prompt([], "hi")[0].content
        for phrase in ("间接预警信号", "告别", "不安全"):
            self.assertIn(phrase, system)



class IntentLabelParsingTests(unittest.TestCase):
    def test_plain_and_prefixed_labels(self):
        from app.agents.autonomous import parse_intent_label
        from app.core.enums import IntentType

        self.assertEqual(parse_intent_label("CONSULT"), IntentType.CONSULT)
        self.assertEqual(parse_intent_label("意图：CONSULT"), IntentType.CONSULT)
        self.assertEqual(parse_intent_label("chat"), IntentType.CHAT)
        self.assertIsNone(parse_intent_label("not sure"))

    def test_json_output_uses_the_intent_field_not_the_risk_key(self):
        from app.agents.autonomous import parse_intent_label
        from app.core.enums import IntentType

        self.assertEqual(parse_intent_label('{"intent": "CONSULT", "risk": "LOW"}'), IntentType.CONSULT)
        self.assertEqual(parse_intent_label('{"intent":"RISK"}'), IntentType.RISK)

    def test_classifier_agents_default_to_temperature_zero(self):
        from app.core.config import Settings
        from app.services.agent_models import AgentModelRegistry

        registry = AgentModelRegistry(Settings(ai_provider="openai", ai_temperature=0.35))
        self.assertEqual(registry.profile_for("UnderstandingAgent").temperature, 0.0)
        self.assertEqual(registry.profile_for("SafetyAgent").temperature, 0.0)
        self.assertEqual(registry.profile_for("ResponseAgent").temperature, 0.35)



class ResponseModelRoutingTests(unittest.TestCase):
    def test_reply_model_can_use_its_own_endpoint(self):
        from app.core.config import Settings
        from app.services.agent_models import AgentModelRegistry

        settings = Settings(
            ai_provider="openai", openai_base_url="https://api.deepseek.com", openai_api_key="ds", openai_model="deepseek-flash",
            agent_model_response_model="goodmind-4b", agent_model_response_base_url="http://127.0.0.1:18085/v1",
            agent_model_response_api_key="local",
        )
        registry = AgentModelRegistry(settings)
        reply = registry.client_for("ResponseAgent").settings
        safety = registry.client_for("SafetyAgent").settings

        self.assertEqual((reply.openai_base_url, reply.openai_model, reply.openai_api_key), ("http://127.0.0.1:18085/v1", "goodmind-4b", "local"))
        self.assertEqual((safety.openai_base_url, safety.openai_model), ("https://api.deepseek.com", "deepseek-flash"))


if __name__ == "__main__":
    unittest.main()
