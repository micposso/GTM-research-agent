import unittest

from foundry_crew.guardrails import Limits
from foundry_crew.strategy import LaunchStep


def step(cost: str, timing: str, channel: str = "Email") -> LaunchStep:
    return LaunchStep(planned_spend=cost, timing=timing, channel=channel,
                      action="Invite managers", success_metric="5 calls")


class GuardrailTests(unittest.TestCase):
    def test_marketing_window_and_cap_override_financial_goals(self) -> None:
        limits = Limits.from_brief(
            "Establish partnerships with 10 agencies and generate $15,000 in monthly "
            "recurring revenue within six months. $10,000 in initial startup capital, "
            "including a $5,000 marketing budget for the first 90 days. "
            "Recommend channels and a 90-day execution plan."
        )
        self.assertEqual(limits, Limits(5000, 90, "day", ""))
        steps = [step("$2,000", "Days 1-30"), step("$3,000", "Days 31-90", "Phone")]
        self.assertFalse(limits.errors(steps))
        steps[1].planned_spend = "$3,001"
        self.assertTrue(limits.errors(steps))
        self.assertTrue(limits.errors([step("$500", "Days 1-89")]))

    def test_conflicting_labeled_limits(self) -> None:
        for text in ("$500 marketing budget and $600 marketing budget",
                     "90-day launch plan and 60-day execution plan"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                Limits.from_brief(text)

    def test_exact_cap_and_overflow(self) -> None:
        limits = Limits.from_brief("$500 maximum over four weeks, direct outreach only.")
        steps = [step("$199.99", "Week 1"), step("USD 300.01", "Weeks 2-4")]
        self.assertFalse(limits.errors(steps))
        steps[1].planned_spend = "USD 300.02"
        self.assertTrue(limits.errors(steps))

    def test_window(self) -> None:
        limits = Limits.from_brief("four-week launch")
        for timing in ["Weeks 1-5", "Weeks 4-1", "Month 1", "Week 0", "Week 1"]:
            with self.subTest(timing=timing):
                self.assertTrue(limits.errors([step("0", timing)]))

    def test_paid(self) -> None:
        limits = Limits.from_brief("$10,000 over three months, paid advertising")
        for cost in ["0", "$0", "EUR 50", "$300 per day", "$10,001", "-$1"]:
            with self.subTest(cost=cost):
                self.assertTrue(limits.errors([step(cost, "Months 1-3", "Paid ads")]))
        self.assertFalse(limits.errors([step("USD 10,000", "Months 1-3", "Google Ads")]))

    def test_partnerships(self) -> None:
        limits = Limits.from_brief("$0 advertising budget, partnerships only")
        self.assertTrue(limits.errors([step("0", "Now")]))
        item = step("$0", "Now", "Partnerships")
        self.assertFalse(limits.errors([item]))
        item.action = "Launch paid ads"
        self.assertTrue(limits.errors([item]))

    def test_ambiguous(self) -> None:
        for text in ["$1 and $2", "$10k", "no paid advertising", "3 weeks or 4 weeks"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                Limits.from_brief(text)
