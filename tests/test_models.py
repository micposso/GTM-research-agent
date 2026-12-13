"""Run directly for live checks, or use unittest discovery for offline tests."""

from contextlib import redirect_stdout
from io import StringIO
import os
import unittest
from unittest.mock import patch

from foundry_crew.connection import check_models, main
from foundry_crew.crew import agent_definitions
from foundry_crew.main import parse_env
from foundry_crew.models import model_config


class ProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.enterContext(patch("foundry_crew.settings.load_dotenv"))
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.probe = self.enterContext(patch("foundry_crew.connection.probe"))
        self.agents = agent_definitions()

    def test_default_profile(self) -> None:
        with patch("sys.argv", ["run_crew"]):
            self.assertEqual(parse_env(), "TEST")
        with patch("sys.argv", ["run_crew", "--env", "dev"]):
            self.assertEqual(parse_env(), "DEV")
        self.assertEqual(len(self.agents), 4)
        for name in self.agents:
            with self.subTest(agent=name):
                os.environ[f"{name.upper()}_MODEL"] = "foundry/ignored"
                self.assertEqual(model_config(name).model, "llama3.2:1b")

    def test_local_failure_does_not_switch_provider(self) -> None:
        os.environ["OLLAMA_MODEL"] = "local"
        self.probe.side_effect = [False, True, True, True]
        self.assertEqual(check_models("TEST"), 1)
        self.assertEqual(self.probe.call_count, 4)
        for call, agent in zip(self.probe.call_args_list, self.agents.values()):
            config = call.args[0]
            self.assertEqual(config.model, "local")
            self.assertIn("127.0.0.1", config.base_url)
            self.assertIn(agent["role"], self.output.getvalue())

    def test_dev_assignments(self) -> None:
        os.environ.update(FOUNDRY_BASE_URL="https://example.invalid/openai/v1/",
                          FOUNDRY_MODEL_DEPLOYMENT="shared", FOUNDRY_API_KEY="dummy-key")
        self.assertEqual(model_config("head_planner", "DEV").model, "shared")
        for name in self.agents:
            os.environ[f"{name.upper()}_MODEL"] = f"foundry/{name}"
        self.probe.return_value = True
        with patch("builtins.input", return_value="yes"):
            self.assertEqual(check_models("DEV"), 0)
        self.assertEqual([c.args[0].model for c in self.probe.call_args_list], list(self.agents))
        self.assertNotIn("dummy-key", self.output.getvalue())

    def test_declined_dev(self) -> None:
        with patch("builtins.input", return_value=""):
            self.assertEqual(check_models("DEV"), 2)
        self.probe.assert_not_called()

    def test_invalid_configuration(self) -> None:
        os.environ["OLLAMA_BASE_URL"] = "https://example.invalid/v1"
        for env in ("TEST", "DEV", "UNKNOWN"):
            with self.subTest(env=env), self.assertRaises(ValueError):
                model_config("head_planner", env)


if __name__ == "__main__":
    raise SystemExit(main())
