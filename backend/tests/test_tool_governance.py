import unittest
from types import SimpleNamespace

from app.core.enums import RiskLevel, ToolJobKind
from app.services.tool_governance import ToolPolicyRegistry


def report(risk: RiskLevel):
    return SimpleNamespace(risk_level=risk.value)


class ToolGovernanceTests(unittest.TestCase):
    def test_excel_ledger_is_allowed_for_every_risk_level(self):
        for risk in RiskLevel:
            allowed, _, _ = ToolPolicyRegistry.authorize(ToolJobKind.EXCEL_REPORT.value, report(risk))
            self.assertTrue(allowed, risk)

    def test_removed_alert_tool_is_now_unknown_and_blocked(self):
        allowed, reason, policy = ToolPolicyRegistry.authorize("ALERT_SEND", report(RiskLevel.HIGH))

        self.assertFalse(allowed)
        self.assertIsNone(policy)
        self.assertIn("未知工具", reason)

    def test_medium_case_create_is_allowed_but_low_is_blocked(self):
        allowed, _, _ = ToolPolicyRegistry.authorize(ToolJobKind.CASE_CREATE.value, report(RiskLevel.MEDIUM))
        blocked, _, _ = ToolPolicyRegistry.authorize(ToolJobKind.CASE_CREATE.value, report(RiskLevel.LOW))

        self.assertTrue(allowed)
        self.assertFalse(blocked)

    def test_unknown_tool_is_blocked(self):
        allowed, reason, policy = ToolPolicyRegistry.authorize("DELETE_EVERYTHING", report(RiskLevel.HIGH))

        self.assertFalse(allowed)
        self.assertIsNone(policy)
        self.assertIn("未知工具", reason)


if __name__ == "__main__":
    unittest.main()
