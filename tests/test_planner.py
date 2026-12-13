from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from foundry_crew.planner import ResearchPlan, main


class PlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = ResearchPlan(
            target_market="Offices in Boston",
            constraints=["No paid ads"],
            research_objectives=["Assess demand"],
            questions=["How often do teams order lunch?"],
        )
        self.generate = self.enterContext(
            patch("foundry_crew.planner.generate_plan", return_value=self.plan)
        )
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(redirect_stderr(StringIO()))

    def test_default_prints_only_json(self) -> None:
        with patch("sys.argv", ["planner", "--brief", "Office lunches"]):
            self.assertEqual(main(), 0)
        self.generate.assert_called_once_with("Office lunches", "TEST")
        self.assertEqual(json.loads(self.output.getvalue()), self.plan.model_dump())

    def test_invalid_plan(self) -> None:
        for update in ({"questions": []}, {"research_objectives": [" "]},
                       {"target_market": ""}, {"constraints": "none"}):
            with self.subTest(update=update), self.assertRaises(ValidationError):
                ResearchPlan.model_validate(self.plan.model_dump() | update)

    def test_blank_brief(self) -> None:
        with patch("sys.argv", ["planner", "--brief", " "]), self.assertRaises(SystemExit):
            main()
        self.generate.assert_not_called()

    def test_dev_requires_approval(self) -> None:
        with patch("sys.argv", ["planner", "--brief", "Lunch", "--env", "DEV"]):
            with patch("sys.stdin", StringIO("\n")):
                self.assertEqual(main(), 2)
                self.generate.assert_not_called()
            with patch("sys.stdin", StringIO("yes\n")):
                self.assertEqual(main(), 0)
                self.generate.assert_called_once_with("Lunch", "DEV")
